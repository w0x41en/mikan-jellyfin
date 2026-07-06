from __future__ import annotations

from pathlib import Path

import pytest
from sqlmodel import Session, SQLModel, create_engine
from sqlalchemy.pool import StaticPool

import app.services.scheduler as scheduler_module
from app.core.config import Settings
from app.models import Subscription
from app.services.rss import RssRelease
from app.services.scheduler import (
    complete_torrent_by_hash,
    run_cycle,
    submit_for_subscription_id,
    subscription_id_from_tags,
    subscription_tag,
)


def test_subscription_tag_round_trips() -> None:
    assert subscription_tag(42) == "anime-rss-sub-42"
    assert subscription_id_from_tags("foo, anime-rss-sub-42, bar") == 42
    assert subscription_id_from_tags("no-tag-here") is None


class _FakeQB:
    """Minimal stand-in for QBittorrentClient capturing submits and serving one finished torrent."""

    def __init__(self, finished: list[dict], file_path: Path) -> None:
        self.submitted: list[dict] = []
        self.deleted: list[tuple[str, bool]] = []
        self._finished = finished
        self._file_path = file_path
        self.disabled_seeding = False

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return None

    async def disable_seeding(self):
        self.disabled_seeding = True

    async def submit_url(
        self, torrent_url, *, save_path=None, category=None, tags=None, paused=False
    ):
        self.submitted.append(
            {"url": torrent_url, "save_path": save_path, "tags": tags}
        )
        from app.services.qbittorrent import QBittorrentResult

        return QBittorrentResult(True, "ok")

    async def list_torrents(self, *, category=None, tag=None):
        return self._finished

    async def torrent_files(self, torrent_hash):
        return [{"name": self._file_path.name, "size": 100}]

    async def delete_torrent(self, torrent_hash, *, delete_files=False):
        self.deleted.append((torrent_hash, delete_files))
        from app.services.qbittorrent import QBittorrentResult

        return QBittorrentResult(True, "deleted")


@pytest.mark.asyncio
async def test_run_cycle_submits_matches_and_imports_finished(
    tmp_path: Path, monkeypatch
) -> None:
    # In-memory DB shared across the scheduler's sessions.
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(scheduler_module, "get_engine", lambda *a, **k: engine)

    staging = tmp_path / "staging"
    library = tmp_path / "library"
    staging.mkdir()
    settings = Settings(
        STAGING_PATH=str(staging),
        JELLYFIN_LIBRARY_PATH=str(library),
        AUTO_DOWNLOAD_ENABLED=True,
        QB_CATEGORY="anime-rss",
    )

    with Session(engine) as session:
        sub = Subscription(
            name="测试番剧",
            bangumi_id="123",
            enabled=True,
            auto_download=True,
            parser_profile_id="builtin:mikan-basic",
        )
        session.add(sub)
        session.commit()
        session.refresh(sub)
        sub_id = sub.id

    # Source returns one matchable release.
    release = RssRelease(
        title="[ANi] 测试番剧 - 03 [1080P][CHT][MP4]",
        torrent_url="https://example.test/ep3.torrent",
        guid="guid-3",
        bangumi_id="123",
    )

    class _FakeSource:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return None

        async def fetch_bangumi_releases(self, *a, **k):
            return [release]

        async def fetch_rss_url(self, *a, **k):
            return [release]

        async def fetch_latest_releases(self, *a, **k):
            return [release]

    monkeypatch.setattr(scheduler_module, "MikanSourceAdapter", _FakeSource)

    # A finished torrent whose file exists on disk in staging.
    downloaded = staging / "[ANi] 测试番剧 - 03 [1080P][CHT][MP4].mkv"
    downloaded.write_bytes(b"media")
    finished = [
        {
            "hash": "hash-3",
            "name": "[ANi] 测试番剧 - 03 [1080P][CHT][MP4]",
            "state": "uploading",
            "progress": 1.0,
            "tags": subscription_tag(sub_id),
            "save_path": str(staging),
            "content_path": str(downloaded),
        }
    ]
    fake_qb = _FakeQB(finished, downloaded)
    monkeypatch.setattr(scheduler_module, "_qb_client", lambda settings: fake_qb)

    stats = await run_cycle(settings)

    assert stats["submitted"] == 1
    assert stats["completed"] == 1
    assert fake_qb.disabled_seeding is True
    # Submitted into the staging path with the subscription tag.
    assert fake_qb.submitted[0]["save_path"] == str(staging)
    assert fake_qb.submitted[0]["tags"] == subscription_tag(sub_id)
    # Finished torrent was moved into the library and deleted (no seeding).
    expected = library / "测试番剧" / "Season 01" / "测试番剧 - S01E03.mkv"
    assert expected.exists()
    assert downloaded.exists() is False
    assert fake_qb.deleted == [("hash-3", True)]

    # Dedup key recorded so the next cycle won't resubmit.
    with Session(engine) as session:
        refreshed = session.get(Subscription, sub_id)
        assert refreshed.seen_keys  # non-empty


