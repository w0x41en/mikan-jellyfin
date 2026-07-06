from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class AuthLoginRequest(BaseModel):
    password: str = Field(min_length=1)


class AuthStatusResponse(BaseModel):
    authenticated: bool


class HealthResponse(BaseModel):
    status: str


class ConfigValidationResponse(BaseModel):
    valid: bool
    issues: list[str]
    settings: dict[str, Any]


class ReleaseItem(BaseModel):
    title: str
    torrent_url: str | None = None
    guid: str | None = None
    published_at: datetime | None = None
    bangumi_id: str | None = None
    provider_id: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)


class BangumiCatalogItem(BaseModel):
    id: str
    title: str
    cover_url: str | None = None
    home_url: str | None = None
    rss_url: str | None = None
    weekday: str | None = None
    update_text: str | None = None
    episode: int | None = None


class BangumiProviderItem(BaseModel):
    id: str
    name: str
    rss_url: str
    home_url: str | None = None
    release_count: int | None = None


class ParsedTitleResponse(BaseModel):
    title: str
    episode: int | None = None
    season: int | None = 1
    subgroup: str | None = None
    quality: str | None = None
    source_title: str | None = None


class ParserProfileSummary(BaseModel):
    id: str
    name: str
    type: str
    description: str


class ParserTestRequest(BaseModel):
    profile_id: str = "builtin:mikan-basic"
    title: str


class PythonParserTestRequest(BaseModel):
    script_path: Path
    title: str
    timeout_seconds: float = Field(default=3.0, gt=0, le=30)


class ParserTestResponse(BaseModel):
    success: bool
    parsed: ParsedTitleResponse | None = None
    error: str | None = None


class SubscriptionBase(BaseModel):
    name: str
    bangumi_id: str | None = None
    provider_id: str | None = None
    rss_url: str | None = None
    enabled: bool = True
    auto_download: bool = False
    include_keywords: list[str] = Field(default_factory=list)
    exclude_keywords: list[str] = Field(default_factory=list)
    quality: str | None = None
    download_path: str | None = None
    jellyfin_series_name: str | None = None
    parser_profile_id: str = "builtin:mikan-basic"


class SubscriptionCreate(SubscriptionBase):
    pass


class SubscriptionUpdate(BaseModel):
    name: str | None = None
    bangumi_id: str | None = None
    provider_id: str | None = None
    rss_url: str | None = None
    enabled: bool | None = None
    auto_download: bool | None = None
    include_keywords: list[str] | None = None
    exclude_keywords: list[str] | None = None
    quality: str | None = None
    download_path: str | None = None
    jellyfin_series_name: str | None = None
    parser_profile_id: str | None = None


class SubscriptionRead(SubscriptionBase):
    id: int
    seen_keys: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ScanDecisionResponse(BaseModel):
    matched: bool
    reason: str
    dedupe_key: str | None = None
    title: str
    torrent_url: str | None = None
    parsed: ParsedTitleResponse | None = None


class ScanNowResponse(BaseModel):
    dry_run: bool
    subscription_id: int
    decisions: list[ScanDecisionResponse]


class QBittorrentSubmitRequest(BaseModel):
    torrent_url: str
    save_path: str | None = None
    category: str | None = None
    paused: bool = False
    dry_run: bool = True


class AdapterResultResponse(BaseModel):
    success: bool
    message: str
    status_code: int | None = None
    data: dict[str, Any] = Field(default_factory=dict)


class ImportRequest(BaseModel):
    source_path: Path
    title: str
    episode: int
    season: int = 1
    subgroup: str | None = None
    quality: str | None = None
    series_name: str | None = None


class ImportPlanResponse(BaseModel):
    source_path: str
    destination_path: str
    can_import: bool
    performed: bool
    reason: str


class EventLogRead(BaseModel):
    id: int
    level: str
    event_type: str
    message: str
    data: dict[str, Any]
    created_at: datetime


class EpisodeRowResponse(BaseModel):
    season: int
    episode: int
    status: (
        str  # "imported" | "downloaded_not_imported" | "downloading" | "not_downloaded"
    )
    torrent_hash: str | None = None
    progress: int | None = None  # 0-100 percentage
    title: str | None = None


class EpisodePushResponse(BaseModel):
    result: str  # "imported" | "submitted" | "noop" | "failed"
    destination: str | None = None
    title: str | None = None
