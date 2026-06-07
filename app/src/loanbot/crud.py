"""Database operations (queries + mutations) used by the command engine and scheduler.

Kept separate from commands.py so the conversation logic stays readable and these can be
tested in isolation.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime

from sqlmodel import Session, select

from loanbot.models import ConvState, Customer, Loan, LoanStatus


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
