"""Shared test fixtures.

This sets DATABASE_URL to a throwaway temp file *before* any loanbot module is imported,
so tests never read or write a real/dev database. The engine in loanbot.db is built from
settings at import time, hence the early os.environ assignment.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

_tmp_db = Path(tempfile.gettempdir()) / "loanbot_test.db"
_tmp_db.unlink(missing_ok=True)
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp_db.as_posix()}"
os.environ.setdefault("ADMIN_PHONES", "+525500000000")
