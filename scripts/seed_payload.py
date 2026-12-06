#!/usr/bin/env python3
"""Manage tagged demonstration records inside the app container.

The portfolio uses fictional North American 555-01xx numbers. The separate
self-preview uses the first explicitly configured admin phone. Both operations
keep their historical database markers so a newer tool can clean up older demos.
"""

from __future__ import annotations

import sys
from datetime import UTC, date, datetime, time, timedelta

from loanbot import crud
from loanbot.amortization import loan_schedule
from loanbot.config import get_settings
from loanbot.db import engine
from loanbot.models import (
    ApprovalStatus,
    Arrangement,
    ConvState,
    Customer,
    Loan,
    LoanStatus,
    Payment,
    PaymentFrequency,
    ReminderLog,
)
from loanbot.phones import to_e164
from loanbot.reminders import plan_reminders, today_in_tz
from sqlmodel import Session, col, select

DEMO_MARKER = "SEED_DEMO"
SELF_MARKER = "PRUEBA_ADMIN"

# 202-555-0110 through 202-555-0114 fall in the reserved fictional-number block.
DEMO_PHONES = tuple(f"+120255501{n:02d}" for n in range(10, 15))
FREQUENCIES = {
    PaymentFrequency.UNICO: "single payment",
    PaymentFrequency.SEMANAL: "weekly",
    PaymentFrequency.QUINCENAL: "every 15 days",
    PaymentFrequency.MENSUAL: "monthly",
}


def _customers(session: Session, marker: str) -> list[Customer]:
    return list(session.exec(
        select(Customer).where(Customer.notes == marker).order_by(col(Customer.id))
    ).all())


def _loans(session: Session, marker: str) -> list[Loan]:
    return list(session.exec(
        select(Loan).where(Loan.notes == marker).order_by(col(Loan.id))
    ).all())


def _new_loan(
    session: Session, name: str, phone: str, marker: str, principal: float, due: date,
    *, rate: float, installments: int = 1, frequency: PaymentFrequency = PaymentFrequency.UNICO,
    status: LoanStatus = LoanStatus.ACTIVE,
) -> Loan:
    customer = Customer(name=name, phone_e164=phone, notes=marker)
    session.add(customer)
    session.flush()
    assert customer.id is not None
    loan = Loan(
        customer_id=customer.id, principal=principal, due_date=due, notes=marker,
        interest_rate=rate, installments=installments, frequency=frequency, status=status,
    )
    session.add(loan)
    session.flush()
    return loan


def _finish_seed(session: Session, loans: list[Loan], today: date) -> None:
    """Claim today's demo reminders in the same transaction as their new loans."""
    ids = {loan.id for loan in loans}
    count = 0
    for reminder in plan_reminders(session, get_settings(), today):
        if reminder.loan_id in ids:
            session.add(ReminderLog(
                loan_id=reminder.loan_id, kind=reminder.kind, sent_on=today, message=reminder.text,
            ))
            count += 1
    session.commit()
    print(f"Created {len(loans)} demo loan(s). Suppressed {count} reminder(s) for today.")


def seed(session: Session) -> int:
    if _customers(session, DEMO_MARKER) or _loans(session, DEMO_MARKER):
        print("Demo records already exist. Run 'clean' before seeding again.")
        return 2
    if any(crud.find_customer_by_phone(session, phone) is not None for phone in DEMO_PHONES):
        print("A demo number already belongs to a customer. The seed was canceled.")
        return 2

    settings = get_settings()
    today = today_in_tz(settings)
    rate = settings.default_interest_rate
    planned = _new_loan(
        session, "Demo Installments", DEMO_PHONES[0], DEMO_MARKER, 6000, today + timedelta(days=3),
        rate=rate, installments=4, frequency=PaymentFrequency.QUINCENAL,
    )
    overdue = _new_loan(
        session, "Demo Overdue", DEMO_PHONES[1], DEMO_MARKER, 2500, today - timedelta(days=12),
        rate=rate, status=LoanStatus.OVERDUE,
    )
    assert overdue.id is not None
    session.add(Arrangement(
        loan_id=overdue.id, proposed_due_date=today + timedelta(days=7),
        reported_by=DEMO_PHONES[1], note="Demo request for one more week",
    ))
    partial = _new_loan(
        session, "Demo Partial Payment", DEMO_PHONES[2], DEMO_MARKER, 4000,
        today + timedelta(days=10), rate=rate, installments=3, frequency=PaymentFrequency.MENSUAL,
    )
    assert partial.id is not None
    decided_at = datetime.combine(today, time.min, UTC)
    session.add(Payment(
        loan_id=partial.id, amount=loan_schedule(partial)[0].amount, reported_by=DEMO_PHONES[2],
        status=ApprovalStatus.APPROVED, decided_at=decided_at, note="Demo first installment",
    ))
    pending = _new_loan(
        session, "Demo Pending Payment", DEMO_PHONES[3], DEMO_MARKER, 1800,
        today + timedelta(days=5), rate=0,
    )
    assert pending.id is not None
    session.add(Payment(
        loan_id=pending.id, amount=1800, reported_by=DEMO_PHONES[3], note="Demo payment report",
    ))
    closed = _new_loan(
        session, "Demo Paid in Full", DEMO_PHONES[4], DEMO_MARKER, 900, today - timedelta(days=20),
        rate=0, status=LoanStatus.PAID,
    )
    assert closed.id is not None
    session.add(Payment(
        loan_id=closed.id, amount=900, reported_by=DEMO_PHONES[4], status=ApprovalStatus.APPROVED,
        decided_at=decided_at, note="Demo final payment",
    ))
    _finish_seed(session, [planned, overdue, partial, pending, closed], today)
    return 0


