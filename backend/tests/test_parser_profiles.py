from pathlib import Path

import pytest

from app.services.parser_profiles import (
    parse_mikan_title,
    parse_strict_sxe_title,
    run_python_parser,
)


# Regression table for parse_mikan_title. Each row is a real-world Mikan release
# title and the fields we expect to extract. When the user reports a title that
# parses wrong, add a row here (see .trellis/spec/backend/parser-guidelines.md).
# Columns: title, expected_title, episode, season, subgroup, quality
MIKAN_TITLE_CASES = [
    pytest.param(
        "[ANi]  女神「异世界转生想成为什么」我「勇者的肋骨」 - 09 [1080P][Baha][WEB-DL][AAC AVC][CHT][MP4]",
        "女神「异世界转生想成为什么」我「勇者的肋骨」",
        9,
        1,
        "ANi",
        "1080P",
        id="cjk-brackets-dash-episode",
    ),
    pytest.param(
        "[Lilith-Raws] Sousou no Frieren - 01 [Baha][WEB-DL][1080p][CHT]",
        "Sousou no Frieren",
        1,
        1,
        "Lilith-Raws",
        "1080p",
        id="romaji-dash-episode",
    ),
    pytest.param(
        "[SubsPlease] Frieren - 12 (1080p) [ABCD1234].mkv",
        "Frieren",
        12,
        1,
        "SubsPlease",
        "1080p",
        id="paren-quality-and-hash-suffix",
    ),
    pytest.param(
        "[喵萌奶茶屋&LoliHouse] 葬送的芙莉莲 / Sousou no Frieren - 28 [WebRip 1080p HEVC-10bit AAC][简繁日内封字幕]",
        "葬送的芙莉莲",
        28,
        1,
        "喵萌奶茶屋&LoliHouse",
        "WebRip 1080p HEVC-10bit AAC",
        id="dual-title-slash-cut",
    ),
    pytest.param(
        "[北宇治字幕组] 孤独摇滚 第二季 / Bocchi the Rock S02 - 05 [WebRip 1080p]",
        "孤独摇滚",
        5,
        2,
        "北宇治字幕组",
        "WebRip 1080p",
        id="cjk-season-numeral",
    ),
    pytest.param(
        "[ANi] 我推的孩子 - 09v2 [1080P][Baha][WEB-DL]",
        "我推的孩子",
        9,
        1,
        "ANi",
        "1080P",
        id="versioned-episode-09v2",
    ),
    pytest.param(
        "[Group] Show Name S02E03 [1080p]",
        "Show Name",
        3,
        2,
        "Group",
        "1080p",
        id="sxe-notation",
    ),
    pytest.param(
        "[桜都字幕组] 葬送的芙莉莲 第13話 [1080p]",
        "葬送的芙莉莲",
        13,
        1,
        "桜都字幕组",
        "1080p",
        id="cjk-episode-marker-話",
    ),
    pytest.param(
        "[Sakurato] Movie Title [1080p][BDRip]",
        "Movie Title",
        None,
        1,
        "Sakurato",
        "1080p",
        id="movie-no-episode",
    ),
    pytest.param(
        "[Nekomoe kissaten] Some Show - 第 7 集 [WEBrip 1080p]",
        "Some Show",
        7,
        1,
        "Nekomoe kissaten",
        "WEBrip 1080p",
        id="spaced-cjk-episode-集",
    ),
]


@pytest.mark.parametrize(
    "title,expected_title,episode,season,subgroup,quality",
    MIKAN_TITLE_CASES,
)
def test_parse_mikan_title_regression_table(
    title: str,
    expected_title: str,
    episode: int | None,
    season: int,
    subgroup: str,
    quality: str,
) -> None:
    parsed = parse_mikan_title(title)

    assert parsed.subgroup == subgroup
    assert parsed.title == expected_title
    assert parsed.episode == episode
    assert parsed.season == season
    assert parsed.quality == quality


def test_builtin_mikan_parser_extracts_common_release_fields() -> None:
    parsed = parse_mikan_title(
        "[Lilith-Raws] Sousou no Frieren - 01 [Baha][WEB-DL][1080p][CHT]"
    )

    assert parsed.subgroup == "Lilith-Raws"
    assert parsed.title == "Sousou no Frieren"
    assert parsed.episode == 1
    assert parsed.season == 1
    assert parsed.quality == "1080p"


def test_strict_sxe_parser_extracts_season_episode() -> None:
    parsed = parse_strict_sxe_title("[SubsPlease] Example Show S02E03 [1080p]")

    assert parsed.title == "Example Show"
    assert parsed.season == 2
    assert parsed.episode == 3
    assert parsed.quality == "1080p"


def test_python_parser_runner_accepts_valid_schema(tmp_path: Path) -> None:
    script = _script(
        tmp_path,
        "valid_parser.py",
        """
import json
import sys
payload = json.load(sys.stdin.buffer)
print(json.dumps({"title": payload["title"], "episode": 1, "season": 1}))
""",
    )

    result = run_python_parser(script, {"title": "Example"}, timeout_seconds=1)

    assert result.success is True
    assert result.parsed is not None
    assert result.parsed.title == "Example"
    assert result.parsed.episode == 1


def test_python_parser_runner_fails_closed_on_invalid_json(tmp_path: Path) -> None:
    script = _script(tmp_path, "invalid_json.py", "print('not json')")

    result = run_python_parser(script, {"title": "Example"}, timeout_seconds=1)

    assert result.success is False
    assert result.error == "parser returned invalid JSON"


def test_python_parser_runner_fails_closed_on_non_zero(tmp_path: Path) -> None:
    script = _script(
        tmp_path,
        "non_zero.py",
        """
import sys
print("bad", file=sys.stderr)
raise SystemExit(2)
""",
    )

    result = run_python_parser(script, {"title": "Example"}, timeout_seconds=1)

    assert result.success is False
    assert result.error == "parser exited non-zero"
    assert "bad" in result.stderr


def test_python_parser_runner_fails_closed_on_schema_mismatch(tmp_path: Path) -> None:
    script = _script(tmp_path, "schema_mismatch.py", 'print("{\\"episode\\": 1}")')

    result = run_python_parser(script, {"title": "Example"}, timeout_seconds=1)

    assert result.success is False
    assert result.error == "parser output title must be a non-empty string"


def test_python_parser_runner_fails_closed_on_timeout(tmp_path: Path) -> None:
    script = _script(
        tmp_path,
        "timeout.py",
        """
import time
time.sleep(5)
""",
    )

    result = run_python_parser(script, {"title": "Example"}, timeout_seconds=0.1)

    assert result.success is False
    assert result.error == "parser timed out"


def _script(tmp_path: Path, name: str, body: str) -> Path:
    path = tmp_path / name
    path.write_text(body.strip() + "\n", encoding="utf-8")
    return path
