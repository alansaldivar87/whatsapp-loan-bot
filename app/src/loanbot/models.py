"""Database schema (SQLModel = SQLAlchemy + Pydantic).

Tables:
- Customer / Loan: the core domain.
- ReminderLog: an audit row per reminder sent; its unique constraint is the idempotency
  guard that prevents double-messaging on restarts or manual re-runs.
- Admin: the WhatsApp numbers allowed to operate the bot (DB-backed; env list seeds it).
- ConvState: persists a guided-flow's progress per admin so a half-finished "nuevo"
  survives an app restart.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from enum import StrEnum

from sqlmodel import Field, SQLModel, UniqueConstraint


def _utcnow() -> datetime:
    return datetime.now(UTC)


class LoanStatus(StrEnum):
    ACTIVE = "active"
    PAID = "paid"
    OVERDUE = "overdue"
    CANCELLED = "cancelled"


class ReminderKind(StrEnum):
    PRE_DUE = "pre_due"   # N days before due date
    DUE = "due"           # on the due date
    OVERDUE = "overdue"   # after the due date


class Customer(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str
    phone_e164: str = Field(index=True)
    notes: str | None = None
    created_at: datetime = Field(default_factory=_utcnow)


class Loan(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    customer_id: int = Field(foreign_key="customer.id", index=True)
    principal: float
    currency: str = "MXN"
    due_date: date = Field(index=True)
    status: LoanStatus = Field(default=LoanStatus.ACTIVE, index=True)
    notes: str | None = None
    created_at: datetime = Field(default_factory=_utcnow)


class ReminderLog(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("loan_id", "kind", "sent_on", name="uq_reminder_once_per_day"),
    )

    id: int | None = Field(default=None, primary_key=True)
    loan_id: int = Field(foreign_key="loan.id", index=True)
    kind: ReminderKind
    sent_on: date
    message: str
    created_at: datetime = Field(default_factory=_utcnow)


class Admin(SQLModel, table=True):
    phone_e164: str = Field(primary_key=True)
    name: str | None = None
    created_at: datetime = Field(default_factory=_utcnow)


class ConvState(SQLModel, table=True):
    admin_phone: str = Field(primary_key=True)
    flow: str                       # e.g. "nuevo"
    step: str                       # e.g. "ask_amount"
    draft_json: str = "{}"          # serialized partial input collected so far
    updated_at: datetime = Field(default_factory=_utcnow)
