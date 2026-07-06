from pathlib import Path

from app.services.importer import (
    build_jellyfin_episode_path,
    normalize_filename,
    plan_hardlink_import,
    plan_move_import,
)
from app.services.parser_profiles import ParsedTitle


def test_safe_filename_normalization_removes_path_separators() -> None:
    assert normalize_filename('A/B:C*D? "E"') == "A B C D E"
    assert normalize_filename("   ") == "Untitled"


def test_jellyfin_episode_path_generation() -> None:
    parsed = ParsedTitle(title="Test: Show", season=2, episode=3)

    destination = build_jellyfin_episode_path("/library", parsed, extension=".mkv")

    assert destination == Path("/library/Test Show/Season 02/Test Show - S02E03.mkv")


def test_hardlink_import_dry_run_does_not_create_destination(tmp_path: Path) -> None:
    source = tmp_path / "downloads" / "episode.mkv"
    source.parent.mkdir()
    source.write_bytes(b"media")
    library = tmp_path / "library"
    parsed = ParsedTitle(title="Test Show", season=1, episode=1)

    plan = plan_hardlink_import(source, library, parsed, execute=False)

    assert plan.can_import is True
    assert plan.performed is False
    assert plan.destination_path.exists() is False


def test_hardlink_import_execute_verifies_link_and_refuses_overwrite(
    tmp_path: Path,
) -> None:
    source = tmp_path / "downloads" / "episode.mkv"
    source.parent.mkdir()
    source.write_bytes(b"media")
    parsed = ParsedTitle(title="Test Show", season=1, episode=1)

    first = plan_hardlink_import(source, tmp_path / "library", parsed, execute=True)
    second = plan_hardlink_import(source, tmp_path / "library", parsed, execute=True)

    assert first.performed is True
    assert first.destination_path.exists()
    assert source.stat().st_ino == first.destination_path.stat().st_ino
    assert second.can_import is False
    assert second.reason == "destination already exists"


def test_move_import_relocates_file_and_consumes_source(tmp_path: Path) -> None:
    source = tmp_path / "staging" / "episode.mkv"
    source.parent.mkdir()
    source.write_bytes(b"media")
    library = tmp_path / "library"
    parsed = ParsedTitle(title="Test Show", season=1, episode=1)

    plan = plan_move_import(source, library, parsed, execute=True)

    assert plan.performed is True
    assert plan.destination_path.exists()
    assert plan.destination_path.read_bytes() == b"media"
    assert source.exists() is False  # moved, nothing left to seed


def test_move_import_dry_run_keeps_source(tmp_path: Path) -> None:
    source = tmp_path / "staging" / "episode.mkv"
    source.parent.mkdir()
    source.write_bytes(b"media")
    parsed = ParsedTitle(title="Test Show", season=1, episode=2)

    plan = plan_move_import(source, tmp_path / "library", parsed, execute=False)

    assert plan.can_import is True
    assert plan.performed is False
    assert source.exists() is True
    assert plan.destination_path.exists() is False


def test_move_import_refuses_existing_destination(tmp_path: Path) -> None:
    source = tmp_path / "staging" / "episode.mkv"
    source.parent.mkdir()
    source.write_bytes(b"media")
    parsed = ParsedTitle(title="Test Show", season=1, episode=1)

    first = plan_move_import(source, tmp_path / "library", parsed, execute=True)

    second_source = tmp_path / "staging" / "episode2.mkv"
    second_source.write_bytes(b"media2")
    second = plan_move_import(second_source, tmp_path / "library", parsed, execute=True)

    assert first.performed is True
    assert second.can_import is False
    assert second.reason == "destination already exists"
    assert second_source.exists() is True
