"""Meta Cloud API webhook tests: GET verification handshake, X-Hub-Signature-256
enforcement, payload parsing, and dispatch — all with simulated Graph payloads so no
Meta account is needed to prove the inbound pipeline."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from typing import Any
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from example_phones import MX_EXAMPLE_PHONE, MX_LEGACY_ID
from loanbot import webhook as webhook_mod
from loanbot.config import get_settings
from loanbot.evolution_client import EvolutionClient
from loanbot.main import app
from loanbot.webhook import parse_meta_inbound


def _meta_payload(
    text: str = "hola",
    wa_id: str = MX_LEGACY_ID,
    name: str = "Demo",
    message_extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    message: dict[str, Any] = {
        "from": wa_id,
        "id": "wamid.ABC123",
        "timestamp": "1700000000",
        "type": "text",
        "text": {"body": text},
    }
    if message_extra is not None:
        message = message_extra
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "example-waba",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {
                                "display_phone_number": "+12025550105",
                                "phone_number_id": "example-sender-id",
                            },
                            "contacts": [
                                {"profile": {"name": name}, "wa_id": wa_id}
                            ],
                            "messages": [message],
                        },
                    }
                ],
            }
        ],
    }


def _status_payload() -> dict[str, Any]:
    """Delivery-receipt callback: same endpoint, no `messages` array."""
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "example-waba",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {"phone_number_id": "example-sender-id"},
                            "statuses": [
                                {"id": "wamid.X", "status": "delivered",
                                 "recipient_id": MX_LEGACY_ID}
                            ],
                        },
                    }
                ],
            }
        ],
    }


# ------------------------------------------------------------------------ pure parsing
def test_parse_meta_text_message() -> None:
    msgs = parse_meta_inbound(_meta_payload("hola"))
    assert len(msgs) == 1
    msg = msgs[0]
    # The carrier's legacy mobile form has an extra 1 after the country code.
    assert msg.sender_e164 == MX_EXAMPLE_PHONE
    assert msg.text == "hola"
    assert msg.push_name == "Demo"
    assert msg.from_me is False
    assert msg.instance == "example-sender-id"


def test_parse_meta_us_number() -> None:
    msgs = parse_meta_inbound(_meta_payload("menú", wa_id="12025550104", name="Demo Operator"))
    assert len(msgs) == 1
    assert msgs[0].sender_e164 == "+12025550104"


def test_parse_meta_button_reply() -> None:
    msgs = parse_meta_inbound(
        _meta_payload(
            message_extra={
                "from": MX_LEGACY_ID,
                "type": "button",
                "button": {"payload": "PAGADO", "text": "pagado"},
            }
        )
    )
    assert len(msgs) == 1
    assert msgs[0].text == "pagado"


def test_parse_meta_image_without_caption_yields_empty_text() -> None:
    msgs = parse_meta_inbound(
        _meta_payload(
            message_extra={
                "from": MX_LEGACY_ID,
                "type": "image",
                "image": {"id": "MEDIA_ID", "mime_type": "image/jpeg"},
            }
        )
    )
    assert len(msgs) == 1
    assert msgs[0].text == ""


def test_parse_meta_status_callback_yields_nothing() -> None:
    assert parse_meta_inbound(_status_payload()) == []


def test_parse_non_meta_object_yields_nothing() -> None:
    assert parse_meta_inbound({"object": "page", "entry": []}) == []


# ------------------------------------------------------------------- GET verification
def test_webhook_get_echoes_challenge_on_valid_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secured = get_settings().model_copy(update={"meta_verify_token": "vt-123"})
    monkeypatch.setattr(webhook_mod, "get_settings", lambda: secured)
    with TestClient(app) as client:
        resp = client.get(
            "/webhook",
            params={
                "hub.mode": "subscribe",
                "hub.verify_token": "vt-123",
                "hub.challenge": "424242",
            },
        )
    assert resp.status_code == 200
    assert resp.text == "424242"


def test_webhook_get_rejects_bad_or_missing_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secured = get_settings().model_copy(update={"meta_verify_token": "vt-123"})
    monkeypatch.setattr(webhook_mod, "get_settings", lambda: secured)
    with TestClient(app) as client:
        wrong = client.get(
            "/webhook",
            params={"hub.mode": "subscribe", "hub.verify_token": "nope",
                    "hub.challenge": "x"},
        )
        assert wrong.status_code == 403
        # unconfigured verify token must never verify anything
        assert client.get("/webhook").status_code == 403


# --------------------------------------------------------------- signature enforcement
def _signed_headers(secret: str, body: bytes) -> dict[str, str]:
    sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return {"X-Hub-Signature-256": sig, "Content-Type": "application/json"}


def test_meta_post_rejected_without_valid_signature(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secured = get_settings().model_copy(update={"meta_app_secret": "app-secret"})
    monkeypatch.setattr(webhook_mod, "get_settings", lambda: secured)
    body = json.dumps(_meta_payload()).encode()
    with TestClient(app) as client:
        missing = client.post(
            "/webhook", content=body, headers={"Content-Type": "application/json"}
        )
        assert missing.status_code == 401
        forged = client.post(
            "/webhook", content=body, headers=_signed_headers("wrong-secret", body)
        )
        assert forged.status_code == 401


def test_meta_post_accepted_with_valid_signature_and_dispatches(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    secured = get_settings().model_copy(update={"meta_app_secret": "app-secret"})
    monkeypatch.setattr(webhook_mod, "get_settings", lambda: secured)
    sent: list[tuple[str, str]] = []

    async def _spy_send(self: EvolutionClient, to: str, text: str) -> bool:  # noqa: ARG001
        sent.append((to, text))
        return True

    # Sender is NOT an admin (conftest sets +12025550198), so the bot answers with
    # the polite brush-off — one outbound message proves parse -> dispatch -> send.
    caplog.set_level(logging.INFO, logger="loanbot.webhook")
    body = json.dumps(_meta_payload("Private fixture text", name="Private fixture name")).encode()
    with patch.object(EvolutionClient, "send_text", _spy_send), TestClient(app) as client:
        resp = client.post(
            "/webhook", content=body, headers=_signed_headers("app-secret", body)
        )
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}
    assert len(sent) == 1
    assert sent[0][0] == MX_EXAMPLE_PHONE
    assert "Private fixture" not in caplog.text and MX_EXAMPLE_PHONE not in caplog.text


def test_meta_status_callback_acked_without_dispatch() -> None:
    sent: list[str] = []

    async def _spy_send(self: EvolutionClient, to: str, text: str) -> bool:  # noqa: ARG001
        sent.append(to)
        return True

    with patch.object(EvolutionClient, "send_text", _spy_send), TestClient(app) as client:
        resp = client.post("/webhook", json=_status_payload())
    assert resp.status_code == 200
    assert sent == []


def test_status_event_logs_only_public_delivery_metadata(caplog: pytest.LogCaptureFixture) -> None:
    payload = _status_payload()
    update = payload["entry"][0]["changes"][0]["value"]["statuses"][0]
    update.update(status="failed", errors=[{"code": 131047, "message": "Private fixture data"}])
    caplog.set_level(logging.INFO, logger="loanbot.webhook")
    assert parse_meta_inbound(payload) == []
    assert "failed" in caplog.text and "131047" in caplog.text
    assert update["recipient_id"] not in caplog.text and update["id"] not in caplog.text
    assert "Private fixture data" not in caplog.text
