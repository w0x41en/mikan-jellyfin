from __future__ import annotations

from dataclasses import dataclass
from html import unescape
from html.parser import HTMLParser
import re
from urllib.parse import urlencode, urljoin

import httpx

from app.services.rss import RssRelease, parse_rss_feed


@dataclass(frozen=True)
class SourcePreview:
    classic_rss_url: str
    classic_home_url: str
    bangumi_rss_url: str | None = None
    provider_rss_url: str | None = None
    bangumi_home_url: str | None = None


@dataclass(frozen=True)
class BangumiCatalogEntry:
    id: str
    title: str
    cover_url: str | None = None
    home_url: str | None = None
    rss_url: str | None = None
    weekday: str | None = None
    update_text: str | None = None
    episode: int | None = None


@dataclass(frozen=True)
class BangumiProviderEntry:
    id: str
    name: str
    rss_url: str
    home_url: str | None = None
    release_count: int | None = None


def build_source_preview(
    base_url: str,
    *,
    bangumi_id: str | None = None,
    provider_id: str | None = None,
) -> SourcePreview:
    normalized_base = base_url.rstrip("/")
    bangumi_rss_url = None
    provider_rss_url = None
    bangumi_home_url = None
    if bangumi_id:
        bangumi_rss_url = _absolute(
            normalized_base, "/RSS/Bangumi", {"bangumiId": bangumi_id}
        )
        bangumi_home_url = _absolute(normalized_base, f"/Home/Bangumi/{bangumi_id}")
        if provider_id:
            provider_rss_url = _absolute(
                normalized_base,
                "/RSS/Bangumi",
                {"bangumiId": bangumi_id, "subgroupid": provider_id},
            )
    return SourcePreview(
        classic_rss_url=_absolute(normalized_base, "/RSS/Classic"),
        classic_home_url=_absolute(normalized_base, "/Home/Classic"),
        bangumi_rss_url=bangumi_rss_url,
        provider_rss_url=provider_rss_url,
        bangumi_home_url=bangumi_home_url,
    )


def parse_mikan_home_catalog(html: str, base_url: str) -> list[BangumiCatalogEntry]:
    parser = _MikanHomeCatalogParser(base_url.rstrip("/"))
    parser.feed(html)
    parser.close()
    return parser.entries


def parse_mikan_search_results(html: str, base_url: str) -> list[BangumiCatalogEntry]:
    parser = _MikanSearchCatalogParser(base_url.rstrip("/"))
    parser.feed(html)
    parser.close()
    return parser.entries


def parse_mikan_bangumi_providers(
    html: str, base_url: str, bangumi_id: str
) -> list[BangumiProviderEntry]:
    parser = _MikanBangumiProviderParser(base_url.rstrip("/"), bangumi_id)
    parser.feed(html)
    parser.close()
    return parser.entries


class MikanSourceAdapter:
    def __init__(
        self,
        base_url: str,
        client: httpx.AsyncClient | None = None,
        timeout: float = 15.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            base_url=self.base_url, timeout=timeout
        )

    async def __aenter__(self) -> "MikanSourceAdapter":
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    def preview(
        self, bangumi_id: str | None = None, provider_id: str | None = None
    ) -> SourcePreview:
        return build_source_preview(
            self.base_url, bangumi_id=bangumi_id, provider_id=provider_id
        )

    async def fetch_latest_releases(self, *, limit: int = 50) -> list[RssRelease]:
        response = await self._client.get("/RSS/Classic")
        response.raise_for_status()
        return parse_rss_feed(response.text)[:limit]

    async def fetch_catalog(self, *, limit: int = 300) -> list[BangumiCatalogEntry]:
        response = await self._client.get("/")
        response.raise_for_status()
        return parse_mikan_home_catalog(response.text, self.base_url)[:limit]

    async def search_catalog(
        self, keyword: str, *, limit: int = 100
    ) -> list[BangumiCatalogEntry]:
        response = await self._client.get("/Home/Search", params={"searchstr": keyword})
        response.raise_for_status()
        return parse_mikan_search_results(response.text, self.base_url)[:limit]

    async def fetch_bangumi_providers(
        self, bangumi_id: str, *, limit: int = 100
    ) -> list[BangumiProviderEntry]:
        response = await self._client.get(f"/Home/Bangumi/{bangumi_id}")
        response.raise_for_status()
        return parse_mikan_bangumi_providers(response.text, self.base_url, bangumi_id)[
            :limit
        ]

    async def fetch_bangumi_releases(
        self,
        bangumi_id: str,
        *,
        provider_id: str | None = None,
        limit: int = 50,
    ) -> list[RssRelease]:
        params = {"bangumiId": bangumi_id}
        if provider_id:
            params["subgroupid"] = provider_id
        response = await self._client.get("/RSS/Bangumi", params=params)
        response.raise_for_status()
        return parse_rss_feed(response.text)[:limit]

    async def fetch_rss_url(self, rss_url: str, *, limit: int = 50) -> list[RssRelease]:
        response = await self._client.get(rss_url)
        response.raise_for_status()
        return parse_rss_feed(response.text)[:limit]

    def _absolute(self, path: str, params: dict[str, str] | None = None) -> str:
        return _absolute(self.base_url, path, params)


