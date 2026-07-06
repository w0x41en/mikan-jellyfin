from __future__ import annotations

import json
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ParsedTitle:
    title: str
    episode: int | None = None
    season: int | None = 1
    subgroup: str | None = None
    quality: str | None = None
    source_title: str | None = None


@dataclass(frozen=True)
class ParserProfile:
    id: str
    name: str
    type: str
    description: str


@dataclass(frozen=True)
class ParserRunResult:
    success: bool
    parsed: ParsedTitle | None = None
    error: str | None = None
    stdout: str = ""
    stderr: str = ""


BUILTIN_PROFILES: tuple[ParserProfile, ...] = (
    ParserProfile(
        id="builtin:mikan-basic",
        name="Mikan basic",
        type="builtin",
        description="Parses common Mikan release titles with subgroup, episode, and quality tokens.",
    ),
    ParserProfile(
        id="builtin:strict-sxe",
        name="Strict SxxEyy",
        type="builtin",
        description="Parses titles containing explicit SxxEyy episode notation.",
    ),
)

ALLOWED_OUTPUT_KEYS = {
    "title",
    "episode",
    "season",
    "subgroup",
    "quality",
    "source_title",
}


def list_parser_profiles() -> list[ParserProfile]:
    return list(BUILTIN_PROFILES)


def parse_with_builtin_profile(profile_id: str, title: str) -> ParsedTitle:
    if profile_id == "builtin:mikan-basic":
        return parse_mikan_title(title)
    if profile_id == "builtin:strict-sxe":
        return parse_strict_sxe_title(title)
    raise ValueError(f"unknown parser profile: {profile_id}")


def parse_mikan_title(title: str) -> ParsedTitle:
    source_title = title.strip()
    subgroup: str | None = None
    working = source_title

    subgroup_match = re.match(r"^\[(?P<subgroup>[^\]]+)\]\s*(?P<rest>.+)$", working)
    if subgroup_match:
        subgroup = subgroup_match.group("subgroup").strip()
        working = subgroup_match.group("rest").strip()

    quality = _extract_quality(working)
    episode = _extract_episode(working)
    season = _extract_season(working)
    series = _extract_series_name(working)
    return ParsedTitle(
        title=series,
        episode=episode,
        season=season,
        subgroup=subgroup,
        quality=quality,
        source_title=source_title,
    )


def parse_strict_sxe_title(title: str) -> ParsedTitle:
    source_title = title.strip()
    match = re.search(
        r"\bS(?P<season>\d{1,2})E(?P<episode>\d{1,3})\b", source_title, re.IGNORECASE
    )
    if not match:
        raise ValueError("title does not contain SxxEyy notation")
    series = source_title[: match.start()].strip(" -_.")
    series = re.sub(r"^\[[^\]]+\]\s*", "", series).strip()
    if not series:
        series = source_title
    return ParsedTitle(
        title=_clean_series_name(series),
        episode=int(match.group("episode")),
        season=int(match.group("season")),
        subgroup=_extract_subgroup(source_title),
        quality=_extract_quality(source_title),
        source_title=source_title,
    )


