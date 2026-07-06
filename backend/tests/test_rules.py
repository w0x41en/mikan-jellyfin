from types import SimpleNamespace

from app.services.rss import RssRelease
from app.services.rules import decide_release_for_subscription


def test_subscription_rule_matches_and_builds_episode_dedupe_key() -> None:
    subscription = SimpleNamespace(
        enabled=True,
        bangumi_id="123",
        provider_id="456",
        include_keywords=["Test Show"],
        exclude_keywords=["720p"],
        quality="1080p",
        parser_profile_id="builtin:mikan-basic",
        seen_keys=[],
    )
    release = RssRelease(
        title="[Sub] Test Show - 01 [1080p]",
        torrent_url="https://example.test/1.torrent",
        guid="guid-1",
        bangumi_id="123",
        provider_id="456",
    )

    decision = decide_release_for_subscription(release, subscription)

    assert decision.matched is True
    assert decision.reason == "matched"
    assert decision.dedupe_key == "123:456:s01:e001"


def test_subscription_rule_rejects_duplicate_release() -> None:
    subscription = SimpleNamespace(
        enabled=True,
        bangumi_id="123",
        provider_id="456",
        include_keywords=[],
        exclude_keywords=[],
        quality=None,
        parser_profile_id="builtin:mikan-basic",
        seen_keys=["123:456:s01:e001"],
    )
    release = RssRelease(
        title="[Sub] Test Show - 01 [1080p]",
        bangumi_id="123",
        provider_id="456",
    )

    decision = decide_release_for_subscription(release, subscription)

    assert decision.matched is False
    assert decision.reason == "duplicate release"


def test_subscription_rule_rejects_excluded_keyword() -> None:
    subscription = {
        "enabled": True,
        "include_keywords": [],
        "exclude_keywords": ["720p"],
        "parser_profile_id": "builtin:mikan-basic",
        "seen_keys": [],
    }
    release = RssRelease(title="[Sub] Test Show - 01 [720p]")

    decision = decide_release_for_subscription(release, subscription)

    assert decision.matched is False
    assert decision.reason == "exclude keyword matched"
