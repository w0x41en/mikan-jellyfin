import httpx
import pytest

from app.services.qbittorrent import QBittorrentClient


@pytest.mark.asyncio
async def test_qbittorrent_submit_logs_in_and_posts_torrent_add() -> None:
    requests: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/api/v2/auth/login":
            assert b"username=user" in request.content
            assert b"password=pass" in request.content
            return httpx.Response(200, text="Ok.")
        if request.url.path == "/api/v2/torrents/add":
            assert b"urls=magnet%3A%3Fxt%3Durn%3Abtih%3Aabc" in request.content
            assert b"savepath=%2Fdownloads" in request.content
            assert b"category=anime" in request.content
            return httpx.Response(200, text="Ok.")
        return httpx.Response(404)

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler), base_url="http://qb"
    ) as http_client:
        client = QBittorrentClient(
            base_url="http://qb",
            username="user",
            password="pass",
            client=http_client,
        )
        result = await client.submit_url(
            "magnet:?xt=urn:btih:abc",
            save_path="/downloads",
            category="anime",
        )

    assert result.success is True
    assert [request.url.path for request in requests] == [
        "/api/v2/auth/login",
        "/api/v2/torrents/add",
    ]


@pytest.mark.asyncio
async def test_qbittorrent_validate_requests_version_after_login() -> None:
    requests: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request.url.path)
        if request.url.path == "/api/v2/auth/login":
            return httpx.Response(200, text="Ok.")
        if request.url.path == "/api/v2/app/version":
            return httpx.Response(200, text="v5.0.0")
        return httpx.Response(404)

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler), base_url="http://qb"
    ) as http_client:
        client = QBittorrentClient(
            base_url="http://qb",
            username="user",
            password="pass",
            client=http_client,
        )
        result = await client.validate()

    assert result.success is True
    assert result.data["version"] == "v5.0.0"
    assert requests == ["/api/v2/auth/login", "/api/v2/app/version"]


@pytest.mark.asyncio
async def test_qbittorrent_login_failure_stops_submit() -> None:
    requests: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request.url.path)
        return httpx.Response(403, text="Fails.")

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler), base_url="http://qb"
    ) as http_client:
        client = QBittorrentClient(
            base_url="http://qb",
            username="user",
            password="bad",
            client=http_client,
        )
        result = await client.submit_url("magnet:?xt=urn:btih:abc")

    assert result.success is False
    assert result.message == "qBittorrent 登录失败"
    assert requests == ["/api/v2/auth/login"]


@pytest.mark.asyncio
async def test_qbittorrent_login_accepts_204_empty_body() -> None:
    """qBittorrent Enhanced Edition returns 204 with an empty body on success."""
    requests: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request.url.path)
        if request.url.path == "/api/v2/auth/login":
            return httpx.Response(204)
        if request.url.path == "/api/v2/app/version":
            return httpx.Response(200, text="v5.0.0")
        return httpx.Response(404)

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler), base_url="http://qb"
    ) as http_client:
        client = QBittorrentClient(
            base_url="http://qb",
            username="admin",
            password="adminadmin",
            client=http_client,
        )
        result = await client.validate()

    assert result.success is True
    assert requests == ["/api/v2/auth/login", "/api/v2/app/version"]


@pytest.mark.asyncio
async def test_qbittorrent_submit_includes_tags() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v2/auth/login":
            return httpx.Response(200, text="Ok.")
        if request.url.path == "/api/v2/torrents/add":
            assert b"tags=anime-rss-sub-7" in request.content
            return httpx.Response(200, text="Ok.")
        return httpx.Response(404)

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler), base_url="http://qb"
    ) as http_client:
        client = QBittorrentClient(
            base_url="http://qb", username="u", password="p", client=http_client
        )
        result = await client.submit_url(
            "magnet:?xt=urn:btih:abc", tags="anime-rss-sub-7"
        )

    assert result.success is True


@pytest.mark.asyncio
async def test_qbittorrent_list_torrents_filters_by_category() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v2/auth/login":
            return httpx.Response(200, text="Ok.")
        if request.url.path == "/api/v2/torrents/info":
            assert request.url.params.get("category") == "anime-rss"
            return httpx.Response(
                200, json=[{"hash": "abc", "state": "uploading", "progress": 1.0}]
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler), base_url="http://qb"
    ) as http_client:
        client = QBittorrentClient(
            base_url="http://qb", username="u", password="p", client=http_client
        )
        torrents = await client.list_torrents(category="anime-rss")

    assert torrents == [{"hash": "abc", "state": "uploading", "progress": 1.0}]


@pytest.mark.asyncio
async def test_qbittorrent_delete_torrent_posts_hash_and_flag() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v2/auth/login":
            return httpx.Response(200, text="Ok.")
        if request.url.path == "/api/v2/torrents/delete":
            assert b"hashes=abc" in request.content
            assert b"deleteFiles=true" in request.content
            return httpx.Response(200, text="")
        return httpx.Response(404)

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler), base_url="http://qb"
    ) as http_client:
        client = QBittorrentClient(
            base_url="http://qb", username="u", password="p", client=http_client
        )
        result = await client.delete_torrent("abc", delete_files=True)

    assert result.success is True