def _absolute(base_url: str, path: str, params: dict[str, str] | None = None) -> str:
    query = f"?{urlencode(params)}" if params else ""
    return f"{base_url}{path}{query}"


def _has_class(attrs: dict[str, str], class_name: str) -> bool:
    return class_name in attrs.get("class", "").split()


def _bangumi_id_from_href(href: str | None) -> str | None:
    if not href:
        return None
    match = re.search(r"/Home/Bangumi/([^/?#]+)", href)
    return match.group(1) if match else None


def _provider_id_from_attrs(attrs: dict[str, str]) -> str | None:
    anchor = attrs.get("data-anchor", "").strip()
    if anchor.startswith("#") and anchor[1:].strip():
        return anchor[1:].strip()

    match = re.search(r"(?:^|\s)subgroup-(\d+)(?:\s|$)", attrs.get("class", ""))
    return match.group(1) if match else None


class _MikanHomeCatalogParser(HTMLParser):
    def __init__(self, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.entries: list[BangumiCatalogEntry] = []
        self._seen_ids: set[str] = set()
        self._weekday: str | None = None
        self._current: dict[str, object] | None = None
        self._capture: tuple[str, str] | None = None
        self._text_parts: list[str] = []

    def handle_starttag(
        self, tag: str, attrs_list: list[tuple[str, str | None]]
    ) -> None:
        attrs = {key: value or "" for key, value in attrs_list}

        if tag == "span" and _has_class(attrs, "js-expand_bangumi"):
            bangumi_id = attrs.get("data-bangumiid", "").strip()
            if not bangumi_id:
                return
            self._current = {
                "id": bangumi_id,
                "cover_url": urljoin(f"{self.base_url}/", attrs.get("data-src", ""))
                if attrs.get("data-src")
                else None,
                "weekday": self._weekday,
            }
            return

        if tag == "div" and attrs.get("id", "").startswith("data-row-"):
            self._start_capture("weekday", tag)
            return

        if self._current is None:
            return

        if tag == "div" and _has_class(attrs, "date-text"):
            self._start_capture("update", tag)
            return

        if tag == "div" and _has_class(attrs, "num-node"):
            self._start_capture("episode", tag)
            return

        if tag == "a" and _has_class(attrs, "an-text"):
            href = attrs.get("href")
            bangumi_id = _bangumi_id_from_href(href)
            if bangumi_id:
                self._current["id"] = bangumi_id
            if href:
                self._current["home_url"] = urljoin(f"{self.base_url}/", href)
            title = unescape(attrs.get("title", "")).strip()
            if title:
                self._current["title"] = title
                self._finish_current()
            else:
                self._start_capture("title", tag)

    def handle_data(self, data: str) -> None:
        if self._capture:
            self._text_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if not self._capture or self._capture[1] != tag:
            return

        kind = self._capture[0]
        text = unescape("".join(self._text_parts)).strip()
        self._capture = None
        self._text_parts = []

        if kind == "weekday":
            self._weekday = text or self._weekday
            if self._current is not None:
                self._current["weekday"] = self._weekday
            return

        if self._current is None:
            return

        if kind == "update":
            self._current["update_text"] = text or None
            return

        if kind == "episode":
            match = re.search(r"\d+", text)
            self._current["episode"] = int(match.group(0)) if match else None
            return

        if kind == "title":
            self._current["title"] = text
            self._finish_current()

    def _start_capture(self, kind: str, tag: str) -> None:
        self._capture = (kind, tag)
        self._text_parts = []

    def _finish_current(self) -> None:
        if self._current is None:
            return

        bangumi_id = str(self._current.get("id") or "").strip()
        title = str(self._current.get("title") or "").strip()
        if not bangumi_id or not title or bangumi_id in self._seen_ids:
            self._current = None
            return

        episode = self._current.get("episode")
        self.entries.append(
            BangumiCatalogEntry(
                id=bangumi_id,
                title=title,
                cover_url=_optional_str(self._current.get("cover_url")),
                home_url=_optional_str(self._current.get("home_url"))
                or _absolute(self.base_url, f"/Home/Bangumi/{bangumi_id}"),
                rss_url=_absolute(
                    self.base_url, "/RSS/Bangumi", {"bangumiId": bangumi_id}
                ),
                weekday=_optional_str(self._current.get("weekday")),
                update_text=_optional_str(self._current.get("update_text")),
                episode=episode if isinstance(episode, int) else None,
            )
        )
        self._seen_ids.add(bangumi_id)
        self._current = None


class _MikanSearchCatalogParser(HTMLParser):
    """Parse the matching-bangumi list on Mikan's /Home/Search results page.

    Search markup differs from the homepage: each match is an
    ``<a href="/Home/Bangumi/ID">`` wrapping a ``<span data-src class="b-lazy">``
    cover and a ``<div class="an-text" title="...">`` title. There is no
    ``js-expand_bangumi`` span nor anchor-based ``an-text``, and no weekday.
    """

    def __init__(self, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.entries: list[BangumiCatalogEntry] = []
        self._seen_ids: set[str] = set()
        self._current: dict[str, object] | None = None
        self._capture_title = False
        self._text_parts: list[str] = []

    def handle_starttag(
        self, tag: str, attrs_list: list[tuple[str, str | None]]
    ) -> None:
        attrs = {key: value or "" for key, value in attrs_list}

        if tag == "a":
            bangumi_id = _bangumi_id_from_href(attrs.get("href"))
            if bangumi_id:
                self._current = {
                    "id": bangumi_id,
                    "home_url": urljoin(f"{self.base_url}/", attrs.get("href", "")),
                }
            return

        if self._current is None:
            return

        if tag == "span" and attrs.get("data-src"):
            self._current["cover_url"] = urljoin(f"{self.base_url}/", attrs["data-src"])
            return

        if tag == "div" and _has_class(attrs, "an-text"):
            title = unescape(attrs.get("title", "")).strip()
            if title:
                self._current["title"] = title
            self._capture_title = True
            self._text_parts = []

    def handle_data(self, data: str) -> None:
        if self._capture_title:
            self._text_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "div" and self._capture_title:
            text = unescape("".join(self._text_parts)).strip()
            self._capture_title = False
            self._text_parts = []
            if self._current is not None and not self._current.get("title") and text:
                self._current["title"] = text
            return

        if tag == "a" and self._current is not None:
            self._finish_current()

    def _finish_current(self) -> None:
        if self._current is None:
            return

        bangumi_id = str(self._current.get("id") or "").strip()
        title = str(self._current.get("title") or "").strip()
        if not bangumi_id or not title or bangumi_id in self._seen_ids:
            self._current = None
            return

        self.entries.append(
            BangumiCatalogEntry(
                id=bangumi_id,
                title=title,
                cover_url=_optional_str(self._current.get("cover_url")),
                home_url=_optional_str(self._current.get("home_url"))
                or _absolute(self.base_url, f"/Home/Bangumi/{bangumi_id}"),
                rss_url=_absolute(
                    self.base_url, "/RSS/Bangumi", {"bangumiId": bangumi_id}
                ),
                weekday=None,
                update_text=None,
                episode=None,
            )
        )
        self._seen_ids.add(bangumi_id)
        self._current = None


class _MikanBangumiProviderParser(HTMLParser):
    def __init__(self, base_url: str, bangumi_id: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.bangumi_id = bangumi_id
        self._providers: dict[str, dict[str, object]] = {}
        self._order: list[str] = []
        self._active_provider_id: str | None = None
        self._header_provider_id: str | None = None
        self._header_depth = 0
        self._capture: tuple[str, str, str] | None = None
        self._text_parts: list[str] = []

    @property
    def entries(self) -> list[BangumiProviderEntry]:
        entries: list[BangumiProviderEntry] = []
        for provider_id in self._order:
            provider = self._providers.get(provider_id, {})
            name = _optional_str(provider.get("name")) or f"字幕组 {provider_id}"
            rss_url = _optional_str(provider.get("rss_url")) or _absolute(
                self.base_url,
                "/RSS/Bangumi",
                {"bangumiId": self.bangumi_id, "subgroupid": provider_id},
            )
            release_count = provider.get("release_count")
            entries.append(
                BangumiProviderEntry(
                    id=provider_id,
                    name=name,
                    rss_url=rss_url,
                    home_url=_optional_str(provider.get("home_url")),
                    release_count=release_count
                    if isinstance(release_count, int) and release_count > 0
                    else None,
                )
            )
        return entries

    def handle_starttag(
        self, tag: str, attrs_list: list[tuple[str, str | None]]
    ) -> None:
        attrs = {key: value or "" for key, value in attrs_list}

        if tag == "div" and _has_class(attrs, "subgroup-text"):
            provider_id = attrs.get("id", "").strip()
            if provider_id:
                self._active_provider_id = provider_id
                self._header_provider_id = provider_id
                self._header_depth = 1
                self._ensure_provider(provider_id)
            return

        if self._header_provider_id is not None:
            self._header_depth += 1

        if tag != "a":
            return

        if _has_class(attrs, "subgroup-name"):
            provider_id = _provider_id_from_attrs(attrs)
            if provider_id:
                self._ensure_provider(provider_id)
                self._start_capture("name", provider_id, tag)
            return

        if self._active_provider_id is None:
            return

        href = attrs.get("href", "")
        if _has_class(attrs, "mikan-rss") and "/RSS/Bangumi" in href:
            self._providers[self._active_provider_id]["rss_url"] = urljoin(
                f"{self.base_url}/", href
            )
            return

        if _has_class(attrs, "magnet-link-wrap"):
            self._providers[self._active_provider_id]["release_count"] = (
                int(self._providers[self._active_provider_id].get("release_count", 0))
                + 1
            )
            return

        if self._header_provider_id and "/Home/PublishGroup/" in href:
            self._providers[self._header_provider_id]["home_url"] = urljoin(
                f"{self.base_url}/", href
            )
            self._start_capture("section_name", self._header_provider_id, tag)

    def handle_data(self, data: str) -> None:
        if self._capture:
            self._text_parts.append(data)
            return

        if self._header_provider_id is None:
            return

        text = unescape(data).strip()
        if text:
            self._set_name(self._header_provider_id, text)

    def handle_endtag(self, tag: str) -> None:
        if self._capture and self._capture[2] == tag:
            kind, provider_id, _ = self._capture
            text = unescape("".join(self._text_parts)).strip()
            self._capture = None
            self._text_parts = []
            if text:
                self._set_name(provider_id, text, prefer=kind == "section_name")

        if self._header_provider_id is not None:
            self._header_depth -= 1
            if self._header_depth <= 0:
                self._header_provider_id = None
                self._header_depth = 0

    def _start_capture(self, kind: str, provider_id: str, tag: str) -> None:
        self._capture = (kind, provider_id, tag)
        self._text_parts = []

    def _ensure_provider(self, provider_id: str) -> None:
        if provider_id not in self._providers:
            self._providers[provider_id] = {"release_count": 0}
        if provider_id not in self._order:
            self._order.append(provider_id)

    def _set_name(self, provider_id: str, text: str, *, prefer: bool = False) -> None:
        self._ensure_provider(provider_id)
        if prefer or not _optional_str(self._providers[provider_id].get("name")):
            self._providers[provider_id]["name"] = text


def _optional_str(value: object) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None
