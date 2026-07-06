from __future__ import annotations

import asyncio
import logging
import re
from pathlib import Path
from typing import Any

from sqlmodel import Session, select

from app.core.config import Settings, get_settings
from app.db.session import get_engine
from app.models import Subscription
from app.models.entities import utc_now
from app.services.events import record_event
from app.services.importer import normalize_filename, plan_move_import
from app.services.parser_profiles import parse_with_builtin_profile
from app.services.qbittorrent import QBittorrentClient
from app.services.rss import RssRelease
from app.services.rules import decide_release_for_subscription
from app.services.source import MikanSourceAdapter

logger = logging.getLogger("app.scheduler")

VIDEO_EXTENSIONS = {".mkv", ".mp4", ".avi", ".mov", ".flv", ".wmv", ".ts", ".m2ts"}

# qB stores the subscription id on each torrent via this tag prefix so the
# completion phase can map a finished torrent back to its subscription.
TAG_PREFIX = "anime-rss-sub-"


def subscription_tag(subscription_id: int) -> str:
    return f"{TAG_PREFIX}{subscription_id}"


def subscription_id_from_tags(tags: str) -> int | None:
    for tag in (item.strip() for item in tags.split(",")):
        if tag.startswith(TAG_PREFIX):
            try:
                return int(tag[len(TAG_PREFIX) :])
            except ValueError:
                return None
    return None


def _qb_client(settings: Settings) -> QBittorrentClient:
    return QBittorrentClient(
        base_url=settings.qbittorrent_base_url,
        username=settings.qbittorrent_username,
        password=settings.qbittorrent_password,
    )


async def run_cycle(settings: Settings | None = None) -> dict[str, int]:
    """Run one full auto-download cycle: submit new matches, then complete finished torrents.

    Returns a small stats dict, primarily for tests and logging.
    """
    resolved = settings or get_settings()
    stats = {"submitted": 0, "completed": 0, "errors": 0}
    if not resolved.auto_download_enabled:
        return stats

    async with _qb_client(resolved) as client:
        await client.disable_seeding()
        await _submit_phase(resolved, client, stats)
        await _complete_phase(resolved, client, stats)
    return stats


async def _submit_phase(
    settings: Settings, client: QBittorrentClient, stats: dict[str, int]
) -> None:
    with Session(get_engine()) as session:
        subscriptions = session.exec(
            select(Subscription).where(
                Subscription.enabled == True, Subscription.auto_download == True
            )  # noqa: E712
        ).all()

        for subscription in subscriptions:
            await _submit_for_subscription(
                settings, client, session, subscription, stats
            )


async def _submit_for_subscription(
    settings: Settings,
    client: QBittorrentClient,
    session: Session,
    subscription: Subscription,
    stats: dict[str, int],
) -> None:
    try:
        releases = await _fetch_releases(settings, subscription)
    except Exception as exc:  # noqa: BLE001 - network/parse errors shouldn't kill the loop
        stats["errors"] += 1
        record_event(
            session,
            level="error",
            event_type="scan.error",
            message=f"订阅 {subscription.name} 拉取失败：{exc}",
            data={"subscription_id": subscription.id},
        )
        return

    new_keys: list[str] = []
    for release in releases:
        dedupe_key = await _submit_single_release(
            settings,
            client,
            session,
            subscription,
            release,
            stats,
        )
        if dedupe_key is not None:
            new_keys.append(dedupe_key)

    if new_keys:
        subscription.seen_keys = list(
            dict.fromkeys([*subscription.seen_keys, *new_keys])
        )
        subscription.updated_at = utc_now()
        session.add(subscription)
        session.commit()


async def _submit_single_release(
    settings: Settings,
    client: QBittorrentClient,
    session: Session,
    subscription: Subscription,
    release: RssRelease,
    stats: dict[str, int] | None = None,
    *,
    skip_dedupe: bool = False,
) -> str | None:
    """Evaluate and submit a single release for a subscription.

    Returns the dedupe_key if the release was submitted, None otherwise.
    When skip_dedupe=True, the seen_keys/dedupe check is bypassed,
    allowing re-submission of an already-seen release (used for manual
    episode push download).
    """
    decision = decide_release_for_subscription(release, subscription)
    can_submit = decision.matched or (
        skip_dedupe and decision.reason == "duplicate release"
    )
    if not can_submit or not release.torrent_url:
        return None

    save_path = str(settings.staging_path)
    result = await client.submit_url(
        release.torrent_url,
        save_path=save_path,
        category=settings.qbittorrent_category,
        tags=subscription_tag(subscription.id),
    )

    if stats is not None:
        if result.success:
            stats["submitted"] = stats.get("submitted", 0) + 1
        else:
            stats["errors"] = stats.get("errors", 0) + 1

    record_event(
        session,
        level="info" if result.success else "error",
        event_type="download.submitted" if result.success else "download.submit_failed",
        message=f"已提交下载：{release.title}"
        if result.success
        else f"提交失败：{release.title}",
        data={
            "subscription_id": subscription.id,
            "dedupe_key": decision.dedupe_key,
            "detail": result.message if not result.success else None,
        },
    )

    return decision.dedupe_key if result.success else None


