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

    # Optional shared secret for the inbound /webhook. When set, the webhook rejects any
    # request whose X-Webhook-Token header doesn't match (defense-in-depth on top of the
    # 127.0.0.1-only port binding). Empty (default) disables the check so local dev and
    # the standard deploy work unchanged; if you set it, the connect script forwards the
    # same value to Evolution's webhook headers so legitimate events still pass.
    webhook_token: str = ""

    # --- Authorization ---
    # Phone numbers (E.164, e.g. +525512345678) allowed to operate the bot.
    # NoDecode disables pydantic-settings' default JSON parsing of this list so our
    # comma-separated-string validator below can run instead.
    admin_phones: Annotated[list[str], NoDecode] = Field(default_factory=list)
    # Shared secret guarding internal/debug endpoints like /admin/run-reminders.
    # Defaults to "" so the validator below can fail loudly at boot if the operator
    # forgot to set ADMIN_TOKEN (or left the placeholder from .env.example).
    admin_token: str = ""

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

    @field_validator("admin_token", mode="after")
    @classmethod
    def _reject_placeholder_token(cls, value: str) -> str:
        """Refuse to boot with an empty or placeholder ADMIN_TOKEN. The /admin/* endpoints
        would otherwise accept the same placeholder literal as a valid credential."""
        if not value or value == "change-me":
            raise ValueError(
                "ADMIN_TOKEN must be set to a non-empty, non-placeholder value. "
                "Generate one with:  openssl rand -hex 24"
            )
        return value


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton (FastAPI dependency-injectable, test-overridable)."""
    return Settings()
