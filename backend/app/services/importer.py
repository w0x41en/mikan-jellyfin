from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ImportPlan:
    source_path: Path
    destination_path: Path
    can_import: bool
    performed: bool
    reason: str


RESERVED_FILENAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{number}" for number in range(1, 10)),
    *(f"LPT{number}" for number in range(1, 10)),
}


def normalize_filename(value: str, *, fallback: str = "Untitled") -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", value)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    if not cleaned:
        cleaned = fallback
    if cleaned.upper() in RESERVED_FILENAMES:
        cleaned = f"_{cleaned}"
    return cleaned[:180]


def build_jellyfin_episode_path(
    library_path: str | Path,
    parsed: Any,
    *,
    source_path: str | Path | None = None,
    extension: str | None = None,
    series_name: str | None = None,
) -> Path:
    title = series_name or _get(parsed, "title")
    episode = _get(parsed, "episode")
    season = _get(parsed, "season", 1) or 1
    if not title:
        raise ValueError("parsed title is required")
    if not isinstance(episode, int) or episode <= 0:
        raise ValueError("episode must be a positive integer")
    if not isinstance(season, int) or season <= 0:
        raise ValueError("season must be a positive integer")

    suffix = extension or (Path(source_path).suffix if source_path else ".mkv")
    if not suffix.startswith("."):
        suffix = f".{suffix}"

    safe_series = normalize_filename(str(title), fallback="Unknown Series")
    filename = f"{safe_series} - S{season:02d}E{episode:02d}{suffix}"
    destination = (
        Path(library_path)
        / safe_series
        / f"Season {season:02d}"
        / normalize_filename(filename)
    )
    return _ensure_under_base(Path(library_path), destination)


def plan_hardlink_import(
    source_path: str | Path,
    library_path: str | Path,
    parsed: Any,
    *,
    series_name: str | None = None,
    execute: bool = False,
) -> ImportPlan:
    source = Path(source_path)
    destination = build_jellyfin_episode_path(
        library_path,
        parsed,
        source_path=source,
        series_name=series_name,
    )

    if not source.exists():
        return ImportPlan(
            source, destination, False, False, "source file does not exist"
        )
    if not source.is_file():
        return ImportPlan(
            source, destination, False, False, "source path is not a file"
        )
    if destination.exists():
        return ImportPlan(
            source, destination, False, False, "destination already exists"
        )

    if not execute:
        return ImportPlan(source, destination, True, False, "ready")

    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(source, destination)
    except FileExistsError:
        return ImportPlan(
            source, destination, False, False, "destination already exists"
        )
    except OSError as exc:
        return ImportPlan(source, destination, False, False, f"hardlink failed: {exc}")

    if not _same_inode(source, destination):
        try:
            destination.unlink(missing_ok=True)
        finally:
            return ImportPlan(
                source, destination, False, False, "hardlink verification failed"
            )

    return ImportPlan(source, destination, True, True, "imported")


def plan_move_import(
    source_path: str | Path,
    library_path: str | Path,
    parsed: Any,
    *,
    series_name: str | None = None,
    execute: bool = False,
) -> ImportPlan:
    """Move + rename a finished file into the Jellyfin library.

    Used when the download and library share a filesystem that cannot hardlink
    (e.g. a VMware shared folder), and seeding is not wanted: the source is
    consumed by the move so nothing is left to seed.
    """
    source = Path(source_path)
    destination = build_jellyfin_episode_path(
        library_path,
        parsed,
        source_path=source,
        series_name=series_name,
    )

    if not source.exists():
        return ImportPlan(
            source, destination, False, False, "source file does not exist"
        )
    if not source.is_file():
        return ImportPlan(
            source, destination, False, False, "source path is not a file"
        )
    if destination.exists():
        return ImportPlan(
            source, destination, False, False, "destination already exists"
        )

    if not execute:
        return ImportPlan(source, destination, True, False, "ready")

    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        shutil.move(os.fspath(source), os.fspath(destination))
    except OSError as exc:
        return ImportPlan(source, destination, False, False, f"move failed: {exc}")

    if not destination.exists():
        return ImportPlan(source, destination, False, False, "move verification failed")

    return ImportPlan(source, destination, True, True, "imported")


def _same_inode(left: Path, right: Path) -> bool:
    left_stat = left.stat()
    right_stat = right.stat()
    return (
        left_stat.st_ino == right_stat.st_ino and left_stat.st_dev == right_stat.st_dev
    )


def _ensure_under_base(base: Path, destination: Path) -> Path:
    resolved_base = base.resolve(strict=False)
    resolved_destination = destination.resolve(strict=False)
    try:
        resolved_destination.relative_to(resolved_base)
    except ValueError as exc:
        raise ValueError("destination escapes library path") from exc
    return destination


def _get(source: Any, name: str, default: Any = None) -> Any:
    if isinstance(source, dict):
        return source.get(name, default)
    return getattr(source, name, default)
