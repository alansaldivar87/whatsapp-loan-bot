"""Provider selection for the WhatsApp send client.

Business logic (webhook replies, reminder engine, health probe) talks to whichever
client this factory returns; both expose the same surface (async context manager,
``send_text``, ``is_connected``, ``throttle_delay``).

``WHATSAPP_PROVIDER=meta`` -> official Meta Cloud API (production path).
``WHATSAPP_PROVIDER=evolution`` -> legacy unofficial Evolution/Baileys stack.
``WHATSAPP_PROVIDER=console`` -> no network; sends are logged (offline demo/test).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from loanbot.config import Settings
from loanbot.console_client import ConsoleClient
from loanbot.evolution_client import EvolutionClient
from loanbot.meta_client import MetaClient

if TYPE_CHECKING:
    from loanbot.commands import Outgoing

logger = logging.getLogger("loanbot.wa")

WhatsAppClient = EvolutionClient | MetaClient | ConsoleClient


def make_wa_client(settings: Settings, *, timeout: float = 20.0) -> WhatsAppClient:
    if settings.whatsapp_provider == "meta":
        return MetaClient(settings, timeout=timeout)
    if settings.whatsapp_provider == "console":
        return ConsoleClient(settings, timeout=timeout)
    return EvolutionClient(settings, timeout=timeout)


async def send_outgoing(client: WhatsAppClient, out: Outgoing) -> bool:
    """Deliver one Outgoing through the client's best capability.

    Messages that must reach customers outside the 24h service window (reminders,
    first contact) carry a pre-approved template name + params; providers that
    support templates (Meta, console) send that, everything else falls back to the
    free-form text — Evolution has no window restriction, so text is equivalent.

    If the template send fails (not approved yet, paused by Meta, bad params) we still
    try the free-form text: when the customer wrote to us recently the window is open
    and the message gets through, which beats staying silent."""
    if out.template and hasattr(client, "send_template"):
        if await client.send_template(
            out.to, out.template, list(out.template_params or ())
        ):
            return True
        logger.warning(
            "template %r to %s failed; falling back to free-form text", out.template, out.to
        )
    return await client.send_text(out.to, out.text)
