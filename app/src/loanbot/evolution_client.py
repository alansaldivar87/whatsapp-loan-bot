"""Thin HTTP client for sending WhatsApp messages via Evolution API.

Anti-ban hygiene: callers that send to many recipients (the daily scheduler) should space
sends out with `throttle_delay_seconds`; single interactive replies don't need it.
"""

from __future__ import annotations

import asyncio
import logging
import random

import httpx

from loanbot.config import Settings

logger = logging.getLogger("loanbot.evolution")


class EvolutionClient:
    def __init__(self, settings: Settings) -> None:
        self._base = settings.evolution_base_url.rstrip("/")
        self._instance = settings.evolution_instance
        self._api_key = settings.evolution_api_key

    async def send_text(self, to_e164: str, text: str) -> bool:
        """Send a text message. Returns True on success, False on failure (logged)."""
        number = "".join(ch for ch in to_e164 if ch.isdigit())
        url = f"{self._base}/message/sendText/{self._instance}"
        payload = {"number": number, "text": text}
        headers = {"apikey": self._api_key}
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(url, json=payload, headers=headers)
                resp.raise_for_status()
            return True
        except Exception as exc:  # noqa: BLE001 - we never want a send to crash a flow
            logger.error("send_text to %s failed: %s", number, exc)
            return False

    @staticmethod
    async def throttle_delay() -> None:
        """Small randomized pause between bulk sends to look human / avoid bursts."""
        await asyncio.sleep(random.uniform(1.5, 4.0))
