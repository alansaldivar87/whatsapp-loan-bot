"""In-process WhatsApp stand-in for local demos and offline testing.

Selected with ``WHATSAPP_PROVIDER=console``. Instead of calling any WhatsApp API,
every send is logged (and, when ``CONSOLE_OUTBOX_PATH`` is set, appended to a
transcript file as one JSON object per line). This lets the whole bot — webhook
parsing, the guided-flow command engine, the reminder scheduler — run end to end
without a real WhatsApp connection, an access token, or even the internet.

It mirrors the surface of ``EvolutionClient`` / ``MetaClient`` (async context
manager, ``send_text``, ``send_template``, ``is_connected``, ``throttle_delay``)
so ``loanbot.wa.make_wa_client`` can hand it back with no change to business
logic. ``is_connected`` is always True, so ``/health`` reports ``ok``.
"""

from __future__ import annotations

import json
import logging
from types import TracebackType

from loanbot.config import Settings

logger = logging.getLogger("loanbot.console")


class ConsoleClient:
    def __init__(self, settings: Settings, *, timeout: float = 20.0) -> None:
        # timeout is accepted only for interface parity with the HTTP clients.
        self._outbox = settings.console_outbox_path.strip()

    async def __aenter__(self) -> ConsoleClient:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        return None

    def _record(self, to_e164: str, text: str, kind: str) -> None:
        # Flatten newlines for a one-line server log; keep the real text in the outbox.
        logger.info("[WA-SIM] -> %s | %s", to_e164, text.replace("\n", " / "))
        if not self._outbox:
            return
        line = json.dumps({"to": to_e164, "text": text, "kind": kind}, ensure_ascii=False)
        try:
            with open(self._outbox, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError as exc:  # a broken transcript file must never break a send
            logger.warning("no pude escribir el outbox %s: %s", self._outbox, exc)

    async def send_text(self, to_e164: str, text: str) -> bool:
        """Pretend to send a free-form text. Always 'succeeds'."""
        self._record(to_e164, text, "text")
        return True

    async def send_template(
        self,
        to_e164: str,
        template: str,
        body_params: list[str],
        *,
        language: str = "es_MX",
    ) -> bool:
        """Pretend to send a template; render it as text for the transcript."""
        rendered = f"[plantilla {template}] " + " · ".join(body_params)
        self._record(to_e164, rendered, "template")
        return True

    async def is_connected(self) -> bool:
        """Always connected — there is no session or token to validate."""
        return True

    @staticmethod
    async def throttle_delay() -> None:
        """No anti-ban spacing needed when nothing is actually sent."""
        return None
