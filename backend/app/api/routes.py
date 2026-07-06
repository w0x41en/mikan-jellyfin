from __future__ import annotations

import logging
import shutil
from dataclasses import asdict
from pathlib import Path

import anyio

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query,
    Response,
    status,
)
from sqlmodel import Session, desc, select

from app.api.deps import db_session, require_admin
from app.core.config import Settings, get_settings
from app.core.security import create_session_token, verify_admin_password
from app.models import EventLog, Subscription
from app.models.entities import utc_now
from app.schemas.common import (
    AdapterResultResponse,
    AuthLoginRequest,
    AuthStatusResponse,
    BangumiCatalogItem,
    BangumiProviderItem,
    ConfigValidationResponse,
    EpisodePushResponse,
    EpisodeRowResponse,
    EventLogRead,
    HealthResponse,
    ImportPlanResponse,
    ImportRequest,
    ParserProfileSummary,
    ParserTestRequest,
    ParserTestResponse,
    PythonParserTestRequest,
    QBittorrentSubmitRequest,
    ReleaseItem,
    ScanDecisionResponse,
    ScanNowResponse,
    SubscriptionCreate,
    SubscriptionRead,
    SubscriptionUpdate,
)
from app.services.events import record_event
from app.services.importer import normalize_filename, plan_hardlink_import
from app.services.scheduler import subscription_tag
from app.services.parser_profiles import (
    list_parser_profiles,
    parse_with_builtin_profile,
    parsed_title_to_dict,
    run_python_parser,
)
from app.services.qbittorrent import QBittorrentClient
from app.services.rules import decide_release_for_subscription
from app.services.source import MikanSourceAdapter, build_source_preview

logger = logging.getLogger("app.routes")

api_router = APIRouter(prefix="/api")


@api_router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@api_router.get("/config/validate", response_model=ConfigValidationResponse)
def validate_config(
    _: object = Depends(require_admin),
    settings: Settings = Depends(get_settings),
) -> ConfigValidationResponse:
    issues: list[str] = []
    if settings.admin_password == "admin" and not settings.admin_password_hash:
        issues.append("仍在使用默认管理员密码")
    if settings.session_secret == "change-this-session-secret":
        issues.append("仍在使用默认会话密钥")
    if settings.polling_interval_seconds < 60:
        issues.append("轮询间隔低于 60 秒")
    return ConfigValidationResponse(
        valid=not issues,
        issues=issues,
        settings={
            "source_base_url": settings.source_base_url,
            "database_url": settings.database_url,
            "qbittorrent_base_url": settings.qbittorrent_base_url,
            "downloads_path": str(settings.downloads_path),
            "staging_path": str(settings.staging_path),
            "jellyfin_library_path": str(settings.jellyfin_library_path),
            "polling_interval_seconds": settings.polling_interval_seconds,
            "auto_download_enabled": settings.auto_download_enabled,
        },
    )


@api_router.post("/auth/login", response_model=AuthStatusResponse)
def login(
    payload: AuthLoginRequest,
    response: Response,
    settings: Settings = Depends(get_settings),
) -> AuthStatusResponse:
    if not verify_admin_password(payload.password, settings):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="密码不正确"
        )

    token = create_session_token(settings)
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        max_age=settings.session_max_age_seconds,
    )
    return AuthStatusResponse(authenticated=True)


@api_router.post("/auth/logout", response_model=AuthStatusResponse)
def logout(
    response: Response,
    settings: Settings = Depends(get_settings),
) -> AuthStatusResponse:
    response.delete_cookie(key=settings.session_cookie_name)
    return AuthStatusResponse(authenticated=False)


@api_router.get("/auth/me", response_model=AuthStatusResponse)
def me(_: object = Depends(require_admin)) -> AuthStatusResponse:
    return AuthStatusResponse(authenticated=True)


@api_router.get("/source/catalog", response_model=list[BangumiCatalogItem])
async def source_catalog(
    limit: int = Query(default=300, ge=1, le=500),
    _: object = Depends(require_admin),
    settings: Settings = Depends(get_settings),
) -> list[BangumiCatalogItem]:
    async with MikanSourceAdapter(settings.source_base_url) as source:
        entries = await source.fetch_catalog(limit=limit)
    return [BangumiCatalogItem(**asdict(entry)) for entry in entries]