@pytest.mark.asyncio
async def test_run_cycle_noop_when_disabled() -> None:
    settings = Settings(AUTO_DOWNLOAD_ENABLED=False)
    stats = await run_cycle(settings)
    assert stats == {"submitted": 0, "completed": 0, "errors": 0}


@pytest.mark.asyncio
async def test_submit_for_subscription_id_submits_immediately(
    tmp_path: Path, monkeypatch
) -> None:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(scheduler_module, "get_engine", lambda *a, **k: engine)

    staging = tmp_path / "staging"
    staging.mkdir()
    settings = Settings(
        STAGING_PATH=str(staging), AUTO_DOWNLOAD_ENABLED=True, QB_CATEGORY="anime-rss"
    )

    with Session(engine) as session:
        sub = Subscription(
            name="测试番剧", bangumi_id="123", enabled=True, auto_download=True
        )
        session.add(sub)
        session.commit()
        session.refresh(sub)
        sub_id = sub.id

    release = RssRelease(
        title="[ANi] 测试番剧 - 03 [1080P][CHT][MP4]",
        torrent_url="https://example.test/ep3.torrent",
        guid="guid-3",
        bangumi_id="123",
    )

    class _FakeSource:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return None

        async def fetch_bangumi_releases(self, *a, **k):
            return [release]

        async def fetch_rss_url(self, *a, **k):
            return [release]

        async def fetch_latest_releases(self, *a, **k):
            return [release]

    monkeypatch.setattr(scheduler_module, "MikanSourceAdapter", _FakeSource)
    fake_qb = _FakeQB([], tmp_path / "x.mkv")
    monkeypatch.setattr(scheduler_module, "_qb_client", lambda settings: fake_qb)

    stats = await submit_for_subscription_id(sub_id, settings)

    assert stats["submitted"] == 1
    assert fake_qb.submitted[0]["tags"] == subscription_tag(sub_id)


@pytest.mark.asyncio
async def test_submit_for_subscription_id_skips_when_not_auto(
    tmp_path: Path, monkeypatch
) -> None:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(scheduler_module, "get_engine", lambda *a, **k: engine)
    settings = Settings(AUTO_DOWNLOAD_ENABLED=True)

    with Session(engine) as session:
        sub = Subscription(name="x", enabled=True, auto_download=False)  # auto off
        session.add(sub)
        session.commit()
        session.refresh(sub)
        sub_id = sub.id

    stats = await submit_for_subscription_id(sub_id, settings)
    assert stats == {"submitted": 0, "completed": 0, "errors": 0}


