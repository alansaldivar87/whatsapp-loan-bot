"""WhatsApp webhook: parse inbound events and dispatch to the command engine.

Two payload shapes arrive at the single ``/webhook`` endpoint:

- **Meta Cloud API** (official, production): ``object == "whatsapp_business_account"``,
  messages nested under ``entry[].changes[].value.messages[]``. Meta also performs a
  one-time GET handshake (``hub.verify_token`` / ``hub.challenge``) when the webhook is
  registered, and signs every POST with ``X-Hub-Signature-256`` (HMAC over the raw body
  with the app secret) — mandatory to check here because this endpoint is exposed to the
  public internet through a tunnel/reverse proxy.
- **Evolution API** (legacy, local sims): ``event == "messages.upsert"`` with the
  Baileys message shape; optionally gated by the ``X-Webhook-Token`` shared secret.

Parsing is defensive: payloads vary across versions and message types, so anything
unexpected is ignored (HTTP 200) rather than raised — a webhook that errors gets retried
by the sender, and we never want a malformed sticker to cause a retry storm.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse
from sqlmodel import Session

from loanbot.commands import handle_message
from loanbot.config import get_settings
from loanbot.db import engine
from loanbot.phones import jid_to_e164, to_e164
from loanbot.schema import InboundMessage
from loanbot.wa import make_wa_client, send_outgoing

logger = logging.getLogger("loanbot.webhook")
router = APIRouter()


# --------------------------------------------------------------------------- Evolution
def _extract_text(message: dict[str, Any]) -> str:
    """Pull human text from the several shapes WhatsApp (Baileys) uses."""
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
    """Return a normalized InboundMessage for an Evolution messages.upsert event."""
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


# -------------------------------------------------------------------------------- Meta
def _meta_extract_text(message: dict[str, Any]) -> str:
    """Pull human text from a Cloud API message node."""
    kind = message.get("type")
    if kind == "text":
        body = (message.get("text") or {}).get("body")
        return body if isinstance(body, str) else ""
    if kind == "button":  # template quick-reply
        text = (message.get("button") or {}).get("text")
        return text if isinstance(text, str) else ""
    if kind == "interactive":
        node = message.get("interactive") or {}
        for reply_kind in ("button_reply", "list_reply"):
            reply = node.get(reply_kind)
            if isinstance(reply, dict):
                title = reply.get("title")
                if isinstance(title, str):
                    return title
        return ""
    # captions on media also count as text the admin might type
    for media in ("image", "video", "document"):
        node = message.get(media)
        if isinstance(node, dict):
            caption = node.get("caption")
            if isinstance(caption, str):
                return caption
    return ""


def parse_meta_inbound(payload: dict[str, Any]) -> list[InboundMessage]:
    """Normalize a Cloud API webhook payload into InboundMessages.

    Status callbacks (sent/delivered/read) share the endpoint but carry no
    ``messages`` array — they yield an empty list. ``from_me`` is always False:
    the Cloud API never echoes the bot's own sends as inbound messages."""
    if payload.get("object") != "whatsapp_business_account":
        return []
    region = get_settings().default_country
    inbound: list[InboundMessage] = []
    for entry in payload.get("entry") or []:
        if not isinstance(entry, dict):
            continue
        for change in entry.get("changes") or []:
            if not isinstance(change, dict):
                continue
            value = change.get("value")
            if not isinstance(value, dict):
                continue
            for update in value.get("statuses") or []:
                if not isinstance(update, dict):
                    continue
                status = update.get("status")
                if status in ("sent", "delivered", "read", "failed"):
                    codes = [err["code"] for err in update.get("errors") or []
                             if isinstance(err, dict) and type(err.get("code")) is int]
                    logger.info("Meta event: delivery=%s error_codes=%s", status, codes)
            names = {
                c.get("wa_id"): (c.get("profile") or {}).get("name")
                for c in value.get("contacts") or []
                if isinstance(c, dict)
            }
            for message in value.get("messages") or []:
                if not isinstance(message, dict):
                    continue
                wa_id = message.get("from")
                if not isinstance(wa_id, str) or not wa_id:
                    continue
                inbound.append(
                    InboundMessage(
                        instance=(value.get("metadata") or {}).get("phone_number_id"),
                        sender_jid=f"{wa_id}@s.whatsapp.net",
                        sender_e164=to_e164("+" + wa_id, region),
                        push_name=names.get(wa_id),
                        text=_meta_extract_text(message).strip(),
                        from_me=False,
                    )
                )
    return inbound


