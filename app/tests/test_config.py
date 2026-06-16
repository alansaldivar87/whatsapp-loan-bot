"""Settings validation: refuse to boot with a weak or placeholder ADMIN_TOKEN."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from loanbot.config import Settings


def test_admin_token_empty_rejected() -> None:
    with pytest.raises(ValidationError) as exc:
        Settings(admin_token="")
    assert "ADMIN_TOKEN" in str(exc.value)


def test_admin_token_placeholder_rejected() -> None:
    with pytest.raises(ValidationError) as exc:
        Settings(admin_token="change-me")
    assert "ADMIN_TOKEN" in str(exc.value)


def test_admin_token_strong_value_accepted() -> None:
    s = Settings(admin_token="a-real-secret-value-abc123")
    assert s.admin_token == "a-real-secret-value-abc123"
