"""Scheduler tests: trigger config and misfire behavior."""

from __future__ import annotations

from apscheduler.triggers.cron import CronTrigger

from loanbot.config import Settings
from loanbot.scheduler import create_scheduler


def test_scheduler_registers_daily_job() -> None:
    """create_scheduler must register a job with id 'daily_reminders' on a CronTrigger."""
    s = Settings(send_hour=9, timezone="America/Mexico_City")
    scheduler = create_scheduler(s)
    job = scheduler.get_job("daily_reminders")
    assert job is not None
    assert job.id == "daily_reminders"
    assert isinstance(job.trigger, CronTrigger)


def test_scheduler_trigger_uses_settings_hour() -> None:
    """The trigger's hour field must match settings.send_hour, not a hard-coded 9."""
    s = Settings(send_hour=14, timezone="UTC")
    scheduler = create_scheduler(s)
    job = scheduler.get_job("daily_reminders")
    assert job is not None
    # CronTrigger serializes the configured hour. Settings.send_hour=14 must show up.
    assert "14" in str(job.trigger)
    # The default send_hour=9 must NOT show up when we set 14.
    assert "hour='9'" not in str(job.trigger)


def test_scheduler_misfire_grace_is_one_hour() -> None:
    """misfire_grace_time must be 3600s so a brief outage doesn't drop the daily run."""
    s = Settings()
    scheduler = create_scheduler(s)
    job = scheduler.get_job("daily_reminders")
    assert job is not None
    assert job.misfire_grace_time == 3600

