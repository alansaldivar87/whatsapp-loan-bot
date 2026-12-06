"""Interest, amortization, overdue portfolios,
client self-service flows (saldo/tabla/pagué/arreglo) and super-admin approval.

Same zero-connection strategy as test_commands.py: drive ``handle_message``
against an in-memory DB and assert on the returned Outgoing list.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from loanbot import crud
from loanbot.amortization import add_months, render_table, schedule, total_with_interest
from loanbot.commands import Outgoing, handle_message
from loanbot.config import Settings
from loanbot.messages import SPANISH as M
from loanbot.messages import Language
from loanbot.models import ApprovalStatus, Loan, LoanStatus, PaymentFrequency
from loanbot.schema import InboundMessage

ADMIN = "+12025550100"   # regular admin (cannot approve when a super admin is set)
SUPER = "+12025550103"   # super admin (approves client requests)
CUST = "+12025550101"
FUTURE = "15/08/2099"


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


@pytest.fixture
def settings() -> Settings:
    return Settings(
        bot_language="es_MX",
        admin_phones=[ADMIN],
        super_admin_phones=[SUPER],
        timezone="America/Mexico_City",
        default_country="MX",
        pre_due_days=3,
        default_interest_rate=10.0,
    )


def _msg(text: str, sender: str) -> InboundMessage:
    return InboundMessage(
        instance="loanbot",
        sender_jid=f"{sender.lstrip('+')}@s.whatsapp.net",
        sender_e164=sender,
        push_name="Someone",
        text=text,
        from_me=False,
    )


def _send(
    session: Session, settings: Settings, text: str, sender: str = ADMIN
) -> list[Outgoing]:
    return handle_message(session, settings, _msg(text, sender))


def _reply(
    session: Session, settings: Settings, text: str, sender: str = ADMIN
) -> str:
    out = _send(session, settings, text, sender)
    assert len(out) == 1, f"expected exactly 1 reply, got {len(out)}: {out}"
    return out[0].text


def _register(
    session: Session, settings: Settings, name: str, phone: str,
    amount: str = "500", interest: str = "0", installments: str = "ok",
    frequency: str | None = None, due: str = FUTURE,
) -> list[Outgoing]:
    """Drive the new-loan flow; returns the final [ack, instant reminder] pair."""
    _reply(session, settings, "nuevo")
    _reply(session, settings, name)
    _reply(session, settings, phone)
    _reply(session, settings, amount)
    _reply(session, settings, interest)
    _reply(session, settings, installments)
    if frequency is not None:
        _reply(session, settings, frequency)
    _reply(session, settings, due)
    out = _send(session, settings, "sí")
    assert len(out) == 2
    return out


# ------------------------------------------------------------------ amortization math
def test_total_with_interest_simple() -> None:
    assert total_with_interest(1000, 10) == 1100.0
    assert total_with_interest(500, 0) == 500.0


def test_schedule_cents_add_up_exactly() -> None:
    rows = schedule(1000, 10, 3, PaymentFrequency.SEMANAL, date(2099, 1, 1))
    # 110000 cents / 3 = 36666 + remainder 2 absorbed by the last installment
    assert [r.amount for r in rows] == [366.66, 366.66, 366.68]
    assert rows[-1].balance_after == 0.0
    assert round(sum(r.amount for r in rows), 2) == 1100.0


def test_schedule_dates_by_frequency() -> None:
    first = date(2099, 1, 1)
    weekly = schedule(300, 0, 3, PaymentFrequency.SEMANAL, first)
    assert [r.due for r in weekly] == [
        date(2099, 1, 1), date(2099, 1, 8), date(2099, 1, 15)]
    biweekly = schedule(300, 0, 3, PaymentFrequency.QUINCENAL, first)
    assert [r.due for r in biweekly] == [
        date(2099, 1, 1), date(2099, 1, 16), date(2099, 1, 31)]
    monthly = schedule(300, 0, 3, PaymentFrequency.MENSUAL, date(2099, 1, 31))
    # month-end clamp: Jan 31 -> Feb 28 -> Mar 31
    assert [r.due for r in monthly] == [
        date(2099, 1, 31), date(2099, 2, 28), date(2099, 3, 31)]


def test_add_months_clamps_to_month_end() -> None:
    assert add_months(date(2028, 1, 31), 1) == date(2028, 2, 29)  # leap year
    assert add_months(date(2027, 1, 31), 1) == date(2027, 2, 28)
    assert add_months(date(2027, 12, 15), 2) == date(2028, 2, 15)


def test_render_table_shape() -> None:
    rows = schedule(1000, 10, 2, PaymentFrequency.MENSUAL, date(2099, 8, 5))
    table = render_table(rows, M)
    lines = table.splitlines()
    assert lines[0].split() == ["#", "Fecha", "Cuota", "Saldo"]
    assert len(lines) == 3
    assert "05/08/99" in lines[1] and "$550.00" in lines[1]
    assert "$0.00" in lines[2]


# ------------------------------------------------------------ nuevo with interest/installments
def test_nuevo_default_interest_via_ok(session: Session, settings: Settings) -> None:
    _reply(session, settings, "nuevo")
    _reply(session, settings, "Demo")
    _reply(session, settings, CUST)
    _reply(session, settings, "500")
    assert _reply(session, settings, "ok") == M["ASK_INSTALLMENTS"]  # 10% default
    _reply(session, settings, "ok")
    confirm = _reply(session, settings, FUTURE)
    assert "$550 MXN" in confirm  # 500 + 10%
    _send(session, settings, "sí")
    loan = session.get(Loan, 1)
    assert loan is not None and loan.interest_rate == 10.0


def test_nuevo_with_installments_and_frequency(
    session: Session, settings: Settings
) -> None:
    _reply(session, settings, "nuevo")
    _reply(session, settings, "Sample")
    _reply(session, settings, CUST)
    _reply(session, settings, "1000")
    _reply(session, settings, "ok")           # 10% -> total 1100
    assert _reply(session, settings, "4") == M["ASK_FREQUENCY"]
    _reply(session, settings, "semanal")
    confirm = _reply(session, settings, FUTURE)
    assert "4 pagos de $275 MXN" in confirm
    _send(session, settings, "sí")
    loan = session.get(Loan, 1)
    assert loan is not None
    assert loan.installments == 4
    assert loan.frequency is PaymentFrequency.SEMANAL

    # lender schedule
    tabla = _reply(session, settings, "tabla 1")
    assert "Plan de pagos de Sample" in tabla
    assert "$1,100 MXN" in tabla
    # 4 installments of $275 plus row 3's remaining balance, which is also $275.00
    assert tabla.count("$275.00") == 5
    assert "$0.00" in tabla  # last row fully amortizes


def test_interes_command_renegotiates(session: Session, settings: Settings) -> None:
    _register(session, settings, "Demo", CUST)  # 0% -> total 500
    confirm = _reply(session, settings, "interes 1 5")
    assert "5%" in confirm and "$525 MXN" in confirm
    done = _reply(session, settings, "sí")
    assert done == M.interest_done("Demo", 5.0, 525.0)
    loan = session.get(Loan, 1)
    assert loan is not None and loan.interest_rate == 5.0


def test_interes_usage_and_validation(session: Session, settings: Settings) -> None:
    _register(session, settings, "Demo", CUST)
    assert _reply(session, settings, "interes") == M["USAGE_INTERES"]
    assert _reply(session, settings, "interes 1 200") == M["BAD_INTEREST_CMD"]


# ------------------------------------------------------------------- client routing
def test_stranger_still_brushed_off(session: Session, settings: Settings) -> None:
    assert _reply(session, settings, "hola", sender="+12025550199") == M["NON_ADMIN"]


def test_customer_gets_personalized_menu(session: Session, settings: Settings) -> None:
    _register(session, settings, "Demo", CUST)
    menu = _reply(session, settings, "hola", sender=CUST)
    assert "Demo" in menu and "$500 MXN" in menu
    assert "pagué" in menu and "arreglo" in menu


def test_customer_with_no_open_loans(session: Session, settings: Settings) -> None:
    _register(session, settings, "Demo", CUST)
    _reply(session, settings, "pagado 1")
    _reply(session, settings, "sí")  # loan now PAID
    assert _reply(session, settings, "hola", sender=CUST) == M.client_no_loans("Demo")


def test_client_saldo_and_tabla(session: Session, settings: Settings) -> None:
    _register(session, settings, "Demo", CUST, amount="1000", interest="10")
    saldo = _reply(session, settings, "saldo", sender=CUST)
    assert "$1,100 MXN" in saldo
    tabla = _reply(session, settings, "tabla", sender=CUST)
    assert "Plan de pagos" in tabla and "```" in tabla


# ------------------------------------------------------- pagué -> approval round-trip
def test_payment_report_and_approval_roundtrip(
    session: Session, settings: Settings
) -> None:
    _register(session, settings, "Demo", CUST)  # total 500

    assert _reply(session, settings, "ya pagué", sender=CUST) == M["ASK_PAYMENT_AMOUNT"]
    assert _reply(session, settings, "300", sender=CUST) == M.confirm_payment_report(300)
    out = _send(session, settings, "sí", sender=CUST)
    # ack to the client + notification to the SUPER admin (not the regular admin)
    assert len(out) == 2
    assert out[0].to == CUST and out[0].text == M.payment_reported_client(300)
    assert out[1].to == SUPER and "p1" in out[1].text

    # money does NOT move yet
    assert crud.approved_paid_total(session, 1) == 0.0
    saldo = _reply(session, settings, "saldo", sender=CUST)
    assert "Pagos por confirmar: $300 MXN" in saldo

    # a regular admin cannot approve while a super admin is configured
    assert _reply(session, settings, "aprobar p1", sender=ADMIN) == M["ONLY_SUPER_ADMIN"]

    out = _send(session, settings, "aprobar p1", sender=SUPER)
    assert len(out) == 2
    assert out[0].to == SUPER
    assert out[1].to == CUST and out[1].text == M.payment_approved_client(300, 200.0)
    assert crud.approved_paid_total(session, 1) == 300.0

    # idempotency: deciding the same request again is a no-op
    assert _reply(session, settings, "aprobar p1", sender=SUPER) == M.request_not_found("p1")


def test_full_payment_pays_off_loan(session: Session, settings: Settings) -> None:
    _register(session, settings, "Demo", CUST)  # total 500
    _reply(session, settings, "pagué", sender=CUST)
    _reply(session, settings, "500", sender=CUST)
    _send(session, settings, "sí", sender=CUST)
    out = _send(session, settings, "aprobar p1", sender=SUPER)
    assert out[1].text == M.payment_paid_off_client(500)
    loan = session.get(Loan, 1)
    assert loan is not None and loan.status is LoanStatus.PAID


def test_payment_rejection_notifies_client(
    session: Session, settings: Settings
) -> None:
    _register(session, settings, "Demo", CUST)
    _reply(session, settings, "pagué", sender=CUST)
    _reply(session, settings, "300", sender=CUST)
    _send(session, settings, "sí", sender=CUST)
    out = _send(session, settings, "rechazar p1", sender=SUPER)
    assert out[1].to == CUST and out[1].text == M.payment_rejected_client(300)
    assert crud.approved_paid_total(session, 1) == 0.0
    payment = crud.get_payment(session, 1)
    assert payment is not None and payment.status is ApprovalStatus.REJECTED


# ------------------------------------------------------ arreglo -> approval round-trip
def test_arrangement_moves_due_date_and_unoverdues(
    session: Session, settings: Settings
) -> None:
    # registered already overdue
    out = _register(session, settings, "Demo", CUST, due="01/01/2020")
    assert out[0].text == M["LOAN_CREATED_OVERDUE"]

    assert _reply(session, settings, "arreglo", sender=CUST) == M["ASK_ARRANGEMENT_DATE"]
    assert _reply(session, settings, "ayer", sender=CUST) == M["BAD_DATE"]
    assert _reply(session, settings, "01/01/2021", sender=CUST) == M["ARRANGEMENT_DATE_PAST"]
    _reply(session, settings, "20/12/2099", sender=CUST)
    out = _send(session, settings, "sí", sender=CUST)
    assert len(out) == 2 and out[1].to == SUPER and "a1" in out[1].text

    out = _send(session, settings, "aprobar a1", sender=SUPER)
    assert out[1].to == CUST
    assert out[1].text == M.arrangement_approved_client(date(2099, 12, 20))
    loan = session.get(Loan, 1)
    assert loan is not None
    assert loan.due_date == date(2099, 12, 20)
    assert loan.status is LoanStatus.ACTIVE  # un-overdued by the approved arrangement


def test_arrangement_rejection(session: Session, settings: Settings) -> None:
    _register(session, settings, "Demo", CUST)
    _reply(session, settings, "arreglo", sender=CUST)
    _reply(session, settings, "20/12/2099", sender=CUST)
    _send(session, settings, "sí", sender=CUST)
    out = _send(session, settings, "rechazar a1", sender=SUPER)
    assert out[1].text == M["ARRANGEMENT_REJECTED_CLIENT"]
    loan = session.get(Loan, 1)
    assert loan is not None and loan.due_date == date(2099, 8, 15)  # unchanged


# ----------------------------------------------------------------------- pendientes
def test_pendientes_lists_and_empty(session: Session, settings: Settings) -> None:
    assert _reply(session, settings, "pendientes", sender=SUPER) == M["PENDING_EMPTY"]
    _register(session, settings, "Demo", CUST)
    _reply(session, settings, "pagué", sender=CUST)
    _reply(session, settings, "100", sender=CUST)
    _send(session, settings, "sí", sender=CUST)
    _reply(session, settings, "arreglo", sender=CUST)
    _reply(session, settings, "20/12/2099", sender=CUST)
    _send(session, settings, "sí", sender=CUST)
    listing = _reply(session, settings, "pendientes", sender=SUPER)
    assert "p1" in listing and "a1" in listing and "Demo" in listing


# ------------------------------------------------------------------ probar (as client)
def test_probar_requires_own_customer_record(
    session: Session, settings: Settings
) -> None:
    assert _reply(session, settings, "probar") == M["AS_CLIENT_NOT_CUSTOMER"]


def test_probar_simulates_client_and_salir_returns(
    session: Session, settings: Settings
) -> None:
    _register(session, settings, "Demo Owner", ADMIN)  # admin is their own customer
    assert _reply(session, settings, "probar") == M["AS_CLIENT_ON"]
    saldo = _reply(session, settings, "saldo")
    assert "Demo Owner" in saldo and "$500 MXN" in saldo
    # still simulating after an action
    menu = _reply(session, settings, "hola")
    assert "Demo Owner" in menu
    assert _reply(session, settings, "salir") == M["ABORTED"]
    assert _reply(session, settings, "menú") == M["MENU"]  # back to admin


@pytest.mark.parametrize("language", ["en_US", "es_MX"])
@pytest.mark.parametrize("spanish_input", [False, True], ids=["english-input", "spanish-input"])
def test_bilingual_lending_and_approval(
    session: Session, settings: Settings, monkeypatch: pytest.MonkeyPatch,
    language: Language, spanish_input: bool,
) -> None:
    """Input aliases and output language are independent throughout a real conversation."""
    settings.bot_language = language
    monkeypatch.setattr("loanbot.commands._today", lambda _: date(2030, 8, 1))
    messages = settings.messages
    if spanish_input:
        menu, new, frequency, yes, table = "menú", "nuevo", "quincenal", "sí", "tabla"
        balance, paid, pending, approve = "saldo", "pagué", "pendientes", "aprobar"
        arrange, reject, due = "arreglo", "rechazar", "05/08/2030"
    else:
        menu, new, frequency, yes, table = "menu", "new", "every 15 days", "yes", "schedule"
        balance, paid, pending, approve = "balance", "paid", "pending", "approve"
        arrange, reject, due = "arrangement", "reject", "2030-08-05"

    assert _reply(session, settings, menu) == messages["MENU"]
    assert _reply(session, settings, new) == messages["ASK_NAME"]
    # A command word inside a name must be stored verbatim.
    for answer in ("Demo Schedule", CUST, "1000", "10", "2", frequency):
        _reply(session, settings, answer)
    due_date = date(2030, 8, 5)
    assert messages.fmt_date(due_date) in _reply(session, settings, due)
    ack, reminder = _send(session, settings, yes)
    assert ack.text == messages.loan_created(settings.pre_due_days)
    assert reminder.to == CUST and reminder.template == settings.meta_template_pre_due
    assert reminder.template_params == ("Demo Schedule", "$550 MXN", messages.fmt_date(due_date))

    schedule = _reply(session, settings, f"{table} Demo Schedule")
    assert schedule == _reply(session, settings, table, CUST)
    assert ("Date" if language == "en_US" else "Fecha") in schedule
    assert ("2030-08-20" if language == "en_US" else "20/08/30") in schedule
    assert "$1,100 MXN" in _reply(session, settings, balance, CUST)

    assert _reply(session, settings, paid, CUST) == messages["ASK_PAYMENT_AMOUNT"]
    assert _reply(session, settings, "200", CUST) == messages.confirm_payment_report(200)
    borrower, owner = _send(session, settings, yes, CUST)
    assert borrower.text == messages.payment_reported_client(200)
    assert owner.to == SUPER and "p1" in owner.text
    assert "p1" in _reply(session, settings, pending, SUPER)
    assert _reply(session, settings, f"{approve} p1", ADMIN) == messages["ONLY_SUPER_ADMIN"]
    assert crud.approved_paid_total(session, 1) == 0
    _, decision = _send(session, settings, f"{approve} p1", SUPER)
    assert decision.to == CUST and decision.text == messages.payment_approved_client(200, 900)
    assert decision.template_params == (
        "Demo Schedule", messages.update_param_payment_approved(200), "$900 MXN",
    )
    assert crud.approved_paid_total(session, 1) == 200

    assert _reply(session, settings, arrange, CUST) == messages["ASK_ARRANGEMENT_DATE"]
    _reply(session, settings, "2030-08-17", CUST)
    _, owner = _send(session, settings, yes, CUST)
    assert owner.to == SUPER and "a1" in owner.text
    _, decision = _send(session, settings, f"{reject} a1", SUPER)
    assert decision.text == messages["ARRANGEMENT_REJECTED_CLIENT"]
    assert decision.template == settings.meta_template_update
    assert session.get(Loan, 1).due_date == due_date


def test_english_admin_aliases_work_with_saved_spanish_flows(
    session: Session, settings: Settings, monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings.bot_language = "en_US"
    monkeypatch.setattr("loanbot.commands._today", lambda _: date(2030, 8, 1))
    messages = settings.messages
    _register(session, settings, "Demo Owner", ADMIN)
    assert "Demo Owner" in _reply(session, settings, "list")
    assert _reply(session, settings, "preview") == messages["AS_CLIENT_ON"]
    assert "$500 MXN" in _reply(session, settings, "balance")
    assert _reply(session, settings, "exit") == messages["ABORTED"]
    assert "5%" in _reply(session, settings, "interest 1 5")
    assert _reply(session, settings, "yes") == messages.interest_done("Demo Owner", 5, 525)
    reminder, admin = _send(session, settings, "remind 1")
    assert reminder.template == settings.meta_template_pre_due and admin.to == ADMIN
    assert "Demo Owner" in _reply(session, settings, "cancel 1")
    assert _reply(session, settings, "no") == messages["ABORTED"]
    # This is the same persisted selection state an older, Spanish-only build wrote.
    crud.set_state(session, ADMIN, "pagado", "ref", {})
    assert "Demo Owner" in _reply(session, settings, "list")
    assert "Demo Owner" in _reply(session, settings, "1")
    assert _reply(session, settings, "yes") == messages.paid_done("Demo Owner")