async def submit_for_subscription_id(
    subscription_id: int, settings: Settings | None = None
) -> dict[str, int]:
    """Immediately scan + submit for a single subscription (used right after create/enable).

    Lets a freshly added subscription start downloading without waiting for the
    next polling cycle. No-op if auto-download is globally off or the
    subscription isn't enabled + auto_download.
    """
    resolved = settings or get_settings()
    stats = {"submitted": 0, "completed": 0, "errors": 0}
    if not resolved.auto_download_enabled:
        return stats

    with Session(get_engine()) as session:
        subscription = session.get(Subscription, subscription_id)
        if (
            subscription is None
            or not subscription.enabled
            or not subscription.auto_download
        ):
            return stats
        async with _qb_client(resolved) as client:
            await client.disable_seeding()
            await _submit_for_subscription(
                resolved, client, session, subscription, stats
            )
    return stats


async def _complete_phase(
    settings: Settings, client: QBittorrentClient, stats: dict[str, int]
) -> None:
    torrents = await client.list_torrents(category=settings.qbittorrent_category)
    if not torrents:
        return

    with Session(get_engine()) as session:
        for torrent in torrents:
            if not _is_finished(torrent):
                continue
            await _complete_one_torrent(settings, client, session, torrent, stats)


async def _complete_one_torrent(
    settings: Settings,
    client: QBittorrentClient,
    session: Session,
    torrent: dict[str, Any],
    stats: dict[str, int],
) -> None:
    subscription_id = subscription_id_from_tags(str(torrent.get("tags", "")))
    subscription = (
        session.get(Subscription, subscription_id) if subscription_id else None
    )
    series_name = None
    parser_profile_id = "builtin:mikan-basic"
    if subscription is not None:
        series_name = subscription.jellyfin_series_name or subscription.name
        parser_profile_id = subscription.parser_profile_id

    torrent_hash = str(torrent.get("hash", ""))
    content_path = await _resolve_content_file(settings, client, torrent)
    if content_path is None:
        return

    try:
        parsed = parse_with_builtin_profile(
            parser_profile_id, torrent.get("name", content_path.name)
        )
    except ValueError as exc:
        stats["errors"] += 1
        record_event(
            session,
            level="warning",
            event_type="import.parse_failed",
            message=f"无法解析种子名称：{torrent.get('name')}",
            data={"detail": str(exc)},
        )
        return

    plan = plan_move_import(
        content_path,
        settings.jellyfin_library_path,
        parsed,
        series_name=series_name,
        execute=True,
    )

    if not plan.performed:
        # "destination already exists" is benign — clean up the torrent anyway.
        if plan.reason == "destination already exists":
            await client.delete_torrent(torrent_hash, delete_files=True)
            stats["destination"] = str(plan.destination_path)
            return
        stats["errors"] += 1
        record_event(
            session,
            level="error",
            event_type="import.failed",
            message=f"入库失败：{torrent.get('name')}",
            data={"reason": plan.reason},
        )
        return

    # Move succeeded: drop the torrent (and any leftover staging files) so nothing seeds.
    await client.delete_torrent(torrent_hash, delete_files=True)
    stats["completed"] += 1
    stats["destination"] = str(plan.destination_path)
    record_event(
        session,
        level="info",
        event_type="import.done",
        message=f"已入库：{plan.destination_path.name}",
        data={
            "subscription_id": subscription_id,
            "destination": str(plan.destination_path),
        },
    )


async def complete_torrent_by_hash(
    torrent_hash: str, settings: Settings | None = None
) -> dict[str, int]:
    """Import a single finished torrent immediately (called by the qB on-completion webhook).

    qBittorrent fires this the moment a torrent finishes, so we skip the polling
    delay. Falls back gracefully: only acts on torrents tagged for one of our
    subscriptions, leaving anything else for the periodic cycle / other tools.
    """
    resolved = settings or get_settings()
    stats = {"submitted": 0, "completed": 0, "errors": 0}

    async with _qb_client(resolved) as client:
        await client.disable_seeding()
        torrents = await client.list_torrents()
        match = next(
            (
                t
                for t in torrents
                if str(t.get("hash", "")).lower() == torrent_hash.lower()
            ),
            None,
        )
        if match is None:
            return stats
        # Only handle torrents that belong to one of our subscriptions.
        if subscription_id_from_tags(str(match.get("tags", ""))) is None:
            return stats
        with Session(get_engine()) as session:
            await _complete_one_torrent(resolved, client, session, match, stats)
    return stats


