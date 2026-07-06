from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Project root (…/anime), used to anchor data paths so they don't depend on the
# current working directory the process happens to be launched from.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_DATABASE_URL = f"sqlite:///{(DEFAULT_DATA_DIR / 'app.db').as_posix()}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        case_sensitive=False, env_file=".env", extra="ignore"
    )

    source_base_url: str = Field(
        default="https://mikanani.me",
        validation_alias=AliasChoices("SOURCE_BASE_URL", "ANIME_SOURCE_BASE_URL"),
    )
    database_url: str = Field(
        default=DEFAULT_DATABASE_URL,
        validation_alias=AliasChoices("DATABASE_URL", "ANIME_DATABASE_URL"),
    )

    admin_password: str = Field(
        default="admin",
        validation_alias=AliasChoices("ADMIN_PASSWORD", "ANIME_ADMIN_PASSWORD"),
    )
    admin_password_hash: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "ADMIN_PASSWORD_HASH", "ANIME_ADMIN_PASSWORD_HASH"
        ),
    )
    session_secret: str = Field(
        default="change-this-session-secret",
        validation_alias=AliasChoices(
            "SESSION_SECRET", "APP_SECRET_KEY", "ANIME_SESSION_SECRET"
        ),
    )
    session_cookie_name: str = Field(
        default="anime_admin_session",
        validation_alias=AliasChoices(
            "SESSION_COOKIE_NAME", "ANIME_SESSION_COOKIE_NAME"
        ),
    )
    session_max_age_seconds: int = Field(
        default=60 * 60 * 24 * 7,
        validation_alias=AliasChoices(
            "SESSION_MAX_AGE_SECONDS", "ANIME_SESSION_MAX_AGE_SECONDS"
        ),
    )
    session_cookie_secure: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "SESSION_COOKIE_SECURE", "ANIME_SESSION_COOKIE_SECURE"
        ),
    )

    qbittorrent_base_url: str = Field(
        default="http://localhost:8080",
        validation_alias=AliasChoices(
            "QB_BASE_URL", "QBITTORRENT_BASE_URL", "ANIME_QBITTORRENT_BASE_URL"
        ),
    )
    qbittorrent_username: str = Field(
        default="admin",
        validation_alias=AliasChoices(
            "QB_USERNAME", "QBITTORRENT_USERNAME", "ANIME_QBITTORRENT_USERNAME"
        ),
    )
    qbittorrent_password: str = Field(
        default="adminadmin",
        validation_alias=AliasChoices(
            "QB_PASSWORD", "QBITTORRENT_PASSWORD", "ANIME_QBITTORRENT_PASSWORD"
        ),
    )
    qbittorrent_category: str = Field(
        default="anime",
        validation_alias=AliasChoices(
            "QB_CATEGORY", "QBITTORRENT_CATEGORY", "ANIME_QBITTORRENT_CATEGORY"
        ),
    )

    downloads_path: Path = Field(
        default=Path("./downloads"),
        validation_alias=AliasChoices("DOWNLOADS_PATH", "ANIME_DOWNLOADS_PATH"),
    )
    staging_path: Path = Field(
        default=Path("./downloads/anime-rss"),
        validation_alias=AliasChoices("STAGING_PATH", "ANIME_STAGING_PATH"),
    )
    jellyfin_library_path: Path = Field(
        default=Path("./jellyfin-library"),
        validation_alias=AliasChoices(
            "JELLYFIN_LIBRARY_PATH", "ANIME_JELLYFIN_LIBRARY_PATH"
        ),
    )
    frontend_dist_path: Path = Field(
        default=Path("./static"),
        validation_alias=AliasChoices("FRONTEND_DIST_PATH", "ANIME_FRONTEND_DIST_PATH"),
    )
    polling_interval_seconds: int = Field(
        default=15 * 60,
        validation_alias=AliasChoices(
            "POLLING_INTERVAL_SECONDS", "ANIME_POLLING_INTERVAL_SECONDS"
        ),
    )
    auto_download_enabled: bool = Field(
        default=True,
        validation_alias=AliasChoices(
            "AUTO_DOWNLOAD_ENABLED", "ANIME_AUTO_DOWNLOAD_ENABLED"
        ),
    )
    qb_webhook_token: str = Field(
        default="change-this-webhook-token",
        validation_alias=AliasChoices("QB_WEBHOOK_TOKEN", "ANIME_QB_WEBHOOK_TOKEN"),
    )

    @field_validator("source_base_url", "qbittorrent_base_url")
    @classmethod
    def strip_trailing_slash(cls, value: str) -> str:
        return value.rstrip("/")

    @field_validator("polling_interval_seconds", "session_max_age_seconds")
    @classmethod
    def positive_seconds(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("must be positive")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