@api_router.get("/source/search", response_model=list[BangumiCatalogItem])
async def source_search(
    q: str = Query(..., min_length=1, description="Mikan search keyword"),
    limit: int = Query(default=100, ge=1, le=500),
    _: object = Depends(require_admin),
    settings: Settings = Depends(get_settings),
) -> list[BangumiCatalogItem]:
    async with MikanSourceAdapter(settings.source_base_url) as source:
        entries = await source.search_catalog(q.strip(), limit=limit)
    return [BangumiCatalogItem(**asdict(entry)) for entry in entries]


@api_router.get(
    "/source/bangumi/{bangumi_id}/providers", response_model=list[BangumiProviderItem]
)
async def bangumi_providers(
    bangumi_id: str,
    limit: int = Query(default=100, ge=1, le=200),
    _: object = Depends(require_admin),
    settings: Settings = Depends(get_settings),
) -> list[BangumiProviderItem]:
    async with MikanSourceAdapter(settings.source_base_url) as source:
        entries = await source.fetch_bangumi_providers(bangumi_id, limit=limit)
    return [BangumiProviderItem(**asdict(entry)) for entry in entries]


@api_router.get("/source/bangumi/{bangumi_id}/preview")
async def bangumi_preview(
    bangumi_id: str,
    provider_id: str | None = None,
    limit: int = Query(default=5, ge=0, le=50),
    _: object = Depends(require_admin),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    preview = build_source_preview(
        settings.source_base_url, bangumi_id=bangumi_id, provider_id=provider_id
    )
    releases = []
    if limit:
        async with MikanSourceAdapter(settings.source_base_url) as source:
            releases = await source.fetch_bangumi_releases(
                bangumi_id, provider_id=provider_id, limit=limit
            )
    return {
        **asdict(preview),
        "releases": [_release_to_schema(release) for release in releases],
    }


@api_router.get("/source/catalog/preview")
def catalog_preview(
    _: object = Depends(require_admin),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    preview = build_source_preview(settings.source_base_url)
    return {
        "classic_rss_url": preview.classic_rss_url,
        "classic_home_url": preview.classic_home_url,
        "note": "目录和源提取在 MVP 阶段使用占位数据",
    }


@api_router.get("/parser-profiles", response_model=list[ParserProfileSummary])
def parser_profiles(_: object = Depends(require_admin)) -> list[ParserProfileSummary]:
    return [
        ParserProfileSummary(**asdict(profile)) for profile in list_parser_profiles()
    ]


@api_router.post("/parser-profiles/test", response_model=ParserTestResponse)
def test_parser_profile(
    payload: ParserTestRequest,
    _: object = Depends(require_admin),
) -> ParserTestResponse:
    try:
        parsed = parse_with_builtin_profile(payload.profile_id, payload.title)
    except ValueError as exc:
        return ParserTestResponse(success=False, error=str(exc))
    return ParserTestResponse(success=True, parsed=parsed_title_to_dict(parsed))


@api_router.post("/parser-profiles/python/test", response_model=ParserTestResponse)
def test_python_parser_profile(
    payload: PythonParserTestRequest,
    _: object = Depends(require_admin),
) -> ParserTestResponse:
    result = run_python_parser(
        payload.script_path,
        {"title": payload.title},
        timeout_seconds=payload.timeout_seconds,
    )
    return ParserTestResponse(
        success=result.success,
        parsed=parsed_title_to_dict(result.parsed) if result.parsed else None,
        error=result.error,
    )


@api_router.get("/subscriptions", response_model=list[SubscriptionRead])
def list_subscriptions(
    _: object = Depends(require_admin),
    session: Session = Depends(db_session),
) -> list[Subscription]:
    return session.exec(select(Subscription).order_by(Subscription.id)).all()


@api_router.post(
    "/subscriptions",
    response_model=SubscriptionRead,
    status_code=status.HTTP_201_CREATED,
)
def create_subscription(
    payload: SubscriptionCreate,
    background_tasks: BackgroundTasks,
    _: object = Depends(require_admin),
    session: Session = Depends(db_session),
) -> Subscription:
    subscription = Subscription(**_model_dump(payload))
    session.add(subscription)
    session.commit()
    session.refresh(subscription)
    _maybe_kick_auto_download(background_tasks, subscription)
    return subscription


@api_router.get("/subscriptions/{subscription_id}", response_model=SubscriptionRead)
def get_subscription(
    subscription_id: int,
    _: object = Depends(require_admin),
    session: Session = Depends(db_session),
) -> Subscription:
    subscription = session.get(Subscription, subscription_id)
    if subscription is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订阅不存在")
    return subscription


@api_router.put("/subscriptions/{subscription_id}", response_model=SubscriptionRead)
def update_subscription(
    subscription_id: int,
    payload: SubscriptionUpdate,
    background_tasks: BackgroundTasks,
    _: object = Depends(require_admin),
    session: Session = Depends(db_session),
) -> Subscription:
    subscription = session.get(Subscription, subscription_id)
    if subscription is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订阅不存在")
    was_active = subscription.enabled and subscription.auto_download
    for key, value in _model_dump(payload, exclude_unset=True).items():
        setattr(subscription, key, value)
    subscription.updated_at = utc_now()
    session.add(subscription)
    session.commit()
    session.refresh(subscription)
    # Kick a scan if it just became eligible for auto-download.
    if not was_active and subscription.enabled and subscription.auto_download:
        _maybe_kick_auto_download(background_tasks, subscription)
    return subscription


def _maybe_kick_auto_download(
    background_tasks: BackgroundTasks, subscription: Subscription
) -> None:
    """Schedule an immediate one-off scan for a subscription that is eligible for auto-download."""
    if not (subscription.enabled and subscription.auto_download):
        return
    from app.services.scheduler import submit_for_subscription_id

    background_tasks.add_task(submit_for_subscription_id, subscription.id)


@api_router.delete(
    "/subscriptions/{subscription_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_subscription(
    subscription_id: int,
    delete_episodes: bool = Query(default=False),
    _: object = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    session: Session = Depends(db_session),
) -> Response:
    subscription = session.get(Subscription, subscription_id)
    if subscription is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订阅不存在")

    if delete_episodes:
        # 1. Delete qBittorrent torrents tagged with this subscription
        qb_ok = True
        try:
            async with QBittorrentClient(
                base_url=settings.qbittorrent_base_url,
                username=settings.qbittorrent_username,
                password=settings.qbittorrent_password,
            ) as client:
                torrents = await client.list_torrents(
                    tag=subscription_tag(subscription_id)
                )
                for torrent in torrents:
                    torrent_hash = str(torrent.get("hash", ""))
                    if torrent_hash:
                        await client.delete_torrent(torrent_hash, delete_files=True)
        except Exception:
            logger.exception("删除 qBittorrent 种子失败")
            qb_ok = False

        # 2. Delete Jellyfin library directory for this series
        jellyfin_ok = True
        try:
            series_name = subscription.jellyfin_series_name or subscription.name
            safe_series = normalize_filename(series_name)
            series_dir = Path(settings.jellyfin_library_path) / safe_series
            if series_dir.is_dir():
                await anyio.to_thread.run_sync(shutil.rmtree, series_dir)
        except Exception:
            logger.exception("删除剧集文件失败")
            jellyfin_ok = False

        # 3. Record event log if any step failed
        if not qb_ok or not jellyfin_ok:
            messages = []
            if not qb_ok:
                messages.append("qBittorrent 种子删除失败")
            if not jellyfin_ok:
                messages.append("剧集文件删除失败")
            record_event(
                session,
                level="warning",
                event_type="subscription.delete_episodes",
                message=f"订阅 {subscription.name} 删除时清理不完全: {'; '.join(messages)}",
                data={
                    "subscription_id": subscription_id,
                    "qb_ok": qb_ok,
                    "jellyfin_ok": jellyfin_ok,
                },
            )

    session.delete(subscription)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@api_router.post(
    "/subscriptions/{subscription_id}/scan-now", response_model=ScanNowResponse
)
async def scan_subscription_now(
    subscription_id: int,
    dry_run: bool = True,
    limit: int = Query(default=50, ge=1, le=200),
    _: object = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    session: Session = Depends(db_session),
) -> ScanNowResponse:
    subscription = session.get(Subscription, subscription_id)
    if subscription is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订阅不存在")

    async with MikanSourceAdapter(settings.source_base_url) as source:
        if subscription.rss_url:
            releases = await source.fetch_rss_url(subscription.rss_url, limit=limit)
        elif subscription.bangumi_id:
            releases = await source.fetch_bangumi_releases(
                subscription.bangumi_id,
                provider_id=subscription.provider_id,
                limit=limit,
            )
        else:
            releases = await source.fetch_latest_releases(limit=limit)

    decisions = [
        decide_release_for_subscription(release, subscription) for release in releases
    ]
    return ScanNowResponse(
        dry_run=dry_run,
        subscription_id=subscription_id,
        decisions=[
            ScanDecisionResponse(
                matched=decision.matched,
                reason=decision.reason,
                dedupe_key=decision.dedupe_key,
                title=decision.release.title,
                torrent_url=decision.release.torrent_url,
                parsed=parsed_title_to_dict(decision.parsed)
                if decision.parsed
                else None,
            )
            for decision in decisions
        ],
    )


@api_router.post("/qbittorrent/validate", response_model=AdapterResultResponse)
async def validate_qbittorrent(
    _: object = Depends(require_admin),
    settings: Settings = Depends(get_settings),
) -> AdapterResultResponse:
    async with QBittorrentClient(
        base_url=settings.qbittorrent_base_url,
        username=settings.qbittorrent_username,
        password=settings.qbittorrent_password,
    ) as client:
        result = await client.validate()
    return AdapterResultResponse(**asdict(result))


@api_router.post("/qbittorrent/submit", response_model=AdapterResultResponse)
async def submit_qbittorrent(
    payload: QBittorrentSubmitRequest,
    _: object = Depends(require_admin),
    settings: Settings = Depends(get_settings),
) -> AdapterResultResponse:
    category = (
        payload.category
        if payload.category is not None
        else settings.qbittorrent_category
    )
    save_path = (
        payload.save_path
        if payload.save_path is not None
        else str(settings.downloads_path)
    )
    request_data = {
        "torrent_url": payload.torrent_url,
        "save_path": save_path,
        "category": category,
        "paused": payload.paused,
    }
    if payload.dry_run:
        return AdapterResultResponse(
            success=True, message="试运行", data={"request": request_data}
        )

    async with QBittorrentClient(
        base_url=settings.qbittorrent_base_url,
        username=settings.qbittorrent_username,
        password=settings.qbittorrent_password,
    ) as client:
        result = await client.submit_url(
            payload.torrent_url,
            save_path=save_path,
            category=category,
            paused=payload.paused,
        )
    return AdapterResultResponse(**asdict(result))


@api_router.post("/auto-download/run")
async def run_auto_download(
    _: object = Depends(require_admin),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    from app.services.scheduler import run_cycle

    stats = await run_cycle(settings)
    return {"ran": True, "stats": stats}


@api_router.post("/auto-download/complete")
async def auto_download_complete(
    hash: str = Query(..., description="qBittorrent torrent hash"),
    token: str = Query(..., description="Shared webhook token"),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    """qBittorrent on-completion webhook: import one finished torrent immediately.

    Authenticated by a shared token (not the admin cookie) since qB calls it
    directly. Configure qB's "Run external program on torrent completion" to hit
    this with the torrent hash.
    """
    import hmac

    if not hmac.compare_digest(token, settings.qb_webhook_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的 webhook token"
        )

    from app.services.scheduler import complete_torrent_by_hash

    stats = await complete_torrent_by_hash(hash, settings)
    return {"ran": True, "hash": hash, "stats": stats}


@api_router.get(
    "/subscriptions/{subscription_id}/episodes", response_model=list[EpisodeRowResponse]
)
async def list_subscription_episodes(
    subscription_id: int,
    _: object = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    session: Session = Depends(db_session),
) -> list[EpisodeRowResponse]:
    from app.services.scheduler import get_subscription_episodes

    subscription = session.get(Subscription, subscription_id)
    if subscription is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订阅不存在")

    rows = await get_subscription_episodes(settings, subscription)
    return [EpisodeRowResponse(**row) for row in rows]


@api_router.post(
    "/subscriptions/{subscription_id}/episodes/{season}/{episode}/import",
    response_model=EpisodePushResponse,
)
async def import_subscription_episode(
    subscription_id: int,
    season: int,
    episode: int,
    _: object = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    session: Session = Depends(db_session),
) -> EpisodePushResponse:
    from app.services.scheduler import push_episode_import

    subscription = session.get(Subscription, subscription_id)
    if subscription is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订阅不存在")

    result = await push_episode_import(settings, subscription_id, season, episode)

    if result["result"] == "no_finished_torrent":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="无已下载完成的种子"
        )

    # Record event log.
    from app.services.events import record_event

    record_event(
        session,
        level="info" if result["result"] in ("imported", "already_exists") else "error",
        event_type="episode.import"
        if result["result"] == "imported"
        else "episode.import_skipped",
        message=f"订阅 {subscription.name} 第{season}季第{episode}集{'已入库' if result['result'] == 'imported' else '无需入库'}",
        data={
            "subscription_id": subscription_id,
            "season": season,
            "episode": episode,
            "result": result["result"],
            "destination": result["destination"],
        },
    )

    return EpisodePushResponse(**result)


@api_router.post(
    "/subscriptions/{subscription_id}/episodes/{season}/{episode}/download",
    response_model=EpisodePushResponse,
)
async def download_subscription_episode(
    subscription_id: int,
    season: int,
    episode: int,
    _: object = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    session: Session = Depends(db_session),
) -> EpisodePushResponse:
    from app.services.scheduler import push_episode_download

    subscription = session.get(Subscription, subscription_id)
    if subscription is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订阅不存在")

    result = await push_episode_download(settings, subscription, season, episode)

    if result["result"] == "no_match":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="无匹配资源")

    # Record event log.
    from app.services.events import record_event

    record_event(
        session,
        level="info" if result["result"] == "submitted" else "error",
        event_type="episode.download"
        if result["result"] == "submitted"
        else "episode.download_failed",
        message=f"订阅 {subscription.name} 第{season}季第{episode}集{'已推送下载' if result['result'] == 'submitted' else '推送下载失败'}",
        data={
            "subscription_id": subscription_id,
            "season": season,
            "episode": episode,
            "result": result["result"],
            "title": result["title"],
        },
    )

    return EpisodePushResponse(**result)


@api_router.post("/import/preview", response_model=ImportPlanResponse)
def preview_import(
    payload: ImportRequest,
    _: object = Depends(require_admin),
    settings: Settings = Depends(get_settings),
) -> ImportPlanResponse:
    plan = plan_hardlink_import(
        payload.source_path,
        settings.jellyfin_library_path,
        payload,
        series_name=payload.series_name,
        execute=False,
    )
    return _import_plan_to_schema(plan)


@api_router.post("/import/hardlink", response_model=ImportPlanResponse)
def hardlink_import(
    payload: ImportRequest,
    _: object = Depends(require_admin),
    settings: Settings = Depends(get_settings),
) -> ImportPlanResponse:
    plan = plan_hardlink_import(
        payload.source_path,
        settings.jellyfin_library_path,
        payload,
        series_name=payload.series_name,
        execute=True,
    )
    return _import_plan_to_schema(plan)


@api_router.get("/events", response_model=list[EventLogRead])
def list_events(
    limit: int = Query(default=100, ge=1, le=500),
    _: object = Depends(require_admin),
    session: Session = Depends(db_session),
) -> list[EventLog]:
    return session.exec(
        select(EventLog).order_by(desc(EventLog.created_at)).limit(limit)
    ).all()


def _release_to_schema(release) -> ReleaseItem:
    return ReleaseItem(**asdict(release))


def _import_plan_to_schema(plan) -> ImportPlanResponse:
    return ImportPlanResponse(
        source_path=str(plan.source_path),
        destination_path=str(plan.destination_path),
        can_import=plan.can_import,
        performed=plan.performed,
        reason=plan.reason,
    )


def _model_dump(model, *, exclude_unset: bool = False):
    if hasattr(model, "model_dump"):
        return model.model_dump(exclude_unset=exclude_unset)
    return model.dict(exclude_unset=exclude_unset)
