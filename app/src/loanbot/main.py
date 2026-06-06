"""FastAPI application entrypoint.

The lifespan handler runs setup on startup (create DB tables; later: start the reminder
scheduler) and teardown on shutdown. Webhook and admin routes are added in later
milestones.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from loanbot import __version__
from loanbot.db import init_db
from loanbot.webhook import router as webhook_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    init_db()
    # Milestone 6 will start APScheduler here.
    yield
    # Milestone 6 will shut the scheduler down here.


app = FastAPI(title="loanbot", version=__version__, lifespan=lifespan)
app.include_router(webhook_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}
