"""FastAPI application entrypoint.

The lifespan handler creates DB tables and starts the APScheduler daily reminder job on
startup, and shuts the scheduler down on exit. Routes: the Evolution ``/webhook``, a
``/health`` probe, and a token-guarded ``/admin/run-reminders`` to trigger a scan on demand.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException
from sqlmodel import Session

from loanbot import __version__
from loanbot.config import get_settings
from loanbot.db import engine, init_db
from loanbot.reminders import run_reminders, today_in_tz
from loanbot.scheduler import create_scheduler
from loanbot.webhook import router as webhook_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    init_db()
    scheduler = create_scheduler(get_settings())
    scheduler.start()
    try:
        yield
    finally:
        scheduler.shutdown(wait=False)


app = FastAPI(title="loanbot", version=__version__, lifespan=lifespan)
app.include_router(webhook_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.post("/admin/run-reminders")
async def run_reminders_now(
    x_admin_token: str | None = Header(default=None),
) -> dict[str, int]:
    """Manually trigger a reminder scan (for testing / catch-up). Guarded by a shared token."""
    settings = get_settings()
    if not x_admin_token or x_admin_token != settings.admin_token:
        raise HTTPException(status_code=401, detail="unauthorized")
    with Session(engine) as session:
        return await run_reminders(session, settings, today_in_tz(settings))
