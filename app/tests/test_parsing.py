"""Phone normalization, including legacy Mexican mobile identifiers."""

from __future__ import annotations

import pytest

from example_phones import MX_EXAMPLE_PHONE, MX_LEGACY_ID, MX_NATIONAL
from loanbot.phones import jid_to_e164, to_e164


@pytest.mark.parametrize(
    "raw",
    [
        f"{MX_NATIONAL[:3]} {MX_NATIONAL[3:6]} {MX_NATIONAL[6:]}",
        MX_NATIONAL,
        f"+52 {MX_NATIONAL[:3]} {MX_NATIONAL[3:]}",
        MX_EXAMPLE_PHONE,
    ],
)
def test_to_e164_mx(raw: str) -> None:
    assert to_e164(raw, "MX") == MX_EXAMPLE_PHONE


@pytest.mark.parametrize("raw", ["", "abc", "123", "+1 555"])
def test_to_e164_invalid(raw: str) -> None:
    assert to_e164(raw, "MX") is None


@pytest.mark.parametrize(
    "jid",
    [
        f"{MX_LEGACY_ID}@s.whatsapp.net",
        f"{MX_EXAMPLE_PHONE[1:]}@s.whatsapp.net",
        f"{MX_LEGACY_ID}:12@s.whatsapp.net",
    ],
)
def test_jid_to_e164_user(jid: str) -> None:
    assert jid_to_e164(jid, "MX") == MX_EXAMPLE_PHONE


def test_jid_to_e164_group_is_none() -> None:
    assert jid_to_e164("example-group@g.us", "MX") is None