@pytest.mark.asyncio
async def test_complete_torrent_by_hash_imports_tagged_torrent(
    tmp_path: Path, monkeypatch
) -> None:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(scheduler_module, "get_engine", lambda *a, **k: engine)

    staging = tmp_path / "staging"
    library = tmp_path / "library"
    staging.mkdir()
    settings = Settings(
        STAGING_PATH=str(staging),
        JELLYFIN_LIBRARY_PATH=str(library),
        QB_CATEGORY="anime-rss",
    )

    with Session(engine) as session:
        sub = Subscription(
            name="测试番剧", bangumi_id="123", enabled=True, auto_download=True
        )
        session.add(sub)
        session.commit()
        session.refresh(sub)
        sub_id = sub.id

    downloaded = staging / "[ANi] 测试番剧 - 05 [1080P][CHT][MP4].mkv"
    downloaded.write_bytes(b"media")
    finished = [
        {
            "hash": "HASH5",
            "name": "[ANi] 测试番剧 - 05 [1080P][CHT][MP4]",
            "state": "uploading",
            "progress": 1.0,
            "tags": subscription_tag(sub_id),
            "save_path": str(staging),
            "content_path": str(downloaded),
        }
    ]
    fake_qb = _FakeQB(finished, downloaded)
    monkeypatch.setattr(scheduler_module, "_qb_client", lambda settings: fake_qb)

    # Hash match is case-insensitive.
    stats = await complete_torrent_by_hash("hash5", settings)

    assert stats["completed"] == 1
    expected = library / "测试番剧" / "Season 01" / "测试番剧 - S01E05.mkv"
    assert expected.exists()
    assert fake_qb.deleted == [("HASH5", True)]


@pytest.mark.asyncio
async def test_complete_torrent_by_hash_ignores_untagged(
    tmp_path: Path, monkeypatch
) -> None:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(scheduler_module, "get_engine", lambda *a, **k: engine)
    settings = Settings(QB_CATEGORY="anime-rss")

    # A finished torrent with no anime-rss-sub tag (e.g. a manual download).
    finished = [
        {
            "hash": "OTHER",
            "name": "random.iso",
            "state": "uploading",
            "progress": 1.0,
            "tags": "",
        }
    ]
    fake_qb = _FakeQB(finished, tmp_path / "x.mkv")
    monkeypatch.setattr(scheduler_module, "_qb_client", lambda settings: fake_qb)

    stats = await complete_torrent_by_hash("OTHER", settings)

    assert stats == {"submitted": 0, "completed": 0, "errors": 0}
    assert fake_qb.deleted == []  # left untouched


def _make_fake_qb_with_torrents(torrents: list[dict]) -> type:
    """Return a _FakeQB-like class that serves the given torrent list."""

    class _FakeQB:
        def __init__(self, finished, file_path):
            self.submitted = []
            self.deleted = []
            self._torrents = finished
            self._file_path = file_path
            self.disabled_seeding = False

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return None

        async def disable_seeding(self):
            self.disabled_seeding = True

        async def submit_url(
            self, torrent_url, *, save_path=None, category=None, tags=None, paused=False
        ):
            self.submitted.append(
                {"url": torrent_url, "save_path": save_path, "tags": tags}
            )
            from app.services.qbittorrent import QBittorrentResult

            return QBittorrentResult(True, "ok")

        async def list_torrents(self, *, category=None, tag=None):
            return self._torrents

        async def torrent_files(self, torrent_hash):
            return [{"name": self._file_path.name, "size": 100}]

        async def delete_torrent(self, torrent_hash, *, delete_files=False):
            self.deleted.append((torrent_hash, delete_files))
            from app.services.qbittorrent import QBittorrentResult

            return QBittorrentResult(True, "deleted")

    return _FakeQB