async def _fetch_releases(settings: Settings, subscription: Subscription):
    async with MikanSourceAdapter(settings.source_base_url) as source:
        if subscription.rss_url:
            return await source.fetch_rss_url(subscription.rss_url, limit=50)
        if subscription.bangumi_id:
            return await source.fetch_bangumi_releases(
                subscription.bangumi_id,
                provider_id=subscription.provider_id,
                limit=50,
            )
        return await source.fetch_latest_releases(limit=50)


def _is_finished(torrent: dict[str, Any]) -> bool:
    state = str(torrent.get("state", "")).lower()
    finished_states = {
        "uploading",
        "stalledup",
        "pausedup",
        "queuedup",
        "forcedup",
        "checkingup",
    }
    if state in finished_states:
        return True
    # Fallback: progress complete.
    return float(torrent.get("progress", 0) or 0) >= 1.0


async def _resolve_content_file(
    settings: Settings,
    client: QBittorrentClient,
    torrent: dict[str, Any],
) -> Path | None:
    """Locate the largest video file on disk for a finished torrent."""
    content_path = torrent.get("content_path") or torrent.get("save_path")
    torrent_hash = str(torrent.get("hash", ""))

    # Single-file torrent: content_path points straight at the file.
    if content_path:
        candidate = Path(content_path)
        if candidate.is_file() and candidate.suffix.lower() in VIDEO_EXTENSIONS:
            return candidate

    # Multi-file torrent: inspect files and pick the largest video.
    files = await client.torrent_files(torrent_hash)
    save_path = Path(torrent.get("save_path", settings.staging_path))
    best: tuple[int, Path] | None = None
    for entry in files:
        name = entry.get("name")
        if not name:
            continue
        path = save_path / name
        if path.suffix.lower() not in VIDEO_EXTENSIONS:
            continue
        size = int(entry.get("size", 0) or 0)
        if best is None or size > best[0]:
            best = (size, path)

    if best is not None and best[1].is_file():
        return best[1]

    # Last resort: a directory content_path — scan it for the largest video.
    if content_path:
        root = Path(content_path)
        if root.is_dir():
            videos = [
                p
                for p in root.rglob("*")
                if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS
            ]
            if videos:
                return max(videos, key=lambda p: p.stat().st_size)

    return None


async def get_subscription_episodes(
    settings: Settings,
    subscription: Subscription,
) -> list[dict[str, Any]]:
    """Build the unified episode panel for a subscription.

    Merges episodes from three sources:
      - Jellyfin library (imported files on disk)
      - qBittorrent torrents (tagged with the subscription tag)
      - RSS releases (subscription feed)

    Returns a list of dicts sorted by (season, episode), each with status,
    progress, torrent_hash, and title as applicable.
    """
    series_name = subscription.jellyfin_series_name or subscription.name
    safe_series = normalize_filename(series_name)

    # 1. Scan Jellyfin library for imported episodes.
    imported: set[tuple[int, int]] = set()
    library_path = Path(settings.jellyfin_library_path)
    series_dir = library_path / safe_series
    if series_dir.is_dir():
        for video_file in series_dir.rglob("*"):
            if video_file.suffix.lower() in VIDEO_EXTENSIONS:
                match = re.search(
                    r"S(\d{1,2})E(\d{1,3})", video_file.name, re.IGNORECASE
                )
                if match:
                    imported.add((int(match.group(1)), int(match.group(2))))

    # 2. List qB torrents with the subscription tag.
    async with _qb_client(settings) as client:
        torrents = await client.list_torrents(tag=subscription_tag(subscription.id))

    torrent_map: dict[tuple[int, int], dict[str, Any]] = {}
    for torrent in torrents:
        name = torrent.get("name", "")
        if not name:
            continue
        try:
            parsed = parse_with_builtin_profile(subscription.parser_profile_id, name)
        except ValueError:
            continue
        if parsed.episode is None:
            continue
        key = (parsed.season or 1, parsed.episode)
        finished = _is_finished(torrent)
        torrent_map[key] = {
            "season": parsed.season or 1,
            "episode": parsed.episode,
            "torrent_hash": str(torrent.get("hash", "")),
            "progress": float(torrent.get("progress", 0) or 0),
            "finished": finished,
        }

    # 3. Fetch RSS releases and parse.
    releases = await _fetch_releases(settings, subscription)
    release_map: dict[tuple[int, int], dict[str, Any]] = {}
    for release in releases:
        if not release.title:
            continue
        try:
            parsed = parse_with_builtin_profile(
                subscription.parser_profile_id, release.title
            )
        except ValueError:
            continue
        if parsed.episode is None:
            continue
        key = (parsed.season or 1, parsed.episode)
        if key not in release_map:
            release_map[key] = {
                "season": parsed.season or 1,
                "episode": parsed.episode,
                "title": release.title,
            }

    # 4. Merge all unique (season, episode) keys.
    all_keys: set[tuple[int, int]] = set(imported) | set(torrent_map) | set(release_map)

    rows: list[dict[str, Any]] = []
    for key in sorted(all_keys):
        season, episode = key
        is_imported = key in imported
        tinfo = torrent_map.get(key)
        rinfo = release_map.get(key)

        if is_imported:
            status = "imported"
        elif tinfo and tinfo["finished"]:
            status = "downloaded_not_imported"
        elif tinfo and not tinfo["finished"]:
            status = "downloading"
        elif rinfo:
            status = "not_downloaded"
        else:
            continue

        row: dict[str, Any] = {
            "season": season,
            "episode": episode,
            "status": status,
        }
        if tinfo:
            row["torrent_hash"] = tinfo["torrent_hash"]
            row["progress"] = round(tinfo["progress"] * 100)
        if rinfo:
            row["title"] = rinfo["title"]
        rows.append(row)

    return rows


