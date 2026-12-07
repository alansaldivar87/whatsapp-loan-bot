"""The daily reminder engine.

Split into a *pure* planner and an *effectful* runner, mirroring the command engine:

- ``plan_reminders`` reads the DB and returns exactly which messages are due today,
  honoring idempotency (no kind twice per day) and overdue spacing (every N days). No
  network, no writes — so it is fully unit-testable.
- ``run_reminders`` performs the side effects: flips past-due loans to OVERDUE, sends each
  planned message via the configured WhatsApp provider (throttled), and writes a
  ReminderLog row only on success so a failed send retries next run.

Selection rules (relative to ``today``):
- ``pre_due``  : due in exactly ``settings.pre_due_days`` days
- ``due``      : due today
- ``overdue``  : past due, re-sent every ``settings.overdue_every_days`` days
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlmodel import Session

from loanbot import crud
from loanbot.amortization import loan_next_payment
from loanbot.commands import Outgoing
from loanbot.config import Settings
from loanbot.messages import Messages
from loanbot.models import ReminderKind
from loanbot.wa import make_wa_client, send_outgoing

logger = logging.getLogger("loanbot.reminders")


@dataclass(frozen=True)
class PlannedReminder:
    loan_id: int
    customer_name: str
    customer_phone: str
    kind: ReminderKind
    text: str
    # Approved-template name + body params so the send works outside the 24h window
    # (Meta kills free-form re-engagement with error 131047). Non-Meta providers
    # ignore these and send `text`.
    template: str
    template_params: tuple[str, ...]


def today_in_tz(settings: Settings) -> date:
    """The current calendar date in the configured timezone (Mexico City by default)."""
    return datetime.now(ZoneInfo(settings.timezone)).date()


def _message_for(
    messages: Messages, kind: ReminderKind, name: str, amount: float, due: date, today: date
) -> str:
    if kind is ReminderKind.PRE_DUE:
        return messages.reminder_pre_due(name, amount, due, (due - today).days)
    if kind is ReminderKind.DUE:
        return messages.reminder_due(name, amount, due)
    return messages.reminder_overdue(name, amount, due)


def _template_for(kind: ReminderKind, settings: Settings) -> str:
    if kind is ReminderKind.PRE_DUE:
        return settings.meta_template_pre_due
    if kind is ReminderKind.DUE:
        return settings.meta_template_due
    return settings.meta_template_overdue


def plan_reminders(
    session: Session, settings: Settings, today: date
) -> list[PlannedReminder]:
    """Decide which reminders to send today. Pure read — no sends, no writes."""
    messages = settings.messages
    planned: list[PlannedReminder] = []
    for loan, cust in crud.list_active_loans(session):
        assert loan.id is not None
        # What they owe NEXT — the first installment their approved payments haven't covered.
        # Using loan.due_date here would chase a borrower who already paid installment 1, and
        # would never remind them about installments 2..N.
        nxt = loan_next_payment(loan, crud.approved_paid_total(session, loan.id))
        if nxt is None:
            continue  # fully covered; the approval path marks it PAID
        delta = (nxt.due - today).days

        kind: ReminderKind | None = None
        if delta == settings.pre_due_days:
            kind = ReminderKind.PRE_DUE
        elif delta == 0:
            kind = ReminderKind.DUE
        elif delta < 0:
            kind = ReminderKind.OVERDUE
        if kind is None:
            continue

        # idempotency: never the same kind twice in one day (covers manual re-runs)
        if crud.reminder_already_sent(session, loan.id, kind, today):
            continue

        # overdue: re-send only every N days, not daily
        if kind is ReminderKind.OVERDUE:
            last = crud.last_reminder_on(session, loan.id, ReminderKind.OVERDUE)
            if last is not None and (today - last).days < settings.overdue_every_days:
                continue

        planned.append(
            PlannedReminder(
                loan_id=loan.id,
                customer_name=cust.name,
                customer_phone=cust.phone_e164,
                kind=kind,
                text=_message_for(messages, kind, cust.name, nxt.amount, nxt.due, today),
                template=_template_for(kind, settings),
                template_params=(
                    cust.name, messages.fmt_money(nxt.amount), messages.fmt_date(nxt.due)
                ),
            )
        )
    return planned


# Serialize reminder runs within this process so the daily scheduler and a manual
# /admin/run-reminders can't interleave. The DB unique constraint on
# (loan_id, kind, sent_on) is the real cross-process backstop (see claim-before-send
# below); this lock just avoids the wasted work and interleaved logs of two runs racing
# in the same event loop. One uvicorn worker => one event loop => this is sufficient.
_run_lock = asyncio.Lock()


async def run_reminders(
    session: Session, settings: Settings, today: date
) -> dict[str, int]:
    """Send today's due reminders. Returns a summary count dict."""
    async with _run_lock:
        return await _run_reminders_locked(session, settings, today)


async def _run_reminders_locked(
    session: Session, settings: Settings, today: date
) -> dict[str, int]:
    flipped = crud.flip_overdue(session, today)
    planned = plan_reminders(session, settings, today)

    sent = 0
    failed = 0
    attempts = 0  # actual send attempts, for throttle spacing (skips don't count)
    async with make_wa_client(settings) as client:
        for p in planned:
            # Claim the audit row BEFORE sending. The (loan, kind, sent_on) unique
            # constraint means at most one run can claim a given reminder; if a
            # concurrent run already claimed it, record_reminder returns False and we
            # skip — never sending the same reminder twice. This closes the double-send
            # race that existed when the send happened before the row was written.
            if not crud.record_reminder(session, p.loan_id, p.kind, today, p.text):
                continue
            if attempts > 0:
                await client.throttle_delay()  # space out bulk sends
            attempts += 1
            out = Outgoing(
                to=p.customer_phone, text=p.text,
                template=p.template, template_params=p.template_params,
            )
            if await send_outgoing(client, out):
                sent += 1
            else:
                # Send failed: release the claim so the next run retries it.
                crud.delete_reminder(session, p.loan_id, p.kind, today)
                failed += 1

    logger.info(
        "reminder run: flipped_overdue=%d planned=%d sent=%d failed=%d",
        flipped, len(planned), sent, failed,
    )
    return {"flipped": flipped, "planned": len(planned), "sent": sent, "failed": failed}
