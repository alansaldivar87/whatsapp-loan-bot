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
import re
from types import TracebackType

from loanbot.config import Settings
from loanbot.messages import Language, messages_for

logger = logging.getLogger("loanbot.console")


class ConsoleClient:
    def __init__(self, settings: Settings, *, timeout: float = 20.0) -> None:
        # timeout is accepted only for interface parity with the HTTP clients.
        self._language = settings.bot_language
        self._template_keys = {
            settings.meta_template_pre_due: "template_pre_due",
            settings.meta_template_due: "template_due",
            settings.meta_template_overdue: "template_overdue",
            settings.meta_template_update: "template_update",
        }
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
        # Only the explicitly enabled private transcript holds message contents.
        logger.info("Simulated outbound %s", kind)
        if not self._outbox:
            return
        line = json.dumps({"to": to_e164, "text": text, "kind": kind}, ensure_ascii=False)
        try:
            with open(self._outbox, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError as exc:  # a broken transcript file must never break a send
            logger.warning("could not write the outbox %s: %s", self._outbox, exc)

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
        language: Language | None = None,
    ) -> bool:
        """Pretend to send a template; render it as text for the transcript."""
        locale = language or self._language
        key = self._template_keys.get(template)
        if key and len(body_params) == 3:
            body = messages_for(locale)[key]
            rendered = re.sub(r"\{\{([1-3])\}\}", lambda m: body_params[int(m[1]) - 1], body)
        else:
            rendered = f"[{template} / {locale}] " + " · ".join(body_params)
        self._record(to_e164, rendered, "template")
        return True

    async def is_connected(self) -> bool:
        """Always connected — there is no session or token to validate."""
        return True

    @staticmethod
    async def throttle_delay() -> None:
        """No anti-ban spacing needed when nothing is actually sent."""
        return None