async def push_episode_import(
    settings: Settings,
    subscription_id: int,
    season: int,
    episode: int,
) -> dict[str, Any]:
    """Force-import a finished torrent matching (season, episode) for a subscription.

    Reuses _complete_one_torrent to move+rename the file into the Jellyfin
    library and delete the torrent. Returns {"result": "imported|noop|failed",
    "destination": str | None}.
    """
    async with _qb_client(settings) as client:
        torrents = await client.list_torrents(tag=subscription_tag(subscription_id))

        target_torrent: dict[str, Any] | None = None
        for torrent in torrents:
            name = torrent.get("name", "")
            if not name:
                continue
            try:
                parsed = parse_with_builtin_profile("builtin:mikan-basic", name)
            except ValueError:
                continue
            if (
                (parsed.season or 1) == season
                and parsed.episode == episode
                and _is_finished(torrent)
            ):
                target_torrent = torrent
                break

        if target_torrent is None:
            return {"result": "no_finished_torrent", "destination": None}

        with Session(get_engine()) as session:
            stats: dict[str, Any] = {"submitted": 0, "completed": 0, "errors": 0}
            await _complete_one_torrent(
                settings, client, session, target_torrent, stats
            )

            if stats.get("completed"):
                return {
                    "result": "imported",
                    "destination": stats.get("destination"),
                }
            if stats.get("destination"):
                # Already existed.
                return {
                    "result": "already_exists",
                    "destination": stats.get("destination"),
                }
            return {"result": "failed", "destination": None}


async def push_episode_download(
    settings: Settings,
    subscription: Subscription,
    season: int,
    episode: int,
) -> dict[str, Any]:
    """Force-download the first matching RSS release for (season, episode).

    Bypasses the seen_keys dedupe check but respects keyword, subgroup,
    and quality filters. Submits the torrent URL to qB with the subscription
    tag. Returns {"result": "submitted|no_match", "title": str | None}.
    """
    releases = await _fetch_releases(settings, subscription)

    async with _qb_client(settings) as client:
        for release in releases:
            if not release.title or not release.torrent_url:
                continue
            try:
                parsed = parse_with_builtin_profile(
                    subscription.parser_profile_id, release.title
                )
            except ValueError:
                continue
            if parsed.episode is None:
                continue
            if (parsed.season or 1) != season or parsed.episode != episode:
                continue

            with Session(get_engine()) as session:
                dedupe_key = await _submit_single_release(
                    settings,
                    client,
                    session,
                    subscription,
                    release,
                    skip_dedupe=True,
                )
                if dedupe_key is not None:
                    return {"result": "submitted", "title": release.title}

    return {"result": "no_match", "title": None}


class DownloadScheduler:
    """Background loop that periodically runs auto-download cycles."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._task: asyncio.Task[None] | None = None
        self._stop = asyncio.Event()

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._stop.clear()
            self._task = asyncio.create_task(
                self._loop(), name="anime-download-scheduler"
            )

    async def stop(self) -> None:
        self._stop.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _loop(self) -> None:
        interval = max(60, self._settings.polling_interval_seconds)
        while not self._stop.is_set():
            try:
                stats = await run_cycle(self._settings)
                if stats["submitted"] or stats["completed"] or stats["errors"]:
                    logger.info("auto-download cycle: %s", stats)
            except Exception:  # noqa: BLE001 - never let the loop die
                logger.exception("auto-download cycle failed")
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=interval)
            except asyncio.TimeoutError:
                continue
