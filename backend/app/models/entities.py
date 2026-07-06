from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Column, JSON
from sqlmodel import Field, SQLModel


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Subscription(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str
    bangumi_id: str | None = Field(default=None, index=True)
    provider_id: str | None = Field(default=None, index=True)
    rss_url: str | None = None
    enabled: bool = True
    auto_download: bool = False
    include_keywords: list[str] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False)
    )
    exclude_keywords: list[str] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False)
    )
    quality: str | None = None
    download_path: str | None = None
    jellyfin_series_name: str | None = None
    parser_profile_id: str = "builtin:mikan-basic"
    seen_keys: list[str] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False)
    )
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime = Field(default_factory=utc_now, nullable=False)


class EventLog(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    level: str = Field(index=True)
    event_type: str = Field(index=True)
    message: str
    data: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON, nullable=False)
    )
    created_at: datetime = Field(default_factory=utc_now, nullable=False, index=True)
