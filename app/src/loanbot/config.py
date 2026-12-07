"""Application configuration.

All runtime config comes from environment variables (or a local ``.env`` during
development). Nothing is hardcoded so the same image runs in tests, locally, and on the
VPS — only the environment changes.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from loanbot.messages import Language, Messages, messages_for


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

    # --- WhatsApp provider selection ---
    # "meta"      -> official WhatsApp Cloud API (production path since 2026-07; the
    #                unofficial pairing broke globally in April 2026).
    # "evolution" -> legacy unofficial Evolution/Baileys stack (kept for local sims).
    # "console"   -> no network at all: sends are logged (and optionally written to
    #                CONSOLE_OUTBOX_PATH). Lets the whole bot run for a demo or test
    #                without a token, a chip, or the internet. See console_client.py.
    whatsapp_provider: str = "evolution"

    # When provider=console, append every simulated send to this file as JSON lines
    # (one object per message). Empty = log only. Used by scripts/demo_conversation.py
    # to print the reply transcript; harmless for the other providers.
    console_outbox_path: str = ""

    # --- Meta WhatsApp Cloud API (official) ---
    meta_api_version: str = "v25.0"
    meta_access_token: str = ""      # System User token (or temp token during setup)
    meta_phone_number_id: str = ""   # the bot line's Phone Number ID (not the number)
    meta_waba_id: str = ""           # WhatsApp Business Account ID (template mgmt)
    meta_verify_token: str = ""      # shared secret echoed in the webhook GET handshake
    meta_app_secret: str = ""        # validates X-Hub-Signature-256 on webhook POSTs
    # Pre-approved utility templates for business-initiated reminders. Outside the
    # 24h service window Meta only delivers templates (free-form fails with 131047),
    # so when the provider is "meta" every reminder goes out as one of these.
    # Names must match approved templates on the WABA (create them with
    # `python scripts/meta_templates.py create`). Language variants are selected by BOT_LANGUAGE.
    meta_template_pre_due: str = "recordatorio_previo"
    meta_template_due: str = "recordatorio_hoy"
    meta_template_overdue: str = "recordatorio_vencido"
    # Sent when a super admin decides a client request (payment / arrangement): the
    # client may well be outside their 24h window by the time the decision lands.
    meta_template_update: str = "actualizacion_cuenta"

    # --- Evolution API (legacy WhatsApp engine) ---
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
    # Phone numbers (E.164, e.g. +12025550100) allowed to operate the bot.
    # NoDecode disables pydantic-settings' default JSON parsing of this list so our
    # comma-separated-string validator below can run instead.
    admin_phones: Annotated[list[str], NoDecode] = Field(default_factory=list)
    # Numbers that APPROVE client requests (reported payments, arrangements) — the
    # business owner. Empty = the admin_phones approve. Super admins can also use
    # every regular admin command.
    super_admin_phones: Annotated[list[str], NoDecode] = Field(default_factory=list)
    # Shared secret guarding internal/debug endpoints like /admin/run-reminders.
    # Defaults to "" so the validator below can fail loudly at boot if the operator
    # forgot to set ADMIN_TOKEN (or left the placeholder from .env.example).
    admin_token: str = ""

    # --- Localization / reminders / lending defaults ---
    bot_language: Language = "en_US"

    @property
    def messages(self) -> Messages:
        return messages_for(self.bot_language)

    timezone: str = "America/Mexico_City"
    default_country: str = "MX"  # used to parse national-format numbers
    pre_due_days: int = 3        # remind this many days before due date
    overdue_every_days: int = 2  # re-remind overdue loans every N days
    send_hour: int = 9           # local hour for the daily reminder scan
    # Simple interest percentage offered when registering a loan.
    # Renegotiable per loan at capture time or later (admin command `interest`).
    default_interest_rate: float = 10.0

    @field_validator("admin_phones", "super_admin_phones", mode="before")
    @classmethod
    def _split_csv(cls, value: object) -> object:
        """Allow ADMIN_PHONES / SUPER_ADMIN_PHONES to be comma-separated strings."""
        if isinstance(value, str):
            return [p.strip() for p in value.split(",") if p.strip()]
        return value

    @field_validator("whatsapp_provider", mode="after")
    @classmethod
    def _known_provider(cls, value: str) -> str:
        provider = value.strip().lower()
        if provider not in {"evolution", "meta", "console"}:
            raise ValueError(
                f"WHATSAPP_PROVIDER must be 'meta', 'evolution' or 'console', got {value!r}"
            )
        return provider

    @model_validator(mode="after")
    def _require_meta_credentials(self) -> Settings:
        """Fail loudly at boot when provider=meta but its credentials are missing —
        otherwise every send would just 401 at runtime."""
        if self.whatsapp_provider == "meta":
            missing = [
                name
                for name, val in (
                    ("META_ACCESS_TOKEN", self.meta_access_token),
                    ("META_PHONE_NUMBER_ID", self.meta_phone_number_id),
                    ("META_VERIFY_TOKEN", self.meta_verify_token),
                    # Without it the webhook can't verify X-Hub-Signature-256 and
                    # anyone could forge admin commands — fail closed at boot.
                    ("META_APP_SECRET", self.meta_app_secret),
                )
                if not val
            ]
            if missing:
                raise ValueError(
                    "WHATSAPP_PROVIDER=meta requires " + ", ".join(missing)
                    + " (see .env.example, section 'Meta WhatsApp Cloud API')"
                )
        return self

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
