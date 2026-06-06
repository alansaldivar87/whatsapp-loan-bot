"""FastAPI application entrypoint.

The lifespan handler runs setup on startup (create DB tables; later: start the reminder
scheduler) and teardown on shutdown. Webhook and admin routes are added in later
milestones.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from loanbot import __version__
from loanbot.db import init_db


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    init_db()
    # Milestone 6 will start APScheduler here.
    yield
    # Milestone 6 will shut the scheduler down here.


app = FastAPI(title="loanbot", version=__version__, lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}
