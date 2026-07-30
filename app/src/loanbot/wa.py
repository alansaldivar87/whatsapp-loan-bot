"""Provider selection for the WhatsApp send client.

Business logic (webhook replies, reminder engine, health probe) talks to whichever
client this factory returns; both expose the same surface (async context manager,
``send_text``, ``is_connected``, ``throttle_delay``).

``WHATSAPP_PROVIDER=meta`` -> official Meta Cloud API (production path).
``WHATSAPP_PROVIDER=evolution`` -> legacy unofficial Evolution/Baileys stack.
"""

from __future__ import annotations

from loanbot.config import Settings
from loanbot.evolution_client import EvolutionClient
from loanbot.meta_client import MetaClient

WhatsAppClient = EvolutionClient | MetaClient


def make_wa_client(settings: Settings, *, timeout: float = 20.0) -> WhatsAppClient:
    if settings.whatsapp_provider == "meta":
        return MetaClient(settings, timeout=timeout)
    return EvolutionClient(settings, timeout=timeout)
