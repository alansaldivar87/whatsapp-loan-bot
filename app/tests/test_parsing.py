"""Tests for phone normalization (the Mexican-mobile quirk is the tricky part)."""

from __future__ import annotations

import pytest

from loanbot.phones import jid_to_e164, to_e164


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2001234567", "+522001234567"),       # MX local 10-digit
        ("2001234567", "+522001234567"),         # bare 10-digit, region MX
        ("+522001234567", "+522001234567"),   # already international
        ("+522001234567", "+522001234567"),      # canonical
    ],
)
def test_to_e164_mx(raw: str, expected: str) -> None:
    assert to_e164(raw, "MX") == expected


@pytest.mark.parametrize("raw", ["", "abc", "123", "+1 555"])
def test_to_e164_invalid(raw: str) -> None:
    assert to_e164(raw, "MX") is None


@pytest.mark.parametrize(
    ("jid", "expected"),
    [
        ("5212001234567@s.whatsapp.net", "+522001234567"),  # legacy "521" mobile form
        ("522001234567@s.whatsapp.net", "+522001234567"),   # plain "52" form
        ("5212001234567:12@s.whatsapp.net", "+522001234567"),  # with device suffix
    ],
)
def test_jid_to_e164_user(jid: str, expected: str) -> None:
    assert jid_to_e164(jid, "MX") == expected


def test_jid_to_e164_group_is_none() -> None:
    assert jid_to_e164("12345@g.us", "MX") is None
