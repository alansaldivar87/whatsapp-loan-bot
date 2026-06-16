"""Thin HTTP client for sending WhatsApp messages via Evolution API.

Anti-ban hygiene: callers that send to many recipients (the daily scheduler) should space
sends out with `throttle_delay_seconds`; single interactive replies don't need it.

Connection hygiene: this client is an async context manager. Use `async with
EvolutionClient(settings) as client:` so a single `httpx.AsyncClient` (with pooled
connections, DNS cache, and TLS session reuse) is created once and shared across every
``send_text`` in that scope.
"""

from __future__ import annotations

import asyncio
import logging
import random
from types import TracebackType

import httpx

from loanbot.config import Settings

logger = logging.getLogger("loanbot.evolution")


class EvolutionClient:
    def __init__(self, settings: Settings, *, timeout: float = 20.0) -> None:
        self._base = settings.evolution_base_url.rstrip("/")
        self._instance = settings.evolution_instance
        self._api_key = settings.evolution_api_key
        self._timeout = timeout
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> EvolutionClient:
        # One AsyncClient per EvolutionClient instance -> pooled connections.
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
                "EvolutionClient used outside of `async with`. "
                "Use `async with EvolutionClient(settings) as client: ...`"
            )
        return self._client

    async def send_text(self, to_e164: str, text: str) -> bool:
        """Send a text message. Returns True on success, False on failure (logged)."""
        number = "".join(ch for ch in to_e164 if ch.isdigit())
        url = f"{self._base}/message/sendText/{self._instance}"
        payload = {"number": number, "text": text}
        headers = {"apikey": self._api_key}
        try:
            resp = await self._http.post(url, json=payload, headers=headers)
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            # %r, not %s: several httpx errors stringify to "" making the log useless.
            # On a 4xx/5xx, include the response body — Evolution explains itself there.
            body = exc.response.text[:300] if isinstance(exc, httpx.HTTPStatusError) else ""
            logger.error("send_text to %s failed: %r %s", number, exc, body)
            return False
        return True

    async def is_connected(self) -> bool:
        """Check Evolution instance connection state. Returns True if state == 'open'."""
        url = f"{self._base}/instance/connectionState/{self._instance}"
        headers = {"apikey": self._api_key}
        try:
            resp = await self._http.get(url, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("evolution state check failed: %s", exc)
            return False
        state = (data.get("instance") or {}).get("state")
        return state == "open"

    @staticmethod
    async def throttle_delay() -> None:
        """Small randomized pause between bulk sends to look human / avoid bursts."""
        await asyncio.sleep(random.uniform(1.5, 4.0))