def _valid_meta_signature(secret: str, raw_body: bytes, header: str) -> bool:
    expected = "sha256=" + hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(header, expected)


# --------------------------------------------------------------------------- endpoints
@router.get("/webhook")
async def webhook_verify(request: Request) -> PlainTextResponse:
    """Meta's one-time registration handshake: echo hub.challenge when the verify
    token matches. Anything else is 403 — this route serves no other purpose."""
    params = request.query_params
    settings = get_settings()
    if (
        params.get("hub.mode") == "subscribe"
        and settings.meta_verify_token
        and hmac.compare_digest(
            params.get("hub.verify_token", ""), settings.meta_verify_token
        )
    ):
        return PlainTextResponse(params.get("hub.challenge", ""))
    raise HTTPException(status_code=403, detail="verification failed")


@router.post("/webhook")
async def webhook(request: Request) -> dict[str, bool]:
    """Receive WhatsApp events (Meta or Evolution shape). Returns 200 quickly so the
    sender won't retry.

    Auth is per-shape: Meta POSTs must carry a valid ``X-Hub-Signature-256`` when
    META_APP_SECRET is set (the endpoint is public through the tunnel — without this
    check anyone could forge admin commands); Evolution POSTs must match the optional
    ``X-Webhook-Token``. Constant-time compares avoid leaking secrets via timing."""
    settings = get_settings()
    raw_body = await request.body()
    try:
        payload = json.loads(raw_body)
    except ValueError:
        logger.warning("webhook: non-JSON body ignored")
        return {"ok": True}
    if not isinstance(payload, dict):
        return {"ok": True}

    on_meta = settings.whatsapp_provider == "meta"
    if payload.get("object") == "whatsapp_business_account":
        # On the Meta provider the signature check is mandatory: with no secret the
        # compare fails and we 401, rather than silently accepting forged admin commands.
        if settings.meta_app_secret or on_meta:
            header = request.headers.get("x-hub-signature-256", "")
            if not _valid_meta_signature(settings.meta_app_secret, raw_body, header):
                logger.warning("webhook: rejected Meta POST with bad/missing signature")
                raise HTTPException(status_code=401, detail="unauthorized")
        messages = parse_meta_inbound(payload)
    else:
        # The Evolution branch authenticates with an optional token, so it must never
        # be reachable while we're on Meta — otherwise anyone could POST an
        # Evolution-shaped body with an admin's number in `remoteJid` and run commands.
        if on_meta:
            logger.warning("webhook: rejected non-Meta payload while provider=meta")
            raise HTTPException(status_code=401, detail="unauthorized")
        if settings.webhook_token:
            provided = request.headers.get("x-webhook-token", "")
            if not hmac.compare_digest(provided, settings.webhook_token):
                logger.warning("webhook: rejected request with missing/invalid token")
                raise HTTPException(status_code=401, detail="unauthorized")
        msg = parse_inbound(payload)
        messages = [msg] if msg is not None else []

    # Skip messages with no text (sticker, voice note, image w/o caption, status
    # callbacks). Ack with 200 so the sender doesn't retry.
    actionable = [msg for msg in messages if msg.text]
    if not actionable:
        return {"ok": True}

    if payload.get("object") == "whatsapp_business_account":
        logger.info("Meta event: inbound messages=%d", len(actionable))
    replies = []
    with Session(engine) as session:
        for msg in actionable:
            replies.extend(handle_message(session, settings, msg))

    if replies:
        async with make_wa_client(settings) as client:
            for out in replies:
                # send_outgoing routes template-bearing messages (reminders, first
                # contact) through send_template so they deliver outside the 24h window.
                await send_outgoing(client, out)

    return {"ok": True}