@pytest.mark.asyncio
async def test_get_subscription_episodes_merges_sources(
    tmp_path: Path, monkeypatch
) -> None:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(scheduler_module, "get_engine", lambda *a, **k: engine)

    staging = tmp_path / "staging"
    library = tmp_path / "library"
    staging.mkdir()
    settings = Settings(
        STAGING_PATH=str(staging),
        JELLYFIN_LIBRARY_PATH=str(library),
        AUTO_DOWNLOAD_ENABLED=True,
        QB_CATEGORY="anime-rss",
    )

    with Session(engine) as session:
        sub = Subscription(
            name="测试番剧",
            bangumi_id="123",
            enabled=True,
            auto_download=True,
            parser_profile_id="builtin:mikan-basic",
        )
        session.add(sub)
        session.commit()
        session.refresh(sub)
        sub_id = sub.id

    # Create an imported episode file in the library.
    safe = "测试番剧"
    season_dir = library / safe / "Season 01"
    season_dir.mkdir(parents=True)
    imported_file = season_dir / "测试番剧 - S01E03.mkv"
    imported_file.write_bytes(b"media")

    # Create a finished-but-not-imported torrent (parsed as ep 4).
    downloaded = staging / "[ANi] 测试番剧 - 04 [1080P][CHT][MP4].mkv"
    downloaded.write_bytes(b"media")
    finished_torrents = [
        {
            "hash": "hash-4",
            "name": "[ANi] 测试番剧 - 04 [1080P][CHT][MP4]",
            "state": "uploading",
            "progress": 1.0,
            "tags": scheduler_module.subscription_tag(sub_id),
            "save_path": str(staging),
            "content_path": str(downloaded),
        },
        {
            "hash": "hash-5",
            "name": "[ANi] 测试番剧 - 05v2 [1080P][CHT][MP4]",
            "state": "downloading",
            "progress": 0.45,
            "tags": scheduler_module.subscription_tag(sub_id),
            "save_path": str(staging),
            "content_path": str(staging / "unused.mkv"),
        },
    ]

    FakeQB = _make_fake_qb_with_torrents(finished_torrents)
    fake_qb = FakeQB(finished_torrents, downloaded)
    monkeypatch.setattr(scheduler_module, "_qb_client", lambda s: fake_qb)

    # Source returns a release for ep 6 (not downloaded).
    release = RssRelease(
        title="[ANi] 测试番剧 - 06 [1080P][CHT][MP4]",
        torrent_url="https://example.test/ep6.torrent",
        guid="guid-6",
        bangumi_id="123",
    )

    class _FakeSource:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return None

        async def fetch_bangumi_releases(self, *a, **k):
            return [release]

        async def fetch_rss_url(self, *a, **k):
            return [release]

        async def fetch_latest_releases(self, *a, **k):
            return [release]

    monkeypatch.setattr(scheduler_module, "MikanSourceAdapter", _FakeSource)

    rows = await scheduler_module.get_subscription_episodes(settings, sub)

    # Should merge imported (S01E03), finished (S01E04), downloading (S01E05), RSS (S01E06).
    assert len(rows) == 4
    status_map = {(r["season"], r["episode"]): r["status"] for r in rows}
    assert status_map[(1, 3)] == "imported"
    assert status_map[(1, 4)] == "downloaded_not_imported"
    assert status_map[(1, 5)] == "downloading"
    assert status_map[(1, 6)] == "not_downloaded"

    # Progress on downloading row.
    ep5 = next(r for r in rows if r["episode"] == 5)
    assert ep5["progress"] == 45  # 0.45 * 100 rounded
    assert ep5["torrent_hash"] == "hash-5"


