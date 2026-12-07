"""Mexico-specific parser fixtures from libphonenumber's published example metadata."""

from __future__ import annotations

import phonenumbers

_example = phonenumbers.example_number("MX")
assert _example is not None
MX_EXAMPLE_PHONE = phonenumbers.format_number(_example, phonenumbers.PhoneNumberFormat.E164)
MX_NATIONAL = str(_example.national_number)
MX_LEGACY_ID = f"521{MX_NATIONAL}"
