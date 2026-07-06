from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.services.parser_profiles import ParsedTitle, parse_with_builtin_profile
from app.services.rss import RssRelease


@dataclass(frozen=True)
class ReleaseDecision:
    matched: bool
    reason: str
    dedupe_key: str | None
    release: RssRelease
    parsed: ParsedTitle | None = None


def decide_release_for_subscription(
    release: RssRelease, subscription: Any
) -> ReleaseDecision:
    if not _get(subscription, "enabled", True):
        return ReleaseDecision(False, "subscription disabled", None, release)

    bangumi_id = _get(subscription, "bangumi_id")
    if bangumi_id and release.bangumi_id and str(bangumi_id) != release.bangumi_id:
        return ReleaseDecision(False, "bangumi mismatch", None, release)

    provider_id = _get(subscription, "provider_id")
    if provider_id and release.provider_id and str(provider_id) != release.provider_id:
        return ReleaseDecision(False, "provider mismatch", None, release)

    title_lower = release.title.lower()
    include_keywords = [
        keyword.lower()
        for keyword in _get(subscription, "include_keywords", [])
        if keyword
    ]
    exclude_keywords = [
        keyword.lower()
        for keyword in _get(subscription, "exclude_keywords", [])
        if keyword
    ]
    if include_keywords and not all(
        keyword in title_lower for keyword in include_keywords
    ):
        return ReleaseDecision(False, "include keywords not satisfied", None, release)
    if any(keyword in title_lower for keyword in exclude_keywords):
        return ReleaseDecision(False, "exclude keyword matched", None, release)

    try:
        parsed = parse_with_builtin_profile(
            _get(subscription, "parser_profile_id", "builtin:mikan-basic"),
            release.title,
        )
    except ValueError as exc:
        return ReleaseDecision(False, f"parser failed: {exc}", None, release)

    quality = _get(subscription, "quality")
    if quality and parsed.quality and quality.lower() not in parsed.quality.lower():
        return ReleaseDecision(False, "quality mismatch", None, release, parsed)

    dedupe_key = build_dedupe_key(release, parsed, subscription)
    seen_keys = set(_get(subscription, "seen_keys", []) or [])
    if dedupe_key in seen_keys:
        return ReleaseDecision(False, "duplicate release", dedupe_key, release, parsed)

    return ReleaseDecision(True, "matched", dedupe_key, release, parsed)


def build_dedupe_key(
    release: RssRelease, parsed: ParsedTitle | None, subscription: Any | None = None
) -> str:
    bangumi_id = (
        _get(subscription, "bangumi_id")
        if subscription is not None
        else release.bangumi_id
    )
    provider_id = (
        _get(subscription, "provider_id")
        if subscription is not None
        else release.provider_id
    )
    if parsed and parsed.episode is not None:
        return ":".join(
            [
                str(bangumi_id or release.bangumi_id or "unknown-bangumi"),
                str(provider_id or release.provider_id or "unknown-provider"),
                f"s{parsed.season or 1:02d}",
                f"e{parsed.episode:03d}",
            ]
        )
    return release.guid or release.torrent_url or release.title


def _get(source: Any, name: str, default: Any = None) -> Any:
    if isinstance(source, dict):
        return source.get(name, default)
    return getattr(source, name, default)
