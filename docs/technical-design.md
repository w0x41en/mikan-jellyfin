# Technical Design

## Architecture

The MVP is built as a FastAPI backend and a React SPA frontend. In Docker
production, the React SPA is compiled during image build and served by the
FastAPI runtime container.

```text
Mikan-compatible source
  -> source adapter
  -> RSS/parser/rule services
  -> SQLite state
  -> qBittorrent-compatible client
  -> completed download filesystem
  -> Jellyfin hardlink importer
  -> React operational UI served by FastAPI
```

The latest feed is discovery-only. Automatic download/import work is only created by enabled subscriptions or explicit one-off manual imports.

## Backend Boundaries

- API routes validate request/response DTOs and never expose secrets.
- Source adapters own HTTP fetching and HTML/RSS parsing.
- Parser services own built-in release title parsing and Python parser execution.
- Rule services own match/skip/replacement decisions.
- Download clients own qBittorrent-compatible Web API calls and are injectable for tests.
- Import services own path normalization, hardlink checks, and cleanup preconditions.
- Persistence stores subscriptions, releases, downloads, import jobs, parser profiles, and audit events.

## Frontend Boundaries

- The SPA treats backend DTOs as the source of truth.
- UI screens show mocked fallback data only when backend data is unavailable during early development.
- Preview screens are non-destructive: they can parse, match, and project paths, but cannot submit torrents or write media.
- Settings validation calls backend endpoints and should surface exact failure reasons.

## Safety Rules

- Never overwrite an existing Jellyfin target path automatically.
- Never remove a qBittorrent task or source download file until every intended hardlink exists and has been verified.
- Fail closed when a parser profile is ambiguous, invalid, times out, or produces invalid JSON.
- Do not auto-download from global latest discovery.
- Store secrets in environment variables or local config, not committed files.

## Test Strategy

- Backend unit tests cover RSS parsing, release title parsing, Python parser failures, rule decisions, qBittorrent adapter requests, and import path/hardlink safety.
- Frontend build/type checks verify the SPA compiles with the shared API DTO shape.
- Docker Compose smoke testing verifies service startup and mount wiring.
