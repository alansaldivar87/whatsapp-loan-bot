"""Tests for phone normalization (the Mexican-mobile quirk is the tricky part)."""

from __future__ import annotations

import pytest

from loanbot.phones import jid_to_e164, to_e164


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("55 1234 5678", "+525512345678"),       # MX local 10-digit
        ("5512345678", "+525512345678"),         # bare 10-digit, region MX
        ("+52 55 1234 5678", "+525512345678"),   # already international
        ("+525512345678", "+525512345678"),      # canonical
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
        ("5215512345678@s.whatsapp.net", "+525512345678"),  # legacy "521" mobile form
        ("525512345678@s.whatsapp.net", "+525512345678"),   # plain "52" form
        ("5215512345678:12@s.whatsapp.net", "+525512345678"),  # with device suffix
    ],
)
def test_jid_to_e164_user(jid: str, expected: str) -> None:
    assert jid_to_e164(jid, "MX") == expected


def test_jid_to_e164_group_is_none() -> None:
    assert jid_to_e164("120363012345678901@g.us", "MX") is None
