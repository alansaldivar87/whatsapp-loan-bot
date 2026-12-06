"""Exercise template selection through the same providers and scripts used by operators."""

from __future__ import annotations

import importlib
import json
import logging
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from loanbot.commands import Outgoing
from loanbot.config import Settings
from loanbot.messages import ENGLISH, Language
from loanbot.meta_client import MetaClient
from loanbot.wa import make_wa_client, send_outgoing


@pytest.mark.parametrize("language", ["en_US", "es_MX"])
async def test_template_send_uses_configured_provider_language(
    language: Language, tmp_path: Path, caplog: pytest.LogCaptureFixture,
) -> None:
    recipient = "+12025550115"
    out = Outgoing(recipient, "Example fallback", "test_reminder", ("Private example", "$50 MXN"))
    settings = Settings(bot_language=language, whatsapp_provider="console",
                        console_outbox_path=str(tmp_path / "transcript.jsonl"))
    caplog.set_level(logging.INFO, logger="loanbot.console")
    async with make_wa_client(settings) as client:
        assert await send_outgoing(client, out)
    record = json.loads(Path(settings.console_outbox_path).read_text(encoding="utf-8"))
    assert record["to"] == recipient and record["kind"] == "template"
    assert language in record["text"]
    assert recipient not in caplog.text and "Private example" not in caplog.text

    settings = Settings(bot_language=language, whatsapp_provider="meta", meta_access_token="demo",
                        meta_verify_token="test-verify", meta_app_secret="test-app-only",
                        meta_phone_number_id="example-sender")
    post = AsyncMock(return_value=True)
    with patch.object(MetaClient, "_post_message", post):
        async with make_wa_client(settings) as client:
            assert await send_outgoing(client, out)
    body = post.await_args.args[0]
    assert body["to"] == recipient[1:]
    assert body["template"] == {
        "name": out.template,
        "language": {"code": language},
        "components": [{"type": "body", "parameters": [
            {"type": "text", "text": "Private example"}, {"type": "text", "text": "$50 MXN"},
        ]}],
    }


def test_template_creation_is_idempotent_per_name_and_language(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    templates = importlib.import_module("meta_templates")
    existing = [{"name": name, "language": "es_MX"} for name in templates.DEFAULT_NAMES.values()]
    created: list[dict[str, Any]] = []

    def fake_graph(
        url: str, token: str, payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if payload is None:
            if "after=next-page" in url:
                return {"data": [{"name": "custom_due", "language": "en_US"}, *existing]}
            return {"data": [], "paging": {"next": "more", "cursors": {"after": "next-page"}}}
        created.append(payload)
        existing.append({"name": payload["name"], "language": payload["language"]})
        return {"status": "PENDING"}

    monkeypatch.setattr(templates, "graph", fake_graph)
    env = {"META_TEMPLATE_DUE": "custom_due"}
    assert templates.create("https://example.invalid", "demo", "example-account", env, "en_US") == 0
    expected = {name: ENGLISH[f"template_{kind}"] for kind, name in templates.DEFAULT_NAMES.items()
                if kind != "due"}
    assert {row["name"] for row in created} == set(expected)
    assert {row["language"] for row in created} == {"en_US"}
    for row in created:
        body = row["components"][0]
        assert body["type"] == "BODY" and body["text"] == expected[row["name"]]
        assert len(body["example"]["body_text"][0]) == 3
    assert templates.create("https://example.invalid", "demo", "example-account", env, "en_US") == 0
    assert len(created) == len(expected)


def test_smoke_requires_a_recipient_before_requesting_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    smoke = importlib.import_module("meta_smoke")
    monkeypatch.setattr("sys.argv", ["meta_smoke.py"])
    monkeypatch.setattr(smoke, "read_env", lambda _: {})
    monkeypatch.setattr(smoke, "graph", lambda *args: pytest.fail("Contacted a live provider"))
    monkeypatch.setattr(smoke, "prompt_for_token", lambda: pytest.fail("Requested a credential"))
    with pytest.raises(SystemExit) as exit_info:
        smoke.main()
    assert exit_info.value.code == 2


async def test_meta_error_logs_omit_borrower_and_message_details(
    caplog: pytest.LogCaptureFixture,
) -> None:
    recipient, body = "+12025550115", "Private fixture amount"
    settings = Settings(meta_phone_number_id="example-sender")
    request = httpx.Request("POST", "https://example.invalid/messages")
    response = httpx.Response(400, request=request, text=f"{recipient} {body}")
    with patch.object(httpx.AsyncClient, "post", new_callable=AsyncMock, return_value=response):
        async with MetaClient(settings) as client:
            assert not await client.send_text(recipient, body)
    assert "400" in caplog.text and recipient not in caplog.text and body not in caplog.text