def seed_self(session: Session) -> int:
    if _customers(session, SELF_MARKER) or _loans(session, SELF_MARKER):
        print("The admin preview already exists. Run 'clean-self' to remove it.")
        return 2
    settings = get_settings()
    if not settings.admin_phones:
        print("Set ADMIN_PHONES to choose the admin for borrower preview.")
        return 1
    phone = to_e164(settings.admin_phones[0], settings.default_country)
    if phone is None:
        print("The first ADMIN_PHONES entry is not a valid phone number.")
        return 1
    if crud.find_customer_by_phone(session, phone) is not None:
        print("The admin already has a customer record. The preview was canceled.")
        return 2

    today = today_in_tz(settings)
    loan = _new_loan(
        session, "Demo Admin Preview", phone, SELF_MARKER, 3000, today + timedelta(days=5),
        rate=settings.default_interest_rate, installments=3, frequency=PaymentFrequency.QUINCENAL,
    )
    _finish_seed(session, [loan], today)
    first = loan_schedule(loan)[0]
    print(f"Loan #{loan.id}, 3 payments every 15 days. First payment: ${first.amount:,.2f} "
          f"MXN on {first.due}.")
    print("Use 'preview' to open the borrower menu and 'exit' to return to the lender menu.")
    return 0


def _summary(session: Session, marker: str, title: str) -> None:
    customers = _customers(session, marker)
    loans = _loans(session, marker)
    ids = [loan.id for loan in loans if loan.id is not None]
    payments = session.exec(
        select(Payment).where(col(Payment.loan_id).in_(ids)).order_by(col(Payment.id))
    ).all()
    arrangements = session.exec(
        select(Arrangement).where(col(Arrangement.loan_id).in_(ids)).order_by(col(Arrangement.id))
    ).all()
    reminders = session.exec(select(ReminderLog.id).where(col(ReminderLog.loan_id).in_(ids))).all()
    print(f"{title}: {len(customers)} customers, {len(loans)} loans, {len(payments)} payments, "
          f"{len(arrangements)} arrangements, {len(reminders)} reminders.")
    for loan in loans:
        print(f"  Loan #{loan.id}, ${loan.principal:,.2f} MXN, {loan.installments} payment(s), "
              f"{FREQUENCIES[loan.frequency]}, due {loan.due_date}, {loan.status.value}.")
    for payment in payments:
        print(f"  Payment p{payment.id} on loan #{payment.loan_id}, ${payment.amount:,.2f} MXN, "
              f"{payment.status.value}.")
    for change in arrangements:
        print(f"  Arrangement a{change.id} on loan #{change.loan_id}, proposed "
              f"{change.proposed_due_date}, {change.status.value}.")


def status(session: Session) -> int:
    _summary(session, DEMO_MARKER, "Demo portfolio")
    _summary(session, SELF_MARKER, "Admin borrower preview")
    return 0


def clean(session: Session, marker: str) -> int:
    customers = _customers(session, marker)
    loans = _loans(session, marker)
    ids = [loan.id for loan in loans if loan.id is not None]
    # Explicit flushes respect foreign-key order on Postgres.
    for model in (Payment, Arrangement, ReminderLog):
        for dependent in session.exec(select(model).where(col(model.loan_id).in_(ids))).all():
            session.delete(dependent)
    session.flush()
    for loan in loans:
        session.delete(loan)
    session.flush()
    retained = 0
    for customer in customers:
        other = session.exec(select(Loan.id).where(Loan.customer_id == customer.id)).first()
        if other is not None:
            customer.notes = None
            session.add(customer)
            retained += 1
        else:
            state = session.get(ConvState, customer.phone_e164)
            if state is not None:
                session.delete(state)
            session.delete(customer)
    session.commit()
    print(f"Removed {len(loans)} tagged loan(s) and {len(customers) - retained} demo customer(s).")
    if retained:
        print(f"Preserved {retained} customer(s) with untagged loans.")
    return 0


def main() -> int:
    action = sys.argv[1] if len(sys.argv) > 1 else "status"
    aliases = {"sembrar": "seed", "yo": "self", "estado": "status",
               "limpiar": "clean", "limpiar-yo": "clean-self"}
    action = aliases.get(action, action)
    with Session(engine) as session:
        if action in {"clean", "clean-self"}:
            return clean(session, SELF_MARKER if action == "clean-self" else DEMO_MARKER)
        command = {"seed": seed, "self": seed_self, "status": status}.get(action)
        if command is None:
            print("Choose seed, self, status, clean, or clean-self.")
            return 1
        return command(session)


if __name__ == "__main__":
    sys.exit(main())
