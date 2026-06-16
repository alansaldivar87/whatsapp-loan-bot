"""Database operations (queries + mutations) used by the command engine and scheduler.

Kept separate from commands.py so the conversation logic stays readable and these can be
tested in isolation.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from loanbot.models import (
    ConvState,
    Customer,
    Loan,
    LoanStatus,
    ReminderKind,
    ReminderLog,
)


# --- Customers ---
def get_or_create_customer(session: Session, name: str, phone_e164: str) -> Customer:
    """Reuse an existing customer with the same phone, else create one."""
    existing = session.exec(
        select(Customer).where(Customer.phone_e164 == phone_e164)
    ).first()
    if existing:
        return existing
    customer = Customer(name=name, phone_e164=phone_e164)
    session.add(customer)
    session.commit()
    session.refresh(customer)
    return customer


# --- Loans ---
def create_loan(
    session: Session, customer_id: int, principal: float, due: date
) -> Loan:
    loan = Loan(customer_id=customer_id, principal=principal, due_date=due)
    session.add(loan)
    session.commit()
    session.refresh(loan)
    return loan


def list_active_loans(session: Session) -> list[tuple[Loan, Customer]]:
    """Active + overdue loans (anything still owed), oldest due date first."""
    rows = session.exec(
        select(Loan, Customer)
        .join(Customer, Customer.id == Loan.customer_id)  # type: ignore[arg-type]
        .where(Loan.status.in_([LoanStatus.ACTIVE, LoanStatus.OVERDUE]))  # type: ignore[attr-defined]
        .order_by(Loan.due_date)  # type: ignore[arg-type]
    ).all()
    return list(rows)


def find_active_loans_by_ref(
    session: Session, ref: str
) -> list[tuple[Loan, Customer]]:
    """Match an active loan by exact loan id (if ref is a number) or name substring."""
    ref = ref.strip()
    if ref.lstrip("#").isdigit():
        loan_id = int(ref.lstrip("#"))
        return [
            (loan, cust)
            for loan, cust in list_active_loans(session)
            if loan.id == loan_id
        ]
    needle = ref.casefold()
    return [
        (loan, cust)
        for loan, cust in list_active_loans(session)
        if needle in cust.name.casefold()
    ]


def set_loan_status(session: Session, loan_id: int, status: LoanStatus) -> None:
    loan = session.get(Loan, loan_id)
    if loan is not None:
        loan.status = status
        session.add(loan)
        session.commit()


# --- Reminders (daily scan + idempotency) ---
def reminder_already_sent(
    session: Session, loan_id: int, kind: ReminderKind, on: date
) -> bool:
    """True if a reminder of this kind was already logged for this loan on this date."""
    row = session.exec(
        select(ReminderLog).where(
            ReminderLog.loan_id == loan_id,
            ReminderLog.kind == kind,
            ReminderLog.sent_on == on,
        )
    ).first()
    return row is not None


def last_reminder_on(
    session: Session, loan_id: int, kind: ReminderKind
) -> date | None:
    """Most recent date a reminder of this kind was sent for this loan (for N-day spacing)."""
    row = session.exec(
        select(ReminderLog)
        .where(ReminderLog.loan_id == loan_id, ReminderLog.kind == kind)
        .order_by(ReminderLog.sent_on.desc())  # type: ignore[attr-defined]
    ).first()
    return row.sent_on if row is not None else None


def record_reminder(
    session: Session, loan_id: int, kind: ReminderKind, on: date, message: str
) -> bool:
    """Write the audit row. The (loan, kind, sent_on) unique constraint is the final
    idempotency backstop even if a concurrent run slips past the pre-send check.

    Returns True if the row was newly inserted. Returns False if a concurrent run
    already inserted it (unique-constraint race): the message was sent, but the
    caller should NOT double-count it as a fresh send in its summary.
    """
    log = ReminderLog(loan_id=loan_id, kind=kind, sent_on=on, message=message)
    session.add(log)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        return False
    return True


def delete_reminder(
    session: Session, loan_id: int, kind: ReminderKind, on: date
) -> None:
    """Remove an audit row that was claimed before a send which then failed, so the
    reminder is retried on the next run instead of being silently marked delivered.
    Used by run_reminders' claim-before-send path; a no-op if the row is already gone."""
    row = session.exec(
        select(ReminderLog).where(
            ReminderLog.loan_id == loan_id,
            ReminderLog.kind == kind,
            ReminderLog.sent_on == on,
        )
    ).first()
    if row is not None:
        session.delete(row)
        session.commit()


def flip_overdue(session: Session, today: date) -> int:
    """Move past-due ACTIVE loans to OVERDUE so status reflects reality. Returns count."""
    rows = session.exec(
        select(Loan).where(
            Loan.status == LoanStatus.ACTIVE,
            Loan.due_date < today,
        )
    ).all()
    for loan in rows:
        loan.status = LoanStatus.OVERDUE
        session.add(loan)
    if rows:
        session.commit()
    return len(rows)


# --- Conversation state (guided flows) ---
def get_state(session: Session, admin_phone: str) -> ConvState | None:
    return session.get(ConvState, admin_phone)


def set_state(
    session: Session, admin_phone: str, flow: str, step: str, draft: dict[str, object]
) -> None:
    state = session.get(ConvState, admin_phone)
    if state is None:
        state = ConvState(admin_phone=admin_phone, flow=flow, step=step)
    state.flow = flow
    state.step = step
    state.draft_json = json.dumps(draft)
    state.updated_at = datetime.now(UTC)
    session.add(state)
    session.commit()


def clear_state(session: Session, admin_phone: str) -> None:
    state = session.get(ConvState, admin_phone)
    if state is not None:
        session.delete(state)
        session.commit()


def load_draft(state: ConvState) -> dict[str, object]:
    try:
        data = json.loads(state.draft_json)
        return data if isinstance(data, dict) else {}
    except (ValueError, TypeError):
        return {}
