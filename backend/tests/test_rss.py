from app.services.rss import parse_rss_feed


def test_parse_mikan_compatible_rss_item() -> None:
    rss = """
    <rss version="2.0">
      <channel>
        <item>
          <title>[Lilith-Raws] Test Show - 01 [1080p][CHT]</title>
          <link>https://mikanani.me/Home/Bangumi/123</link>
          <guid>https://mikanani.me/RSS/Bangumi?bangumiId=123&amp;subgroupid=456</guid>
          <pubDate>Sat, 06 Jun 2026 10:00:00 GMT</pubDate>
          <enclosure url="https://example.test/test-show-01.torrent" type="application/x-bittorrent" />
        </item>
      </channel>
    </rss>
    """

    releases = parse_rss_feed(rss)

    assert len(releases) == 1
    release = releases[0]
    assert release.title == "[Lilith-Raws] Test Show - 01 [1080p][CHT]"
    assert release.torrent_url == "https://example.test/test-show-01.torrent"
    assert (
        release.guid == "https://mikanani.me/RSS/Bangumi?bangumiId=123&subgroupid=456"
    )
    assert release.bangumi_id == "123"
    assert release.provider_id == "456"
    assert release.published_at is not None


def test_parse_rss_skips_items_without_title() -> None:
    rss = "<rss><channel><item><link>https://example.test/torrent</link></item></channel></rss>"

    assert parse_rss_feed(rss) == []


def test_parse_provider_feed_with_nested_iso_pubdate() -> None:
    """Mikan provider feeds (bangumiId&subgroupid) nest an ISO-8601 pubDate
    inside a namespaced <torrent> element rather than at <item> level."""
    rss = """<?xml version="1.0" encoding="utf-8"?>
    <rss version="2.0">
      <channel>
        <title>Mikan Project - 女神「异世界转生想成为什么」我「勇者的肋骨」</title>
        <item>
          <guid isPermaLink="false">[ANi]  女神「异世界转生想成为什么」我「勇者的肋骨」 - 09 [1080P][Baha][WEB-DL][AAC AVC][CHT][MP4]</guid>
          <link>https://mikan.example/Home/Episode/abc123</link>
          <title>[ANi]  女神「异世界转生想成为什么」我「勇者的肋骨」 - 09 [1080P][Baha][WEB-DL][AAC AVC][CHT][MP4]</title>
          <torrent xmlns="https://mikan.example/0.1/">
            <link>https://mikan.example/Home/Episode/abc123</link>
            <contentLength>774268544</contentLength>
            <pubDate>2026-06-03T02:11:41.887852</pubDate>
          </torrent>
          <enclosure type="application/x-bittorrent" length="774268544" url="https://mikan.example/Download/20260603/abc123.torrent" />
        </item>
      </channel>
    </rss>
    """

    releases = parse_rss_feed(rss)

    assert len(releases) == 1
    release = releases[0]
    assert (
        release.torrent_url == "https://mikan.example/Download/20260603/abc123.torrent"
    )
    assert release.published_at is not None
    assert release.published_at.year == 2026
    assert release.published_at.month == 6
    assert release.published_at.day == 3
