"""Shared data shapes with no internal dependencies (avoids import cycles)."""

from __future__ import annotations

from pydantic import BaseModel


class InboundMessage(BaseModel):
    instance: str | None
    sender_jid: str
    sender_e164: str | None       # None for groups / unparseable numbers
    push_name: str | None
    text: str                     # always a (possibly empty) string
    from_me: bool
