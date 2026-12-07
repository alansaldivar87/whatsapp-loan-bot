"""Webhook parsing tests using simulated Evolution v2 payloads.

These let us prove the inbound pipeline end-to-end (HTTP -> parse -> normalized message)
without a live WhatsApp connection, keeping ban-risk at zero while we build.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from loanbot import webhook as webhook_mod
from loanbot.config import get_settings
from loanbot.evolution_client import EvolutionClient
from loanbot.main import app
from loanbot.webhook import parse_inbound


def _upsert(text_node: dict[str, Any], jid: str = "12025550104@s.whatsapp.net",
            from_me: bool = False) -> dict[str, Any]:
    return {
        "event": "messages.upsert",
        "instance": "loanbot",
        "data": {
            "key": {"remoteJid": jid, "fromMe": from_me, "id": "ABC123"},
            "pushName": "Demo",
            "message": text_node,
            "messageType": "conversation",
            "messageTimestamp": 1700000000,
        },
    }


def test_parse_simple_conversation() -> None:
    msg = parse_inbound(_upsert({"conversation": "hola"}))
    assert msg is not None
    assert msg.sender_e164 == "+12025550104"
    assert msg.text == "hola"
    assert msg.from_me is False
    assert msg.push_name == "Demo"


def test_parse_extended_text() -> None:
    msg = parse_inbound(_upsert({"extendedTextMessage": {"text": "  nuevo  "}}))
    assert msg is not None
    assert msg.text == "nuevo"  # trimmed


def test_parse_media_caption() -> None:
    msg = parse_inbound(_upsert({"imageMessage": {"caption": "comprobante"}}))
    assert msg is not None
    assert msg.text == "comprobante"


def test_non_message_event_ignored() -> None:
    assert parse_inbound({"event": "connection.update", "data": {}}) is None


def test_uppercase_event_name_handled() -> None:
    payload = _upsert({"conversation": "x"})
    payload["event"] = "MESSAGES_UPSERT"
    assert parse_inbound(payload) is not None


def test_group_message_has_no_e164() -> None:
    msg = parse_inbound(_upsert({"conversation": "hi"}, jid="12036301@g.us"))
    assert msg is not None
    assert msg.sender_e164 is None


def test_parse_from_me_flag() -> None:
    """from_me must flow from the key into the normalized InboundMessage (parse-path)."""
    msg = parse_inbound(_upsert({"conversation": "x"}, from_me=True))
    assert msg is not None
    assert msg.from_me is True


def test_parse_empty_text_message() -> None:
    """Sticker / voice / image-without-caption payloads produce an empty text."""
    msg = parse_inbound(_upsert({}))  # no conversation, no extended, no media caption
    assert msg is not None
    assert msg.text == ""


def test_webhook_endpoint_accepts_payload() -> None:
    with (
        patch.object(EvolutionClient, "send_text", new_callable=AsyncMock) as send,
        TestClient(app) as client,
    ):
        resp = client.post("/webhook", json=_upsert({"conversation": "hola"}))
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}
    send.assert_awaited_once()


def test_webhook_endpoint_tolerates_garbage() -> None:
    with TestClient(app) as client:
        resp = client.post("/webhook", json={"event": "weird"})
    assert resp.status_code == 200


def test_webhook_skips_dispatch_for_empty_text() -> None:
    """A sticker / voice / image-without-caption must not trigger an outbound message.
    We patch ``send_text`` to detect any call — if the webhook were to dispatch
    despite the empty text, this test would record a recipient and fail."""
    sent: list[str] = []

    async def _spy_send(self: EvolutionClient, to: str, text: str) -> bool:  # noqa: ARG001
        sent.append(to)
        return True

    with patch.object(EvolutionClient, "send_text", _spy_send), TestClient(app) as client:
        resp = client.post("/webhook", json=_upsert({}))  # no text fields
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}
    assert sent == []  # no outbound message for a sticker


# --- optional webhook auth (WEBHOOK_TOKEN) ---
def test_webhook_rejects_missing_or_bad_token(monkeypatch: pytest.MonkeyPatch) -> None:
    """When WEBHOOK_TOKEN is set, a request without the matching X-Webhook-Token header
    is rejected before any processing — defense-in-depth against a forged payload."""
    secured = get_settings().model_copy(update={"webhook_token": "s3cret-token"})
    monkeypatch.setattr(webhook_mod, "get_settings", lambda: secured)
    with TestClient(app) as client:
        no_header = client.post("/webhook", json=_upsert({"conversation": "hola"}))
        assert no_header.status_code == 401
        wrong = client.post(
            "/webhook", json=_upsert({"conversation": "hola"}),
            headers={"X-Webhook-Token": "wrong"},
        )
        assert wrong.status_code == 401


def test_webhook_accepts_matching_token(monkeypatch: pytest.MonkeyPatch) -> None:
    secured = get_settings().model_copy(update={"webhook_token": "s3cret-token"})
    monkeypatch.setattr(webhook_mod, "get_settings", lambda: secured)
    with TestClient(app) as client:
        ok = client.post(
            "/webhook", json=_upsert({}),  # empty text -> no dispatch, just the 200 ack
            headers={"X-Webhook-Token": "s3cret-token"},
        )
    assert ok.status_code == 200
    assert ok.json() == {"ok": True}