def run_python_parser(
    script_path: str | Path,
    payload: dict[str, Any],
    *,
    timeout_seconds: float = 3.0,
    max_output_bytes: int = 64 * 1024,
) -> ParserRunResult:
    path = Path(script_path)
    if not path.exists() or not path.is_file():
        return ParserRunResult(success=False, error="parser script does not exist")

    input_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    try:
        completed = subprocess.run(
            [sys.executable, str(path)],
            input=input_bytes,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return ParserRunResult(success=False, error="parser timed out")
    except OSError as exc:
        return ParserRunResult(success=False, error=f"parser failed to start: {exc}")

    if (
        len(completed.stdout) > max_output_bytes
        or len(completed.stderr) > max_output_bytes
    ):
        return ParserRunResult(success=False, error="parser output exceeded limit")

    stdout = completed.stdout.decode("utf-8", errors="replace")
    stderr = completed.stderr.decode("utf-8", errors="replace")
    if completed.returncode != 0:
        return ParserRunResult(
            success=False, error="parser exited non-zero", stdout=stdout, stderr=stderr
        )

    try:
        output = json.loads(stdout)
    except json.JSONDecodeError:
        return ParserRunResult(
            success=False,
            error="parser returned invalid JSON",
            stdout=stdout,
            stderr=stderr,
        )

    parsed, error = validate_parser_output(output)
    if error:
        return ParserRunResult(success=False, error=error, stdout=stdout, stderr=stderr)
    return ParserRunResult(success=True, parsed=parsed, stdout=stdout, stderr=stderr)


def validate_parser_output(output: Any) -> tuple[ParsedTitle | None, str | None]:
    if not isinstance(output, dict):
        return None, "parser output must be a JSON object"
    unknown_keys = set(output) - ALLOWED_OUTPUT_KEYS
    if unknown_keys:
        return None, f"parser output contains unknown keys: {sorted(unknown_keys)}"

    title = output.get("title")
    if not isinstance(title, str) or not title.strip():
        return None, "parser output title must be a non-empty string"

    episode = output.get("episode")
    season = output.get("season", 1)
    if episode is not None and (not isinstance(episode, int) or episode <= 0):
        return None, "parser output episode must be a positive integer or null"
    if season is not None and (not isinstance(season, int) or season <= 0):
        return None, "parser output season must be a positive integer or null"

    for optional_string in ["subgroup", "quality", "source_title"]:
        value = output.get(optional_string)
        if value is not None and not isinstance(value, str):
            return None, f"parser output {optional_string} must be a string or null"

    return ParsedTitle(
        title=title.strip(),
        episode=episode,
        season=season,
        subgroup=_optional_str(output.get("subgroup")),
        quality=_optional_str(output.get("quality")),
        source_title=_optional_str(output.get("source_title")),
    ), None


def parsed_title_to_dict(parsed: ParsedTitle) -> dict[str, Any]:
    return asdict(parsed)


def _extract_subgroup(title: str) -> str | None:
    match = re.match(r"^\[([^\]]+)\]", title.strip())
    return match.group(1).strip() if match else None


def _extract_quality(title: str) -> str | None:
    for token in re.findall(r"\[([^\]]+)\]", title):
        if re.search(
            r"\b(?:2160p|1080p|720p|480p|4K|UHD|FHD|HD)\b", token, re.IGNORECASE
        ):
            return token.strip()
    inline = re.search(
        r"\b(2160p|1080p|720p|480p|4K|UHD|FHD|HD)\b", title, re.IGNORECASE
    )
    return inline.group(1) if inline else None


CJK_NUMERALS = {
    "一": 1,
    "二": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
    "十": 10,
}

# Episode markers, tried in order against the bracket-stripped title. Each
# captures an ``episode`` group. The series name is cut at the earliest match.
_EPISODE_PATTERNS = (
    r"(?:^|\s)-\s*(?P<episode>\d{1,3})(?:v\d+)?(?=\s|$)",
    r"第\s*(?P<episode>\d{1,3})\s*(?:話|话|集|话)",
    r"(?:EP|E|#)\s*(?P<episode>\d{1,3})(?=\s|$)",
)


def _strip_brackets(title: str) -> str:
    return re.sub(r"\[[^\]]+\]", " ", title)


def _extract_episode(title: str) -> int | None:
    stripped = _strip_brackets(title)
    sxe = re.search(
        r"\bS(?P<season>\d{1,2})E(?P<episode>\d{1,3})\b", stripped, re.IGNORECASE
    )
    if sxe:
        return int(sxe.group("episode"))

    for pattern in _EPISODE_PATTERNS:
        match = re.search(pattern, stripped, re.IGNORECASE)
        if match:
            return int(match.group("episode"))
    return None


def _extract_season(title: str) -> int:
    stripped = _strip_brackets(title)
    sxe = re.search(r"\bS(?P<season>\d{1,2})E\d{1,3}\b", stripped, re.IGNORECASE)
    if sxe:
        return int(sxe.group("season"))

    season_token = re.search(
        r"\bSeason\s*(?P<season>\d{1,2})\b|\bS(?P<season2>\d{1,2})\b(?!\s*E\d)",
        stripped,
        re.IGNORECASE,
    )
    if season_token:
        value = season_token.group("season") or season_token.group("season2")
        if value:
            return int(value)

    cjk = re.search(r"第\s*(?P<season>[0-9一二三四五六七八九十]+)\s*[季期]", stripped)
    if cjk:
        token = cjk.group("season")
        if token.isdigit():
            return int(token)
        if token in CJK_NUMERALS:
            return CJK_NUMERALS[token]
    return 1


def _extract_series_name(title: str) -> str:
    without_brackets = _strip_brackets(title)
    # Cut at the earliest structural marker: episode/season notation or a
    # secondary alt-title after "/". Keeps the primary series name only.
    cut_points: list[int] = []
    markers = [
        r"\bS\d{1,2}E\d{1,3}\b",
        r"\bS(?:eason)?\s*\d{1,2}\b",
        r"\s-\s*\d{1,3}(?:v\d+)?(?=\s|$)",
        r"第\s*[0-9一二三四五六七八九十]+\s*(?:話|话|集|季|期)",
        r"(?:\bEP|\bE|#)\s*\d{1,3}(?=\s|$)",
        r"\s/\s",
    ]
    for marker in markers:
        match = re.search(marker, without_brackets, re.IGNORECASE)
        if match:
            cut_points.append(match.start())
    if cut_points:
        without_brackets = without_brackets[: min(cut_points)]
    return _clean_series_name(without_brackets)


def _clean_series_name(value: str) -> str:
    cleaned = re.sub(r"\s+", " ", value).strip(" -_./")
    return cleaned or "Unknown Series"


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    return str(value).strip() or None
