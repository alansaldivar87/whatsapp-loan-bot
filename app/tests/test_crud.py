"""CRUD idempotency backstops — the unique constraint on ReminderLog must catch the
race between two concurrent runs (manual /admin/run-reminders + the scheduler)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from loanbot import crud
from loanbot.models import ReminderKind, ReminderLog

TODAY = date(2026, 6, 6)
CUST = "+525598765432"


@pytest.fixture
def session() -> Iterator[Session]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


def _loan_with_customer(session: Session) -> int:
    cust = crud.get_or_create_customer(session, "Juan", CUST)
    assert cust.id is not None
    loan = crud.create_loan(session, cust.id, 500.0, TODAY)
    assert loan.id is not None
    return loan.id


def test_record_reminder_winner_returns_true(session: Session) -> None:
    loan_id = _loan_with_customer(session)
    assert crud.record_reminder(session, loan_id, ReminderKind.DUE, TODAY, "first") is True
    rows = session.exec(
        ReminderLog.__table__.select().where(ReminderLog.loan_id == loan_id)  # type: ignore[arg-type]
    ).all()
    assert len(rows) == 1
    assert rows[0].message == "first"


def test_record_reminder_race_returns_false(session: Session) -> None:
    """If a concurrent run already inserted the audit row, the second call must hit the
    unique-constraint and return False (not crash) so the caller doesn't double-count."""
    loan_id = _loan_with_customer(session)
    assert crud.record_reminder(session, loan_id, ReminderKind.DUE, TODAY, "winner") is True
    assert crud.record_reminder(session, loan_id, ReminderKind.DUE, TODAY, "loser") is False

    # The original (winner's) message is preserved — the loser didn't overwrite it.
    rows = session.exec(
        ReminderLog.__table__.select().where(ReminderLog.loan_id == loan_id)  # type: ignore[arg-type]
    ).all()
    assert len(rows) == 1
    assert rows[0].message == "winner"


def test_record_reminder_allows_different_kinds_same_day(session: Session) -> None:
    """A pre-due and a due on the same loan same day must both be insertable (different kinds)."""
    loan_id = _loan_with_customer(session)
    assert crud.record_reminder(session, loan_id, ReminderKind.DUE, TODAY, "due") is True
    assert crud.record_reminder(session, loan_id, ReminderKind.PRE_DUE, TODAY, "pre") is True
