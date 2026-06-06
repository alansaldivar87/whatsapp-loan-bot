"""Webhook parsing tests using simulated Evolution v2 payloads.

These let us prove the inbound pipeline end-to-end (HTTP -> parse -> normalized message)
without a live WhatsApp connection, keeping ban-risk at zero while we build.
"""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from loanbot.main import app
from loanbot.webhook import parse_inbound


def _upsert(text_node: dict[str, Any], jid: str = "5212001234567@s.whatsapp.net",
            from_me: bool = False) -> dict[str, Any]:
    return {
        "event": "messages.upsert",
        "instance": "loanbot",
        "data": {
            "key": {"remoteJid": jid, "fromMe": from_me, "id": "ABC123"},
            "pushName": "Juan",
            "message": text_node,
            "messageType": "conversation",
            "messageTimestamp": 1700000000,
        },
    }


def test_parse_simple_conversation() -> None:
    msg = parse_inbound(_upsert({"conversation": "hola"}))
    assert msg is not None
    assert msg.sender_e164 == "+522001234567"
    assert msg.text == "hola"
    assert msg.from_me is False
    assert msg.push_name == "Juan"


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


def test_webhook_endpoint_accepts_payload() -> None:
    with TestClient(app) as client:
        resp = client.post("/webhook", json=_upsert({"conversation": "hola"}))
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}


def test_webhook_endpoint_tolerates_garbage() -> None:
    with TestClient(app) as client:
        resp = client.post("/webhook", json={"event": "weird"})
    assert resp.status_code == 200
