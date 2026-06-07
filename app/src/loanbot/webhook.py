"""Evolution API webhook: parse incoming WhatsApp events and dispatch to the command engine.

Evolution posts every subscribed event to our single ``/webhook`` endpoint. We only act
on ``messages.upsert`` (an inbound message). Parsing is defensive: Evolution's payloads
vary across versions and message types, so anything unexpected yields ``None`` rather than
raising.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Request
from sqlmodel import Session

from loanbot.commands import handle_message
from loanbot.config import get_settings
from loanbot.db import engine
from loanbot.evolution_client import EvolutionClient
from loanbot.phones import jid_to_e164
from loanbot.schema import InboundMessage

logger = logging.getLogger("loanbot.webhook")
router = APIRouter()


def _extract_text(message: dict[str, Any]) -> str:
    """Pull human text from the several shapes WhatsApp uses."""
    if not isinstance(message, dict):
        return ""
    conv = message.get("conversation")
    if isinstance(conv, str):
        return conv
    ext = message.get("extendedTextMessage")
    if isinstance(ext, dict):
        ext_text = ext.get("text")
        if isinstance(ext_text, str):
            return ext_text
    # captions on media also count as text the admin might type
    for media in ("imageMessage", "videoMessage", "documentMessage"):
        node = message.get(media)
        if isinstance(node, dict):
            caption = node.get("caption")
            if isinstance(caption, str):
                return caption
    return ""


def parse_inbound(payload: dict[str, Any]) -> InboundMessage | None:
    """Return a normalized InboundMessage for a messages.upsert event, else None."""
    event = str(payload.get("event", "")).lower().replace("_", ".")
    if event != "messages.upsert":
        return None

    data = payload.get("data")
    if isinstance(data, list):  # some versions batch; take the first
        data = data[0] if data else None
    if not isinstance(data, dict):
        return None

    key = data.get("key")
    if not isinstance(key, dict):
        return None
    remote_jid = key.get("remoteJid")
    if not isinstance(remote_jid, str) or not remote_jid:
        return None

    region = get_settings().default_country
    return InboundMessage(
        instance=payload.get("instance"),
        sender_jid=remote_jid,
        sender_e164=jid_to_e164(remote_jid, region),
        push_name=data.get("pushName"),
        text=_extract_text(data.get("message") or {}).strip(),
        from_me=bool(key.get("fromMe", False)),
    )


@router.post("/webhook")
async def webhook(request: Request) -> dict[str, bool]:
    """Receive Evolution events. Always returns 200 quickly so Evolution won't retry."""
    try:
        payload = await request.json()
    except Exception:
        logger.warning("webhook: non-JSON body ignored")
        return {"ok": True}

    msg = parse_inbound(payload)
    if msg is None:
        return {"ok": True}  # not an inbound message we care about

    logger.info(
        "inbound from=%s (%s) fromMe=%s text=%r",
        msg.sender_e164 or msg.sender_jid, msg.push_name, msg.from_me, msg.text,
    )

    settings = get_settings()
    with Session(engine) as session:
        replies = handle_message(session, settings, msg)

    if replies:
        client = EvolutionClient(settings)
        for out in replies:
            await client.send_text(out.to, out.text)

    return {"ok": True}
