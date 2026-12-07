"""Settings validation: refuse to boot with a weak or placeholder ADMIN_TOKEN."""

from __future__ import annotations

import re
from pathlib import Path
from string import Formatter

import pytest
from pydantic import ValidationError

from loanbot.config import Settings
from loanbot.messages import ENGLISH, SPANISH


def test_admin_token_empty_rejected() -> None:
    with pytest.raises(ValidationError) as exc:
        Settings(admin_token="")
    assert "ADMIN_TOKEN" in str(exc.value)


def test_admin_token_placeholder_rejected() -> None:
    with pytest.raises(ValidationError) as exc:
        Settings(admin_token="change-me")
    assert "ADMIN_TOKEN" in str(exc.value)


def test_admin_token_strong_value_accepted() -> None:
    s = Settings(admin_token="test-only-example")
    assert s.admin_token == "test-only-example"


def test_reply_language_is_english_by_default(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("BOT_LANGUAGE", raising=False)
    assert Settings().bot_language == "en_US"
    monkeypatch.setenv("BOT_LANGUAGE", "es_MX")
    assert Settings().bot_language == "es_MX"
    monkeypatch.setenv("BOT_LANGUAGE", "xx_UNKNOWN")
    with pytest.raises(ValidationError, match="bot_language"):
        Settings()


def test_message_catalogs_have_matching_keys_and_format_fields() -> None:
    formatter = Formatter()

    def fields(text: str) -> set[tuple[str, str, str | None]]:
        return {(name, spec, conversion) for _, name, spec, conversion in formatter.parse(text)
                if name is not None}

    assert ENGLISH.strings.keys() == SPANISH.strings.keys()
    for key, english in ENGLISH.strings.items():
        spanish = SPANISH[key]
        assert english.strip() and spanish.strip(), key
        assert fields(english) == fields(spanish), key
    for key in ("pre_due", "due", "overdue", "update"):
        for catalog in (ENGLISH, SPANISH):
            assert re.findall(r"\{\{(\d+)\}\}", catalog[f"template_{key}"]) == ["1", "2", "3"]
