"""Isolate integration tests from deployment settings and other concurrent test runs."""

from __future__ import annotations

import os
from pathlib import Path
from tempfile import TemporaryDirectory

from loanbot.config import Settings

# The engine is created at import time. Set the database and provider before importing
# loanbot, even if the developer's shell already has credentials for a real deployment.
Settings.model_config["env_file"] = None
_test_dir = TemporaryDirectory(prefix="loanbot-test-")
_test_db = Path(_test_dir.name) / "ledger.db"
os.environ.update(
    DATABASE_URL=f"sqlite:///{_test_db.as_posix()}",
    WHATSAPP_PROVIDER="evolution",
    BOT_LANGUAGE="en_US",
    EVOLUTION_BASE_URL="http://127.0.0.1:1",
    EVOLUTION_API_KEY="test-evolution-key",
    ADMIN_PHONES="+12025550198",
    SUPER_ADMIN_PHONES="",
    ADMIN_TOKEN="test-only-admin-token",
    META_ACCESS_TOKEN="",
    META_PHONE_NUMBER_ID="",
    META_WABA_ID="",
    META_APP_SECRET="",
    META_VERIFY_TOKEN="",
    WEBHOOK_TOKEN="",
    CONSOLE_OUTBOX_PATH="",
)


def pytest_unconfigure() -> None:
    from loanbot.db import engine

    engine.dispose()
    _test_dir.cleanup()
