"""Thin HTTP client for sending WhatsApp messages via Meta's official Cloud API.

Mirrors ``EvolutionClient``'s surface (async context manager, ``send_text``,
``is_connected``, ``throttle_delay``) so the webhook and the reminder engine can swap
providers through ``loanbot.wa.make_wa_client`` without touching business logic.

Free-form text (``send_text``) only delivers inside an open 24-hour customer-service
window — i.e. after the recipient has messaged the bot. Business-initiated messages
outside that window must use a pre-approved template (``send_template``).

Docs: https://developers.facebook.com/docs/whatsapp/cloud-api
"""

from __future__ import annotations

import asyncio
import logging
import random
from types import TracebackType

import httpx

from loanbot.config import Settings

logger = logging.getLogger("loanbot.meta")


class MetaClient:
    def __init__(self, settings: Settings, *, timeout: float = 20.0) -> None:
        self._base = f"https://graph.facebook.com/{settings.meta_api_version}"
        self._phone_id = settings.meta_phone_number_id
        self._token = settings.meta_access_token
        self._timeout = timeout
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> MetaClient:
        # One AsyncClient per MetaClient instance -> pooled connections + TLS reuse.
        self._client = httpx.AsyncClient(timeout=self._timeout)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    @property
    def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            raise RuntimeError(
                "MetaClient used outside of `async with`. "
                "Use `async with MetaClient(settings) as client: ...`"
            )
        return self._client

    @property
    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._token}"}

    async def _post_message(self, payload: dict[str, object]) -> bool:
        url = f"{self._base}/{self._phone_id}/messages"
        try:
            resp = await self._http.post(url, json=payload, headers=self._headers)
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            # %r, not %s: several httpx errors stringify to "" making the log useless.
            # On a 4xx/5xx include the response body — Graph explains itself there
            # (e.g. 131047 = re-engagement required -> a template is needed).
            body = exc.response.text[:300] if isinstance(exc, httpx.HTTPStatusError) else ""
            logger.error("meta send to %s failed: %r %s", payload.get("to"), exc, body)
            return False
        return True

    async def send_text(self, to_e164: str, text: str) -> bool:
        """Send a free-form text (24h-window only). True on success, False on failure."""
        number = "".join(ch for ch in to_e164 if ch.isdigit())
        return await self._post_message(
            {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": number,
                "type": "text",
                "text": {"preview_url": False, "body": text},
            }
        )

    async def send_template(
        self,
        to_e164: str,
        template: str,
        body_params: list[str],
        *,
        language: str = "es_MX",
    ) -> bool:
        """Send a pre-approved template (works outside the 24h window)."""
        number = "".join(ch for ch in to_e164 if ch.isdigit())
        components: list[dict[str, object]] = []
        if body_params:
            components.append(
                {
                    "type": "body",
                    "parameters": [{"type": "text", "text": p} for p in body_params],
                }
            )
        return await self._post_message(
            {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": number,
                "type": "template",
                "template": {
                    "name": template,
                    "language": {"code": language},
                    "components": components,
                },
            }
        )

    async def is_connected(self) -> bool:
        """True when the access token is valid for the configured phone number.

        The Cloud API has no Baileys-style session that can drop; the meaningful
        health probe is "can we still authenticate against our number"."""
        url = f"{self._base}/{self._phone_id}"
        try:
            resp = await self._http.get(
                url, params={"fields": "id"}, headers=self._headers
            )
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            logger.warning("meta token/number probe failed: %r", exc)
            return False
        return True

    @staticmethod
    async def throttle_delay() -> None:
        """Small pause between bulk sends. The official API needs no anti-ban
        spacing — this only smooths bursts under Graph rate limits."""
        await asyncio.sleep(random.uniform(0.2, 0.6))
