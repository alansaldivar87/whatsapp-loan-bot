"""Guided-flow (state machine) tests for the admin command engine.

These drive ``handle_message`` directly with simulated inbound messages against an
in-memory DB. Every guard-rail (admin gating, per-field validation, confirm-before-commit,
``salir`` abort) and the full nuevo/lista/pagado/cancelar/recordar round-trips are proven
here with zero WhatsApp connection — so we can iterate on the conversation logic at zero
ban risk.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, timedelta

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from loanbot import crud
from loanbot.commands import Outgoing, _reminder_text, _today, handle_message
from loanbot.config import Settings
from loanbot.messages import SPANISH as M
from loanbot.models import Loan, LoanStatus
from loanbot.schema import InboundMessage

ADMIN = "+12025550100"
CUST_A = "+1 202 555 0101"   # -> +12025550101
CUST_A_E164 = "+12025550101"
CUST_B = "+1 202 555 0102"   # -> +12025550102
FUTURE = "15/08/2099"     # comfortably future + deterministic (no tz flakiness)


# --- fixtures ---
@pytest.fixture
def session() -> Iterator[Session]:
    """A fresh in-memory DB per test (StaticPool keeps the single connection alive)."""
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
        timezone="America/Mexico_City",
        default_country="MX",
        pre_due_days=3,
    )


# --- helpers ---
def _msg(text: str, sender: str | None = ADMIN, from_me: bool = False) -> InboundMessage:
    jid = f"{(sender or 'x').lstrip('+')}@s.whatsapp.net"
    return InboundMessage(
        instance="loanbot",
        sender_jid=jid,
        sender_e164=sender,
        push_name="Lender",
        text=text,
        from_me=from_me,
    )


def _send(
    session: Session, settings: Settings, text: str, sender: str | None = ADMIN
) -> list[Outgoing]:
    return handle_message(session, settings, _msg(text, sender))


def _reply(
    session: Session, settings: Settings, text: str, sender: str | None = ADMIN
) -> str:
    """Run one inbound message expecting exactly one reply; return its text."""
    out = _send(session, settings, text, sender)
    assert len(out) == 1, f"expected exactly 1 reply, got {len(out)}: {out}"
    return out[0].text


def _register_loan(session: Session, settings: Settings, name: str, phone: str) -> None:
    """Drive the full new-loan flow to completion, registering one active loan ($500).

    Uses 0% interest and a single payment so total == principal and every legacy
    amount assertion ("$500 MXN") stays exact."""
    _reply(session, settings, "nuevo")
    _reply(session, settings, name)
    _reply(session, settings, phone)
    _reply(session, settings, "500")
    _reply(session, settings, "0")      # no interest
    _reply(session, settings, "ok")     # one payment
    _reply(session, settings, FUTURE)   # -> confirm prompt
    out = _send(session, settings, "sí")  # -> created ack + instant reminder
    assert len(out) == 2, f"expected ack + instant reminder, got: {out}"


# --- gating ---
def test_non_admin_gets_canned_reply(session: Session, settings: Settings) -> None:
    out = _send(session, settings, "menú", sender="+12025550199")
    assert len(out) == 1
    assert out[0].text == M["NON_ADMIN"]
    # a stranger never gets a command run or any conversation state created
    assert crud.get_state(session, "+12025550199") is None


def test_from_me_is_ignored(session: Session, settings: Settings) -> None:
    assert handle_message(session, settings, _msg("hola", from_me=True)) == []


def test_group_sender_is_ignored(session: Session, settings: Settings) -> None:
    assert handle_message(session, settings, _msg("hola", sender=None)) == []


def test_admin_match_normalizes_formatting(session: Session) -> None:
    # admin configured in a loose local format still matches a normalized E.164 sender
    s = Settings(
        bot_language="es_MX",
        admin_phones=["202 555 0100"],
        default_country="US",
        timezone="America/Mexico_City",
        pre_due_days=3,
    )
    out = handle_message(session, s, _msg("menú", sender=ADMIN))
    assert len(out) == 1 and out[0].text == M["MENU"]


# --- top-level routing ---
def test_menu_variants(session: Session, settings: Settings) -> None:
    for kw in ("menú", "menu", "hola", "ayuda", "start"):
        assert _reply(session, settings, kw) == M["MENU"]


def test_unknown_command(session: Session, settings: Settings) -> None:
    assert _reply(session, settings, "blah blah") == M["UNKNOWN"]
    assert crud.get_state(session, ADMIN) is None


def test_lista_empty(session: Session, settings: Settings) -> None:
    assert _reply(session, settings, "lista") == M["LIST_EMPTY"]


# --- nuevo: happy path ---
def test_nuevo_full_flow_stores_loan(session: Session, settings: Settings) -> None:
    assert _reply(session, settings, "nuevo") == M["ASK_NAME"]
    assert _reply(session, settings, "Demo North") == M["ASK_PHONE"]
    assert _reply(session, settings, CUST_A) == M["ASK_AMOUNT"]
    # commas tolerated in the amount
    assert _reply(session, settings, "1,500") == M.ask_interest(
        settings.default_interest_rate)
    assert _reply(session, settings, "0") == M["ASK_INSTALLMENTS"]
    assert _reply(session, settings, "ok") == M["ASK_DUE"]
    confirm = _reply(session, settings, FUTURE)
    assert "Demo North" in confirm
    assert CUST_A_E164 in confirm
    assert "$1,500 MXN" in confirm

    out = _send(session, settings, "sí")
    assert len(out) == 2
    ack, reminder = out
    assert ack.to == ADMIN
    assert ack.text == M.loan_created(settings.pre_due_days)
    # Instant first contact: the customer is notified right away, via a template
    # (they've never messaged the bot, so free-form would die outside the 24h window).
    assert reminder.to == CUST_A_E164
    assert reminder.template == settings.meta_template_pre_due
    assert reminder.template_params is not None
    assert "Demo North" in reminder.template_params

    rows = crud.list_active_loans(session)
    assert len(rows) == 1
    loan, cust = rows[0]
    assert cust.name == "Demo North"
    assert cust.phone_e164 == CUST_A_E164
    assert loan.principal == 1500.0
    assert loan.interest_rate == 0.0
    assert loan.due_date == date(2099, 8, 15)
    assert loan.status == LoanStatus.ACTIVE
    assert crud.get_state(session, ADMIN) is None  # flow cleared after commit


def test_nuevo_then_lista_shows_it(session: Session, settings: Settings) -> None:
    _register_loan(session, settings, "Demo", CUST_A)
    listing = _reply(session, settings, "lista")
    assert "Préstamos activos" in listing
    assert "Demo" in listing
    assert "$500 MXN" in listing
    assert "#1" in listing


# --- nuevo: validation guard-rails ---
def test_nuevo_bad_phone_reasks(session: Session, settings: Settings) -> None:
    _reply(session, settings, "nuevo")
    _reply(session, settings, "Demo")
    assert _reply(session, settings, "no-es-un-numero") == M["BAD_PHONE"]
    st = crud.get_state(session, ADMIN)
    assert st is not None and st.flow == "nuevo" and st.step == "phone"
    assert _reply(session, settings, CUST_A) == M["ASK_AMOUNT"]  # recovers


def test_nuevo_bad_amount_reasks(session: Session, settings: Settings) -> None:
    _reply(session, settings, "nuevo")
    _reply(session, settings, "Demo")
    _reply(session, settings, CUST_A)
    assert _reply(session, settings, "un buen") == M["BAD_AMOUNT"]
    assert _reply(session, settings, "-5") == M["BAD_AMOUNT"]      # must be > 0
    assert _reply(session, settings, "0") == M["BAD_AMOUNT"]       # zero rejected
    # float() parses these, but a non-finite principal would later crash fmt_money
    # (int(inf) -> OverflowError -> HTTP 500) and brick `lista`. They must be rejected.
    assert _reply(session, settings, "inf") == M["BAD_AMOUNT"]
    assert _reply(session, settings, "infinity") == M["BAD_AMOUNT"]
    assert _reply(session, settings, "1e400") == M["BAD_AMOUNT"]   # overflows to inf
    assert _reply(session, settings, "nan") == M["BAD_AMOUNT"]
    assert _reply(session, settings, "500") == M.ask_interest(
        settings.default_interest_rate)


def test_nuevo_bad_date_reasks_past_date_warns(
    session: Session, settings: Settings
) -> None:
    _reply(session, settings, "nuevo")
    _reply(session, settings, "Demo")
    _reply(session, settings, CUST_A)
    _reply(session, settings, "500")
    _reply(session, settings, "0")
    _reply(session, settings, "ok")
    assert _reply(session, settings, "mañana") == M["BAD_DATE"]
    # A past date is ACCEPTED (overdue) but flagged in the confirm prompt.
    confirm = _reply(session, settings, "01/01/2020")
    assert "cartera vencida" in confirm
    out = _send(session, settings, "sí")
    assert len(out) == 2
    assert out[0].text == M["LOAN_CREATED_OVERDUE"]
    assert out[1].template == settings.meta_template_overdue  # collected as overdue
    loan = session.get(Loan, 1)
    assert loan is not None and loan.status == LoanStatus.OVERDUE


def test_nuevo_decline_discards(session: Session, settings: Settings) -> None:
    _reply(session, settings, "nuevo")
    _reply(session, settings, "Demo")
    _reply(session, settings, CUST_A)
    _reply(session, settings, "500")
    _reply(session, settings, "0")
    _reply(session, settings, "ok")
    _reply(session, settings, FUTURE)
    assert _reply(session, settings, "no") == M["NOT_CONFIRMED"]
    assert crud.list_active_loans(session) == []
    assert crud.get_state(session, ADMIN) is None


def test_confirm_requires_yes_or_no(session: Session, settings: Settings) -> None:
    _reply(session, settings, "nuevo")
    _reply(session, settings, "Demo")
    _reply(session, settings, CUST_A)
    _reply(session, settings, "500")
    _reply(session, settings, "0")
    _reply(session, settings, "ok")
    _reply(session, settings, FUTURE)
    assert _reply(session, settings, "quizá") == M["ASK_YES_NO"]  # unrecognized -> re-ask
    out = _send(session, settings, "sí")
    assert out[0].text == M.loan_created(settings.pre_due_days)


def test_salir_aborts_mid_flow(session: Session, settings: Settings) -> None:
    _reply(session, settings, "nuevo")
    _reply(session, settings, "Demo")
    assert _reply(session, settings, "salir") == M["ABORTED"]
    assert crud.get_state(session, ADMIN) is None
    assert _reply(session, settings, "menú") == M["MENU"]        # back to top level
    assert crud.list_active_loans(session) == []             # nothing persisted


# --- pagado ---
def test_pagado_by_name_confirm(session: Session, settings: Settings) -> None:
    _register_loan(session, settings, "Demo", CUST_A)
    prompt = _reply(session, settings, "pagado Demo")
    assert "Demo" in prompt and "sí" in prompt.lower()
    assert _reply(session, settings, "sí") == M.paid_done("Demo")
    assert crud.list_active_loans(session) == []
    loan = session.get(Loan, 1)
    assert loan is not None and loan.status == LoanStatus.PAID


def test_pagado_inline_ref_by_id(session: Session, settings: Settings) -> None:
    _register_loan(session, settings, "Demo", CUST_A)
    prompt = _reply(session, settings, "pagado 1")  # inline ref skips the "which?" step
    assert "Demo" in prompt
    assert _reply(session, settings, "sí") == M.paid_done("Demo")


def test_pagado_not_found_then_retry(session: Session, settings: Settings) -> None:
    _register_loan(session, settings, "Demo", CUST_A)
    assert _reply(session, settings, "pagado Zztop") == M.not_found("Zztop")
    st = crud.get_state(session, ADMIN)
    assert st is not None and st.flow == "pagado" and st.step == "ref"  # stays to retry
    assert "Demo" in _reply(session, settings, "Demo")                  # now resolves


# --- cancelar ---
def test_cancelar_flow(session: Session, settings: Settings) -> None:
    _register_loan(session, settings, "Sample", CUST_B)
    prompt = _reply(session, settings, "cancelar Sample")
    assert "Sample" in prompt and "cancelar" in prompt.lower()
    assert _reply(session, settings, "sí") == M.cancel_done("Sample")
    loan = session.get(Loan, 1)
    assert loan is not None and loan.status == LoanStatus.CANCELLED


def test_cancelar_decline_keeps_loan(session: Session, settings: Settings) -> None:
    _register_loan(session, settings, "Sample", CUST_B)
    _reply(session, settings, "cancelar Sample")
    assert _reply(session, settings, "no") == M["ABORTED"]
    assert len(crud.list_active_loans(session)) == 1  # still active


# --- recordar ---
def test_recordar_sends_to_customer_and_acks_admin(
    session: Session, settings: Settings
) -> None:
    _register_loan(session, settings, "Demo", CUST_A)
    out = _send(session, settings, "recordar Demo")
    assert len(out) == 2
    to_customer, to_admin = out
    assert to_customer.to == CUST_A_E164
    assert "Demo" in to_customer.text and "$500 MXN" in to_customer.text
    # reminders carry the approved template so they deliver outside the 24h window
    assert to_customer.template == settings.meta_template_pre_due
    assert to_customer.template_params == ("Demo", "$500 MXN", "15/08/2099")
    assert to_admin.to == ADMIN
    assert to_admin.text == M.reminder_sent("Demo")
    assert crud.get_state(session, ADMIN) is None  # one-shot, no lingering state


# --- disambiguation ---
def test_multiple_matches_lists_and_disambiguates(
    session: Session, settings: Settings
) -> None:
    _register_loan(session, settings, "Demo North", CUST_A)   # loan #1
    _register_loan(session, settings, "Demo South", CUST_B)   # loan #2
    prompt = _reply(session, settings, "pagado Demo")
    assert prompt.startswith("Encontré varios")
    assert "Demo North" in prompt and "Demo South" in prompt
    st = crud.get_state(session, ADMIN)
    assert st is not None and st.flow == "pagado" and st.step == "ref"
    confirm = _reply(session, settings, "2")  # pick by exact id
    assert "Demo South" in confirm


# --- reminder text selection (used by recordar + the daily scheduler) ---
def test_reminder_text_branches(settings: Settings) -> None:
    today = _today(settings)
    pre = _reminder_text(settings, 500.0, today + timedelta(days=3), "Demo")
    assert "vence en 3 días" in pre
    due = _reminder_text(settings, 500.0, today, "Demo")
    assert "vence *hoy*" in due
    overdue = _reminder_text(settings, 500.0, today - timedelta(days=5), "Demo")
    assert "venció" in overdue


# --- money formatting ---
def test_fmt_money_whole_amounts_have_no_decimals() -> None:
    assert M.fmt_money(500) == "$500 MXN"
    assert M.fmt_money(1500.0) == "$1,500 MXN"


def test_fmt_money_keeps_cents() -> None:
    """Cents must never be silently rounded away in a payment reminder."""
    assert M.fmt_money(500.75) == "$500.75 MXN"
    assert M.fmt_money(1234.5) == "$1,234.50 MXN"


def test_fmt_money_does_not_crash_on_non_finite() -> None:
    """Defense-in-depth: even if a non-finite slips past _parse_amount, fmt_money must
    not raise (int(inf) -> OverflowError) — it returns a string instead of 500ing."""
    assert M.fmt_money(float("inf")) == "$inf MXN"
    assert M.fmt_money(float("nan")) == "$nan MXN"


# --- stale-flow expiry ---
def test_stale_flow_is_discarded(session: Session, settings: Settings) -> None:
    """A half-finished flow older than FLOW_TTL must not swallow the next message."""
    from datetime import UTC, datetime

    from loanbot.commands import FLOW_TTL

    _reply(session, settings, "nuevo")  # now waiting for a customer name
    st = crud.get_state(session, ADMIN)
    assert st is not None
    st.updated_at = datetime.now(UTC) - FLOW_TTL - timedelta(minutes=1)
    session.add(st)
    session.commit()

    # Without expiry, "menú" would be captured as the customer's *name*.
    assert _reply(session, settings, "menú") == M["MENU"]
    assert crud.get_state(session, ADMIN) is None  # stale state was cleared


def test_fresh_flow_is_not_discarded(session: Session, settings: Settings) -> None:
    _reply(session, settings, "nuevo")
    # Immediately answering continues the flow: the text is taken as the name.
    assert _reply(session, settings, "Demo North") == M["ASK_PHONE"]
