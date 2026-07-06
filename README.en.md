# Anime RSS Downloader for Jellyfin

English | [简体中文](./README.md)

Self-hosted B/S application for discovering anime releases from a Mikan-compatible source, previewing provider/parser decisions, sending selected torrents to a qBittorrent-compatible client, and importing completed media into a Jellyfin-friendly library layout.

## Stack

- Backend: FastAPI, SQLite, qBittorrent-compatible Web API integration.
- Frontend: React SPA.
- Deployment: Docker Compose for Linux/NAS with a single FastAPI runtime
  container serving both API routes and compiled frontend assets.

## Local Development

Copy the example environment and edit paths/secrets:

```bash
cp .env.example .env
```

Backend and frontend can be run independently during development. Docker Compose is intended for smoke testing once both slices build:

```bash
docker compose up --build
```

Docker Compose publishes three services by default:

- UI and API entrypoint: `http://localhost:8810` (FastAPI serves `/api/*` and the compiled React SPA).
- qBittorrent WebUI: `http://localhost:8811` (qBittorrent Enhanced Edition, `ddsderek/qbittorrentee`).
- Jellyfin: `http://localhost:8812`.
- Change host ports with `APP_PORT`, `QB_PORT`, `JELLYFIN_PORT` (BitTorrent listen port: `BT_PORT`).
- The production Docker runtime does not include Nginx.

> **First qBittorrent login.** Recent qBittorrent builds generate a random temporary WebUI
> password on first start instead of `admin`/`adminadmin`. Read it from the container log
> (`docker compose logs qbittorrent | grep -i password`), log in, then set the WebUI password to
> match `QB_PASSWORD` in your `.env` (default `adminadmin`) so the backend's auto-download can
> authenticate.

### Storage & auto-download (no seeding)

All three containers mount the same host folder (`MEDIA_ROOT`, default `/media` — change it to your own media directory) at `/media`, so paths line up:

- qBittorrent downloads into a staging dir (`STAGING_PATH`, default `/media/Temp/anime-rss`).
- When a torrent finishes, the backend **moves + renames** the episode into the Jellyfin
  library (`JELLYFIN_LIBRARY_PATH`, default `/media/Anime`) and then deletes the torrent, so
  nothing is left to seed. A move (rather than hardlink) is used because VMware shared folders
  cannot hardlink.
- Auto-download is per subscription: enable a subscription **and** turn on its "自动下载" toggle.
  Creating or enabling a subscription kicks an immediate scan; the background scheduler also runs
  every `POLLING_INTERVAL_SECONDS` (default 900s) as a fallback. Set `AUTO_DOWNLOAD_ENABLED=false`
  to disable it globally. `POST /api/auto-download/run` triggers a cycle on demand.

### Event-driven completion (qBittorrent → backend webhook)

So a finished torrent is imported immediately (no polling lag, minimal seed window), qBittorrent
calls the backend the moment a download completes:

1. The hook script lives at `scripts/qb-on-complete.sh`; copy it into the qB config volume as
   `/data/on-complete.sh` and `chmod +x` it.
2. In qBittorrent (WebUI Options → Downloads, or the API), set "Run external program on torrent
   completion" to: `/bin/sh /data/on-complete.sh "%I"` (`%I` = infohash).
3. The script POSTs to `/api/auto-download/complete?hash=<infohash>&token=<QB_WEBHOOK_TOKEN>`.
   `QB_WEBHOOK_TOKEN` (in `.env`) must match on both the backend and qBittorrent containers — the
   script reads it from the environment. The backend only imports torrents tagged for one of its
   subscriptions and ignores everything else, so manual downloads are left alone.

## Filesystem Safety

The default flow moves finished files into the library on the same mount, so seeding is disabled
and no hardlink is required. If you instead point the library at a different filesystem, a move
becomes a cross-device copy — confirm paths and permissions before mounting unrelated host folders.
