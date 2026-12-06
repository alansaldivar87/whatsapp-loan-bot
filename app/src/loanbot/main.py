"""FastAPI application entrypoint.

The lifespan handler creates DB tables and starts the APScheduler daily reminder job on
startup, and shuts the scheduler down on exit. Routes: the WhatsApp ``/webhook`` (Meta
Cloud API or legacy Evolution shape), a ``/health`` probe, and a token-guarded
``/admin/run-reminders`` to trigger a scan on demand.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException
from sqlalchemy import text as sql_text
from sqlmodel import Session

from loanbot import __version__
from loanbot.config import get_settings
from loanbot.db import engine, init_db
from loanbot.reminders import run_reminders, today_in_tz
from loanbot.scheduler import create_scheduler
from loanbot.wa import make_wa_client
from loanbot.webhook import router as webhook_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
# Provider URLs include account IDs, and webhook handshakes include the verification
# token in the query string. The application logs event counts and delivery statuses.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
logger = logging.getLogger("loanbot.main")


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
async def health() -> dict[str, object]:
    """Liveness + readiness probe. Returns a structured dict the operator (or an
    uptime check) can act on. ``status`` is ``ok`` only when both probes pass; any
    failure flips it to ``degraded`` and the route still returns 200 so external
    monitors can read the body."""
    settings = get_settings()
    db_ok = True
    wa_ok = True
    try:
        with Session(engine) as session:
            session.execute(sql_text("SELECT 1")).one()
    except Exception as exc:  # noqa: BLE001 - health probe must never raise
        logger.warning("health: db probe failed: %s", type(exc).__name__)
        db_ok = False
    try:
        async with make_wa_client(settings, timeout=5.0) as client:
            wa_ok = await client.is_connected()
    except Exception as exc:  # noqa: BLE001
        logger.warning("health: whatsapp probe failed: %s", type(exc).__name__)
        wa_ok = False
    status = "ok" if (db_ok and wa_ok) else "degraded"
    return {
        "status": status,
        "db": db_ok,
        "wa": wa_ok,
        "provider": settings.whatsapp_provider,
        "version": __version__,
    }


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
