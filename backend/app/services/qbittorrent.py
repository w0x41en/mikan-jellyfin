from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import httpx


@dataclass(frozen=True)
class QBittorrentResult:
    success: bool
    message: str
    status_code: int | None = None
    data: dict[str, Any] = field(default_factory=dict)


class QBittorrentClient:
    def __init__(
        self,
        *,
        base_url: str,
        username: str,
        password: str,
        client: httpx.AsyncClient | None = None,
        timeout: float = 10.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.username = username
        self.password = password
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            base_url=self.base_url, timeout=timeout
        )
        self._logged_in = False

    async def __aenter__(self) -> "QBittorrentClient":
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def validate(self) -> QBittorrentResult:
        login = await self._login()
        if not login.success:
            return login
        try:
            response = await self._client.get("/api/v2/app/version")
        except httpx.HTTPError as exc:
            return QBittorrentResult(False, f"版本请求失败：{exc}")
        if response.status_code >= 400:
            return QBittorrentResult(False, "版本请求被拒绝", response.status_code)
        return QBittorrentResult(
            True,
            "qBittorrent 连接有效",
            response.status_code,
            {"version": response.text},
        )

    async def submit_url(
        self,
        torrent_url: str,
        *,
        save_path: str | None = None,
        category: str | None = None,
        tags: str | None = None,
        paused: bool = False,
    ) -> QBittorrentResult:
        login = await self._login()
        if not login.success:
            return login

        data = {"urls": torrent_url, "paused": "true" if paused else "false"}
        if save_path:
            data["savepath"] = save_path
        if category:
            data["category"] = category
        if tags:
            data["tags"] = tags

        try:
            response = await self._client.post("/api/v2/torrents/add", data=data)
        except httpx.HTTPError as exc:
            return QBittorrentResult(
                False, f"提交请求失败：{exc}", data={"request": data}
            )
        if response.status_code >= 400:
            return QBittorrentResult(
                False, "种子提交被拒绝", response.status_code, {"request": data}
            )
        return QBittorrentResult(
            True, "种子已提交", response.status_code, {"request": data}
        )

    async def list_torrents(
        self,
        *,
        category: str | None = None,
        tag: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return torrent info dicts, optionally filtered by category/tag."""
        login = await self._login()
        if not login.success:
            return []
        params: dict[str, str] = {}
        if category:
            params["category"] = category
        if tag:
            params["tag"] = tag
        try:
            response = await self._client.get("/api/v2/torrents/info", params=params)
            response.raise_for_status()
        except httpx.HTTPError:
            return []
        payload = response.json()
        return payload if isinstance(payload, list) else []

    async def torrent_files(self, torrent_hash: str) -> list[dict[str, Any]]:
        """Return the file list for a torrent."""
        login = await self._login()
        if not login.success:
            return []
        try:
            response = await self._client.get(
                "/api/v2/torrents/files", params={"hash": torrent_hash}
            )
            response.raise_for_status()
        except httpx.HTTPError:
            return []
        payload = response.json()
        return payload if isinstance(payload, list) else []

    async def delete_torrent(
        self, torrent_hash: str, *, delete_files: bool = False
    ) -> QBittorrentResult:
        """Remove a torrent. delete_files also removes the data on disk."""
        login = await self._login()
        if not login.success:
            return login
        data = {
            "hashes": torrent_hash,
            "deleteFiles": "true" if delete_files else "false",
        }
        try:
            response = await self._client.post("/api/v2/torrents/delete", data=data)
        except httpx.HTTPError as exc:
            return QBittorrentResult(
                False, f"删除请求失败：{exc}", data={"request": data}
            )
        if response.status_code >= 400:
            return QBittorrentResult(
                False, "种子删除被拒绝", response.status_code, {"request": data}
            )
        return QBittorrentResult(
            True, "种子已删除", response.status_code, {"request": data}
        )

    async def disable_seeding(self) -> QBittorrentResult:
        """Set global preferences so torrents stop the moment they finish (no seeding)."""
        login = await self._login()
        if not login.success:
            return login
        prefs = {
            "max_ratio_enabled": True,
            "max_ratio": 0,
            "max_ratio_act": 0,  # 0 = pause torrent when ratio/seed-time limit reached
            "max_seeding_time_enabled": True,
            "max_seeding_time": 0,
        }
        import json as _json

        try:
            response = await self._client.post(
                "/api/v2/app/setPreferences", data={"json": _json.dumps(prefs)}
            )
        except httpx.HTTPError as exc:
            return QBittorrentResult(False, f"偏好设置失败：{exc}")
        if response.status_code >= 400:
            return QBittorrentResult(False, "偏好设置被拒绝", response.status_code)
        return QBittorrentResult(True, "已关闭做种", response.status_code)

    async def _login(self) -> QBittorrentResult:
        if self._logged_in:
            return QBittorrentResult(True, "已登录")
        try:
            response = await self._client.post(
                "/api/v2/auth/login",
                data={"username": self.username, "password": self.password},
            )
        except httpx.HTTPError as exc:
            return QBittorrentResult(False, f"登录请求失败：{exc}")

        # Success varies by build: classic qB returns 200 "Ok."; some builds
        # (e.g. qBittorrent Enhanced Edition) return 204 with an empty body.
        # Treat any non-error status that isn't an explicit "Fails." as success.
        body = response.text.strip().lower()
        if response.status_code >= 400 or body in {"fails.", "fails"}:
            return QBittorrentResult(
                False, "qBittorrent 登录失败", response.status_code
            )
        self._logged_in = True
        return QBittorrentResult(True, "已登录", response.status_code)