@pytest.mark.asyncio
async def test_push_episode_import_imports_finished_torrent(
    tmp_path: Path, monkeypatch
) -> None:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(scheduler_module, "get_engine", lambda *a, **k: engine)

    staging = tmp_path / "staging"
    library = tmp_path / "library"
    staging.mkdir()
    settings = Settings(
        STAGING_PATH=str(staging),
        JELLYFIN_LIBRARY_PATH=str(library),
        QB_CATEGORY="anime-rss",
    )

    with Session(engine) as session:
        sub = Subscription(
            name="测试番剧",
            bangumi_id="123",
            enabled=True,
            auto_download=True,
            parser_profile_id="builtin:mikan-basic",
        )
        session.add(sub)
        session.commit()
        session.refresh(sub)
        sub_id = sub.id

    downloaded = staging / "[ANi] 测试番剧 - 03 [1080P][CHT][MP4].mkv"
    downloaded.write_bytes(b"media")
    finished = [
        {
            "hash": "hash-3",
            "name": "[ANi] 测试番剧 - 03 [1080P][CHT][MP4]",
            "state": "uploading",
            "progress": 1.0,
            "tags": scheduler_module.subscription_tag(sub_id),
            "save_path": str(staging),
            "content_path": str(downloaded),
        }
    ]
    FakeQB = _make_fake_qb_with_torrents(finished)
    fake_qb = FakeQB(finished, downloaded)
    monkeypatch.setattr(scheduler_module, "_qb_client", lambda s: fake_qb)

    result = await scheduler_module.push_episode_import(settings, sub_id, 1, 3)

    assert result["result"] == "imported"
    assert result["destination"] is not None
    assert "S01E03" in result["destination"]

    expected = library / "测试番剧" / "Season 01" / "测试番剧 - S01E03.mkv"
    assert expected.exists()
    assert fake_qb.deleted == [("hash-3", True)]


@pytest.mark.asyncio
async def test_push_episode_import_no_finished_torrent(
    tmp_path: Path, monkeypatch
) -> None:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(scheduler_module, "get_engine", lambda *a, **k: engine)

    settings = Settings(STAGING_PATH=str(tmp_path / "staging"), QB_CATEGORY="anime-rss")

    with Session(engine) as session:
        sub = Subscription(
            name="测试", bangumi_id="123", enabled=True, auto_download=True
        )
        session.add(sub)
        session.commit()
        session.refresh(sub)
        sub_id = sub.id

    # No torrents at all.
    FakeQB = _make_fake_qb_with_torrents([])
    fake_qb = FakeQB([], tmp_path / "x.mkv")
    monkeypatch.setattr(scheduler_module, "_qb_client", lambda s: fake_qb)

    result = await scheduler_module.push_episode_import(settings, sub_id, 1, 3)
    assert result["result"] == "no_finished_torrent"


@pytest.mark.asyncio
async def test_push_episode_download_submits_matching_release(
    tmp_path: Path, monkeypatch
) -> None:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(scheduler_module, "get_engine", lambda *a, **k: engine)

    staging = tmp_path / "staging"
    staging.mkdir()
    settings = Settings(
        STAGING_PATH=str(staging),
        AUTO_DOWNLOAD_ENABLED=True,
        QB_CATEGORY="anime-rss",
    )

    with Session(engine) as session:
        sub = Subscription(
            name="测试番剧",
            bangumi_id="123",
            enabled=True,
            auto_download=True,
            parser_profile_id="builtin:mikan-basic",
        )
        session.add(sub)
        session.commit()
        session.refresh(sub)
        sub_id = sub.id

    # Pre-seed the seen_keys so the normal cycle would skip this release.
    with Session(engine) as session:
        sub = session.get(Subscription, sub_id)
        sub.seen_keys = ["123:unknown:01:e003"]
        session.add(sub)
        session.commit()

    # A release for ep 3 that matches the subscription (same bangumi_id).
    release = RssRelease(
        title="[ANi] 测试番剧 - 03 [1080P][CHT][MP4]",
        torrent_url="https://example.test/ep3.torrent",
        guid="guid-3",
        bangumi_id="123",
    )

    class _FakeSource:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return None

        async def fetch_bangumi_releases(self, *a, **k):
            return [release]

        async def fetch_rss_url(self, *a, **k):
            return [release]

        async def fetch_latest_releases(self, *a, **k):
            return [release]

    monkeypatch.setattr(scheduler_module, "MikanSourceAdapter", _FakeSource)

    FakeQB = _make_fake_qb_with_torrents([])
    fake_qb = FakeQB([], tmp_path / "x.mkv")
    monkeypatch.setattr(scheduler_module, "_qb_client", lambda s: fake_qb)

    with Session(engine) as session:
        sub = session.get(Subscription, sub_id)
        result = await scheduler_module.push_episode_download(settings, sub, 1, 3)

    assert result["result"] == "submitted"
    assert result["title"] == "[ANi] 测试番剧 - 03 [1080P][CHT][MP4]"
    # Verify it was submitted to qB with correct tag.
    assert fake_qb.submitted[0]["tags"] == scheduler_module.subscription_tag(sub_id)


