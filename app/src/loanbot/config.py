"""Application configuration.

All runtime config comes from environment variables (or a local ``.env`` during
development). Nothing is hardcoded so the same image runs in tests, locally, and on the
VPS — only the environment changes.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Database ---
    # Default is a local SQLite file so the app runs with zero infra during early
    # development; on the VPS this is overridden with the Postgres URL.
    database_url: str = "sqlite:///./loanbot.db"

    # --- Evolution API (WhatsApp engine) ---
    evolution_base_url: str = "http://localhost:8080"
    evolution_api_key: str = ""
    evolution_instance: str = "loanbot"

    # --- Authorization ---
    # Phone numbers (E.164, e.g. +525512345678) allowed to operate the bot.
    # NoDecode disables pydantic-settings' default JSON parsing of this list so our
    # comma-separated-string validator below can run instead.
    admin_phones: Annotated[list[str], NoDecode] = Field(default_factory=list)
    # Shared secret guarding internal/debug endpoints like /admin/run-reminders.
    admin_token: str = "change-me"

    # --- Localization / reminders ---
    timezone: str = "America/Mexico_City"
    default_country: str = "MX"  # used to parse local numbers like "55 1234 5678"
    pre_due_days: int = 3        # remind this many days before due date
    overdue_every_days: int = 2  # re-remind overdue loans every N days
    send_hour: int = 9           # local hour for the daily reminder scan

    @field_validator("admin_phones", mode="before")
    @classmethod
    def _split_csv(cls, value: object) -> object:
        """Allow ADMIN_PHONES to be a comma-separated string in the environment."""
        if isinstance(value, str):
            return [p.strip() for p in value.split(",") if p.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton (FastAPI dependency-injectable, test-overridable)."""
    return Settings()
