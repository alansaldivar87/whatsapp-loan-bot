"""Database schema (SQLModel = SQLAlchemy + Pydantic).

Tables:
- Customer / Loan: the core domain. A loan carries simple interest
  (``interest_rate`` % over the principal) and an optional installment plan
  (``installments`` installments every ``frequency``); the amortization schedule is
  derived, never stored (see ``loanbot.amortization``).
- Payment / Arrangement: client-reported events that require super-admin approval
  before they take effect (a payment reduces the balance; an arrangement moves the
  due date). Both keep a PENDING/APPROVED/REJECTED lifecycle for auditability.
- ReminderLog: an audit row per reminder sent; its unique constraint is the idempotency
  guard that prevents double-messaging on restarts or manual re-runs.
- Admin: the WhatsApp numbers allowed to operate the bot (DB-backed; env list seeds it).
- ConvState: persists a guided-flow's progress per phone (admin or client) so a
  half-finished "nuevo" or "pagué" survives an app restart.

Schema changes must stay additive and be mirrored in ``loanbot.migrations`` —
``create_all`` only creates missing tables, it never alters existing ones.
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


class PaymentFrequency(StrEnum):
    UNICO = "unico"          # one single payment on due_date
    SEMANAL = "semanal"      # weekly
    QUINCENAL = "quincenal"  # every 15 days
    MENSUAL = "mensual"      # monthly (same day-of-month, clamped)


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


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
    # Simple interest as a percentage over the principal for the whole term
    # (informal-lending convention: "te presto 1000 al 10%" -> pay back 1100).
    # Renegotiable per loan; existing pre-migration rows keep 0 so a schema
    # upgrade never silently grows anyone's debt.
    interest_rate: float = 0.0
    # Installment plan: total is split into `installments` equal installments spaced by
    # `frequency`, with `due_date` as the FIRST installment's date (and the only one for
    # frequency=unico). The schedule itself is computed, never stored.
    installments: int = 1
    frequency: PaymentFrequency = Field(default=PaymentFrequency.UNICO)
    currency: str = "MXN"
    due_date: date = Field(index=True)
    status: LoanStatus = Field(default=LoanStatus.ACTIVE, index=True)
    notes: str | None = None
    created_at: datetime = Field(default_factory=_utcnow)


class Payment(SQLModel, table=True):
    """A payment reported against a loan. Client- (or admin-)reported; only an
    APPROVED payment reduces the outstanding balance."""

    id: int | None = Field(default=None, primary_key=True)
    loan_id: int = Field(foreign_key="loan.id", index=True)
    amount: float
    status: ApprovalStatus = Field(default=ApprovalStatus.PENDING, index=True)
    reported_by: str                       # E.164 of whoever reported it
    note: str | None = None
    created_at: datetime = Field(default_factory=_utcnow)
    decided_at: datetime | None = None


class Arrangement(SQLModel, table=True):
    """A payment-arrangement request (move the due date). Takes effect only when
    a super admin approves it."""

    id: int | None = Field(default=None, primary_key=True)
    loan_id: int = Field(foreign_key="loan.id", index=True)
    proposed_due_date: date
    note: str | None = None
    status: ApprovalStatus = Field(default=ApprovalStatus.PENDING, index=True)
    reported_by: str                       # E.164 of whoever requested it
    created_at: datetime = Field(default_factory=_utcnow)
    decided_at: datetime | None = None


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
    # Historical column name: the key is any conversation partner's phone (admins
    # AND clients since the client flows landed), not just an admin's.
    admin_phone: str = Field(primary_key=True)
    flow: str                       # e.g. "nuevo", "pague", "arreglo"
    step: str                       # e.g. "ask_amount"
    draft_json: str = "{}"          # serialized partial input collected so far
    updated_at: datetime = Field(default_factory=_utcnow)
