from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import parse_qs, urlparse
from xml.etree import ElementTree


@dataclass(frozen=True)
class RssRelease:
    title: str
    torrent_url: str | None = None
    guid: str | None = None
    published_at: datetime | None = None
    bangumi_id: str | None = None
    provider_id: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


def parse_rss_feed(xml_text: str | bytes) -> list[RssRelease]:
    try:
        root = ElementTree.fromstring(xml_text)
    except ElementTree.ParseError as exc:
        raise ValueError("invalid RSS XML") from exc

    channel_node = _first_child(root, "channel")
    channel = channel_node if channel_node is not None else root
    releases: list[RssRelease] = []
    for item in _children(channel, "item"):
        title = _child_text(item, "title")
        if not title:
            continue

        link = _child_text(item, "link")
        guid = _child_text(item, "guid")
        enclosure_url = _first_enclosure_url(item)
        torrent_url = enclosure_url or _first_torrent_url(item) or link
        published_at = parse_rss_datetime(
            _child_text(item, "pubDate")
            or _child_text(item, "published")
            or _nested_torrent_pubdate(item)
        )
        ids = _extract_known_ids(
            " ".join(value for value in [link, guid, torrent_url] if value)
        )
        raw = {
            "link": link,
            "guid": guid,
            "pubDate": _child_text(item, "pubDate"),
            "enclosure": enclosure_url,
        }
        releases.append(
            RssRelease(
                title=title,
                torrent_url=torrent_url,
                guid=guid or torrent_url or title,
                published_at=published_at,
                bangumi_id=ids.get("bangumi_id"),
                provider_id=ids.get("provider_id"),
                raw=raw,
            )
        )
    return releases


def parse_rss_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError, OverflowError):
        pass
    # Mikan's nested <torrent><pubDate> uses ISO-8601 (e.g. 2026-06-03T02:11:41.887852)
    # rather than RFC822, so fall back to fromisoformat.
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _nested_torrent_pubdate(item: ElementTree.Element) -> str | None:
    """Mikan nests pubDate inside the namespaced <torrent> element, not <item>."""
    for child in list(item):
        if _local_name(child.tag).lower() == "torrent":
            nested = _child_text(child, "pubDate")
            if nested:
                return nested
    return None


def _first_child(
    element: ElementTree.Element, local_name: str
) -> ElementTree.Element | None:
    return next(_children(element, local_name), None)


def _children(element: ElementTree.Element, local_name: str):
    for child in list(element):
        if _local_name(child.tag) == local_name:
            yield child


def _child_text(element: ElementTree.Element, local_name: str) -> str | None:
    child = _first_child(element, local_name)
    if child is None or child.text is None:
        return None
    value = child.text.strip()
    return value or None


def _first_enclosure_url(item: ElementTree.Element) -> str | None:
    enclosure = _first_child(item, "enclosure")
    if enclosure is None:
        return None
    return enclosure.attrib.get("url")


def _first_torrent_url(item: ElementTree.Element) -> str | None:
    for child in list(item):
        if (
            _local_name(child.tag).lower() in {"torrent", "magnet", "url"}
            and child.text
        ):
            return child.text.strip()
    return None


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def _extract_known_ids(value: str) -> dict[str, str]:
    ids: dict[str, str] = {}
    if not value:
        return ids

    for parsed_url in re.findall(r"https?://[^\s<>]+", value):
        parsed = urlparse(parsed_url)
        query = parse_qs(parsed.query)
        if "bangumiId" in query:
            ids["bangumi_id"] = query["bangumiId"][0]
        if "subgroupid" in query:
            ids["provider_id"] = query["subgroupid"][0]

        bangumi_match = re.search(r"/Home/Bangumi/(\d+)", parsed.path)
        if bangumi_match:
            ids["bangumi_id"] = bangumi_match.group(1)
    return ids
