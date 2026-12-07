"""The daily reminder schedule.

The cron job is defined *in code* and re-registered on every startup (``replace_existing``),
so it can never be "lost" the way a dynamically-added job in a persistent store could. It
fires once a day at ``settings.send_hour`` in the configured timezone and runs the same
``run_reminders`` used by the manual ``/admin/run-reminders`` endpoint.
"""

from __future__ import annotations

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlmodel import Session

from loanbot.config import Settings
from loanbot.db import engine
from loanbot.reminders import run_reminders, today_in_tz

logger = logging.getLogger("loanbot.scheduler")


def create_scheduler(settings: Settings) -> AsyncIOScheduler:
    """Build (but don't start) the scheduler with the daily reminder job registered."""
    scheduler = AsyncIOScheduler(timezone=settings.timezone)

    async def _daily_job() -> None:
        with Session(engine) as session:
            await run_reminders(session, settings, today_in_tz(settings))

    scheduler.add_job(
        _daily_job,
        CronTrigger(hour=settings.send_hour, minute=0, timezone=settings.timezone),
        id="daily_reminders",
        replace_existing=True,
        misfire_grace_time=3600,  # if the app was down at send time, still fire within 1h
    )
    logger.info(
        "scheduled daily reminders at %02d:00 %s", settings.send_hour, settings.timezone
    )
    return scheduler