@pytest.mark.asyncio
async def test_push_episode_download_returns_no_match_for_wrong_episode(
    tmp_path: Path, monkeypatch
) -> None:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(scheduler_module, "get_engine", lambda *a, **k: engine)

    staging = tmp_path / "staging"
    staging.mkdir()
    settings = Settings(
        STAGING_PATH=str(staging), AUTO_DOWNLOAD_ENABLED=True, QB_CATEGORY="anime-rss"
    )

    with Session(engine) as session:
        sub = Subscription(
            name="测试番剧", bangumi_id="123", enabled=True, auto_download=True
        )
        session.add(sub)
        session.commit()
        session.refresh(sub)
        sub_id = sub.id

    # Release for ep 4, but we ask for ep 3.
    release = RssRelease(
        title="[ANi] 测试番剧 - 04 [1080P][CHT][MP4]",
        torrent_url="https://example.test/ep4.torrent",
        guid="guid-4",
        bangumi_id="123",
    )

    class _FakeSource:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return None

        async def fetch_bangumi_releases(self, *a, **k):
            return [release]

        async def fetch_rss_url(self, *a, **k):
            return [release]

        async def fetch_latest_releases(self, *a, **k):
            return [release]

    monkeypatch.setattr(scheduler_module, "MikanSourceAdapter", _FakeSource)
    FakeQB = _make_fake_qb_with_torrents([])
    fake_qb = FakeQB([], tmp_path / "x.mkv")
    monkeypatch.setattr(scheduler_module, "_qb_client", lambda s: fake_qb)

    with Session(engine) as session:
        sub = session.get(Subscription, sub_id)
        result = await scheduler_module.push_episode_download(settings, sub, 1, 3)

    assert result["result"] == "no_match"
    assert result["title"] is None
    assert fake_qb.submitted == []


@pytest.mark.asyncio
async def test_submit_single_release_with_skip_dedupe(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify _submit_single_release with skip_dedupe=True still records an event."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(scheduler_module, "get_engine", lambda *a, **k: engine)

    staging = tmp_path / "staging"
    staging.mkdir()
    settings = Settings(
        STAGING_PATH=str(staging), AUTO_DOWNLOAD_ENABLED=True, QB_CATEGORY="anime-rss"
    )

    with Session(engine) as session:
        sub = Subscription(
            name="测试番剧", bangumi_id="123", enabled=True, auto_download=True
        )
        session.add(sub)
        session.commit()
        session.refresh(sub)

    release = RssRelease(
        title="[ANi] 测试番剧 - 03 [1080P][CHT][MP4]",
        torrent_url="https://example.test/ep3.torrent",
        guid="guid-3",
        bangumi_id="123",
    )

    FakeQB = _make_fake_qb_with_torrents([])
    fake_qb = FakeQB([], tmp_path / "x.mkv")
    monkeypatch.setattr(scheduler_module, "_qb_client", lambda s: fake_qb)

    stats: dict[str, int] = {"submitted": 0, "completed": 0, "errors": 0}
    with Session(engine) as session:
        key = await scheduler_module._submit_single_release(
            settings,
            fake_qb,
            session,
            sub,
            release,
            stats,
            skip_dedupe=True,
        )

    assert key is not None
    assert stats["submitted"] == 1
    assert fake_qb.submitted[0]["tags"] == scheduler_module.subscription_tag(sub.id)
