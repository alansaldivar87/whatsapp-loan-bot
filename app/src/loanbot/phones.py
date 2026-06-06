"""Phone-number normalization.

WhatsApp identifies users by a JID like ``5212001234567@s.whatsapp.net``. We normalize
everything to canonical E.164 (``+522001234567``) so admin matching and customer storage
are consistent.

Mexican quirk: WhatsApp mobile JIDs often carry a legacy ``1`` right after the country
code (``521`` + 10 digits). The real E.164 for MX mobiles has no such ``1`` (``+52`` + 10
digits), so we strip it when the longer form fails to validate.
"""

from __future__ import annotations

import phonenumbers


def to_e164(raw: str, default_region: str = "MX") -> str | None:
    """Return canonical E.164 (e.g. ``+522001234567``) or ``None`` if not a valid number."""
    candidates = [raw]
    digits = "".join(ch for ch in raw if ch.isdigit())
    # MX legacy-mobile form: 52 + 1 + 10 digits -> retry without the inserted 1.
    if digits.startswith("521") and len(digits) == 13:
        candidates.append("+52" + digits[3:])

    for cand in candidates:
        text = cand if cand.strip().startswith("+") else cand
        try:
            num = phonenumbers.parse(text, default_region)
        except phonenumbers.NumberParseException:
            continue
        if phonenumbers.is_valid_number(num):
            return phonenumbers.format_number(num, phonenumbers.PhoneNumberFormat.E164)
    return None


def jid_to_e164(jid: str, default_region: str = "MX") -> str | None:
    """Convert a WhatsApp user JID to E.164. Returns ``None`` for groups or invalid JIDs."""
    if "@g.us" in jid:  # group chat, not an individual — ignore
        return None
    local = jid.split("@", 1)[0]
    local = local.split(":", 1)[0]  # drop device suffix like ":12"
    if not local:
        return None
    # JID numbers have no leading '+'; add one so phonenumbers treats it as international.
    return to_e164("+" + local if not local.startswith("+") else local, default_region)
