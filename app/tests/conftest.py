"""Shared test fixtures.

This sets DATABASE_URL to a throwaway temp file *before* any loanbot module is imported,
so tests never read or write a real/dev database. The engine in loanbot.db is built from
settings at import time, hence the early os.environ assignment. The temp file is
overwritten on the next test run — that's the cleanup contract.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

_tmp_db = Path(tempfile.gettempdir()) / "loanbot_test.db"
_tmp_db.unlink(missing_ok=True)
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp_db.as_posix()}"
os.environ.setdefault("ADMIN_PHONES", "+525500000000")
# The Settings validator refuses empty / placeholder ADMIN_TOKEN; tests need a
# non-empty value to import the loanbot package. Individual tests can override.
os.environ.setdefault("ADMIN_TOKEN", "test-admin-token-do-not-use-in-prod")
os.environ.setdefault("EVOLUTION_API_KEY", "test-evolution-key")
