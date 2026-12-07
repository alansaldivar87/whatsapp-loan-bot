"""Regression tests: one per defect found by the pre-deploy adversarial review.

Each test fails against the code as it was before that review. They are grouped
here (rather than scattered into the feature files) so the fixes can never be
quietly undone: if one of these breaks, a bug that already reached the release
candidate is back.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from loanbot import crud
from loanbot import webhook as webhook_mod
from loanbot.amortization import next_unpaid, schedule
from loanbot.commands import Outgoing, handle_message
from loanbot.config import Settings, get_settings
from loanbot.main import app
from loanbot.messages import SPANISH as M
from loanbot.migrations import run_migrations
from loanbot.models import (
    ApprovalStatus,
    Loan,
    LoanStatus,
    PaymentFrequency,
    ReminderKind,
)
from loanbot.reminders import plan_reminders, today_in_tz
from loanbot.schema import InboundMessage
from loanbot.wa import send_outgoing

ADMIN = "+12025550100"
SUPER = "+12025550103"
CUST = "+12025550101"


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


def _send(
    session: Session, settings: Settings, text_in: str, sender: str = ADMIN
) -> list[Outgoing]:
    msg = InboundMessage(
        instance="loanbot",
        sender_jid=f"{sender.lstrip('+')}@s.whatsapp.net",
        sender_e164=sender,
        push_name="Someone",
        text=text_in,
        from_me=False,
    )
    return handle_message(session, settings, msg)


def _reply(
    session: Session, settings: Settings, text_in: str, sender: str = ADMIN
) -> str:
    out = _send(session, settings, text_in, sender)
    assert len(out) == 1, f"expected exactly 1 reply, got {len(out)}: {out}"
    return out[0].text


def _loan_with_schedule(
    session: Session, first_due: date, *, principal: float = 1000.0,
    rate: float = 0.0, installments: int = 2,
    frequency: PaymentFrequency = PaymentFrequency.QUINCENAL,
    status: LoanStatus = LoanStatus.ACTIVE,
) -> Loan:
    cust = crud.get_or_create_customer(session, "Demo", CUST)
    assert cust.id is not None
    return crud.create_loan(
        session, cust.id, principal, first_due,
        interest_rate=rate, installments=installments,
        frequency=frequency, status=status,
    )


def _approve_payment(session: Session, loan_id: int, amount: float) -> None:
    payment = crud.create_payment(session, loan_id, amount, reported_by=CUST)
    assert payment.id is not None
    crud.decide_payment(session, payment.id, ApprovalStatus.APPROVED)


# ---------------------------------------------------------------------------
# 1. Migration backfilled the enum VALUE ('unico') where SQLAlchemy expects the
#    member NAME ('UNICO'), so every later ORM read of a migrated loan blew up.
# ---------------------------------------------------------------------------
_OLD_LOAN_TABLE = """
CREATE TABLE loan (
    id INTEGER NOT NULL PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    principal FLOAT NOT NULL,
    currency VARCHAR NOT NULL,
    due_date DATE NOT NULL,
    status VARCHAR NOT NULL,
    notes VARCHAR,
    created_at DATETIME NOT NULL
)
"""
_OLD_LOAN_ROW = """
INSERT INTO loan (id, customer_id, principal, currency, due_date, status, created_at)
VALUES (1, 1, 500, 'MXN', '2099-08-15', 'ACTIVE', '2026-01-01 00:00:00')
"""


def test_migration_backfills_enum_member_name() -> None:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    with engine.begin() as conn:
        conn.execute(text(_OLD_LOAN_TABLE))
        conn.execute(text(_OLD_LOAN_ROW))

    run_migrations(engine)

    with engine.begin() as conn:
        stored = conn.execute(text("SELECT frequency FROM loan WHERE id = 1")).scalar_one()
    assert stored == "UNICO"  # member NAME, not the 'unico' value

    with Session(engine) as s:  # the read that used to raise LookupError
        loan = s.get(Loan, 1)
        assert loan is not None and loan.frequency is PaymentFrequency.UNICO


def test_migration_repairs_rows_written_with_the_enum_value() -> None:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    with engine.begin() as conn:
        conn.execute(text(_OLD_LOAN_TABLE))
        conn.execute(text(_OLD_LOAN_ROW))
    run_migrations(engine)
    # simulate a DB already poisoned by the previous build
    with engine.begin() as conn:
        conn.execute(text("UPDATE loan SET frequency = 'unico'"))

    run_migrations(engine)  # the fixup must heal it

    with Session(engine) as s:
        loan = s.get(Loan, 1)
        assert loan is not None and loan.frequency is PaymentFrequency.UNICO


# ---------------------------------------------------------------------------
# 2. The webhook picked its auth by payload SHAPE, so in production (provider=meta)
#    an Evolution-shaped body walked in unauthenticated and could run admin commands.
# ---------------------------------------------------------------------------
def _evolution_payload(sender: str = ADMIN, body: str = "lista") -> dict[str, object]:
    return {
        "event": "messages.upsert",
        "instance": "loanbot",
        "data": {
            "key": {"remoteJid": f"{sender.lstrip('+')}@s.whatsapp.net", "fromMe": False},
            "pushName": "Impostor",
            "message": {"conversation": body},
        },
    }


def _meta_payload(body: str = "hola") -> dict[str, object]:
    return {
        "object": "whatsapp_business_account",
        "entry": [{
            "id": "1",
            "changes": [{
                "field": "messages",
                "value": {
                    "messaging_product": "whatsapp",
                    "metadata": {"phone_number_id": "example-sender-id"},
                    "messages": [{
                        "from": "12025550104", "id": "wamid.A",
                        "type": "text", "text": {"body": body},
                    }],
                },
            }],
        }],
    }


def test_evolution_payload_rejected_when_provider_is_meta(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    on_meta = get_settings().model_copy(
        update={"whatsapp_provider": "meta", "meta_app_secret": "app-secret",
                "webhook_token": ""}
    )
    monkeypatch.setattr(webhook_mod, "get_settings", lambda: on_meta)
    with TestClient(app) as client:
        resp = client.post("/webhook", json=_evolution_payload())
    assert resp.status_code == 401


def test_meta_signature_is_mandatory_when_provider_is_meta(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No app secret configured must fail closed, not wave the request through."""
    on_meta = get_settings().model_copy(
        update={"whatsapp_provider": "meta", "meta_app_secret": ""}
    )
    monkeypatch.setattr(webhook_mod, "get_settings", lambda: on_meta)
    body = json.dumps(_meta_payload()).encode()
    with TestClient(app) as client:
        resp = client.post(
            "/webhook", content=body, headers={"Content-Type": "application/json"}
        )
    assert resp.status_code == 401


def test_meta_credentials_require_app_secret() -> None:
    with pytest.raises(ValidationError) as exc:
        Settings(
            whatsapp_provider="meta",
            meta_access_token="tok",
            meta_phone_number_id="123",
            meta_verify_token="vt",
            meta_app_secret="",
        )
    assert "META_APP_SECRET" in str(exc.value)


# ---------------------------------------------------------------------------
# 3. Everything the borrower sees hung off loan.due_date (the first installment), so a
#    loan in installments never advanced: pay installment 1 and you were still chased
#    for the same date forever, and installments 2..N were never mentioned.
# ---------------------------------------------------------------------------
def test_next_unpaid_moves_to_the_first_uncovered_cuota() -> None:
    rows = schedule(1000, 0, 4, PaymentFrequency.SEMANAL, date(2099, 1, 1))  # 4 x 250

    nothing_paid = next_unpaid(rows, 0.0)
    assert nothing_paid is not None
    assert (nothing_paid.number, nothing_paid.due, nothing_paid.amount) == (
        1, date(2099, 1, 1), 250.0)

    one_cuota_paid = next_unpaid(rows, 250.0)
    assert one_cuota_paid is not None
    assert (one_cuota_paid.number, one_cuota_paid.due, one_cuota_paid.amount) == (
        2, date(2099, 1, 8), 250.0)

    # a partial payment leaves the REST of that installment owed, same date
    partially_paid = next_unpaid(rows, 100.0)
    assert partially_paid is not None
    assert (partially_paid.number, partially_paid.due, partially_paid.amount) == (
        1, date(2099, 1, 1), 150.0)

    assert next_unpaid(rows, 1000.0) is None  # fully covered


def test_client_menu_shows_the_next_unpaid_cuota_date(
    session: Session, settings: Settings
) -> None:
    today = today_in_tz(settings)
    loan = _loan_with_schedule(session, today - timedelta(days=15))  # 2 x 500 quincenal
    assert loan.id is not None
    _approve_payment(session, loan.id, 500.0)  # installment 1 settled

    menu = _reply(session, settings, "hola", sender=CUST)
    assert M.fmt_date(today) in menu       # installment 2, due today
    assert "⚠️" not in menu                 # and therefore NOT overdue
    assert "$500 MXN" in menu              # remaining balance


def test_flip_overdue_spares_a_borrower_who_paid_the_first_cuota(
    session: Session, settings: Settings
) -> None:
    today = today_in_tz(settings)
    loan = _loan_with_schedule(session, today - timedelta(days=5))  # installment 2 -> today+10
    assert loan.id is not None
    _approve_payment(session, loan.id, 500.0)

    assert crud.flip_overdue(session, today) == 0
    session.refresh(loan)
    assert loan.status is LoanStatus.ACTIVE


def test_flip_overdue_still_catches_a_genuinely_late_borrower(
    session: Session, settings: Settings
) -> None:
    today = today_in_tz(settings)
    loan = _loan_with_schedule(session, today - timedelta(days=5))
    assert crud.flip_overdue(session, today) == 1
    session.refresh(loan)
    assert loan.status is LoanStatus.OVERDUE


# ---------------------------------------------------------------------------
# 4. Reminders were planned off loan.due_date and the first installment's amount, so a
#    borrower who had paid installment 1 kept getting "vencido" texts for it.
# ---------------------------------------------------------------------------
def test_reminders_target_the_next_unpaid_cuota(
    session: Session, settings: Settings
) -> None:
    today = today_in_tz(settings)
    loan = _loan_with_schedule(session, today - timedelta(days=15))
    assert loan.id is not None
    _approve_payment(session, loan.id, 500.0)

    planned = plan_reminders(session, settings, today)
    assert len(planned) == 1
    p = planned[0]
    assert p.kind is ReminderKind.DUE          # installment 2 is due TODAY, not overdue
    assert p.template_params[1] == M.fmt_money(500.0)
    assert p.template_params[2] == M.fmt_date(today)


def test_no_reminder_once_every_cuota_is_covered(
    session: Session, settings: Settings
) -> None:
    today = today_in_tz(settings)
    loan = _loan_with_schedule(session, today)
    assert loan.id is not None
    _approve_payment(session, loan.id, 1000.0)
    assert plan_reminders(session, settings, today) == []


# ---------------------------------------------------------------------------
# 5. Approving a payment that caught the borrower up left the loan OVERDUE, so
#    the overdue reminder kept firing at someone who was current again.
# ---------------------------------------------------------------------------
def test_approving_a_catch_up_payment_clears_overdue(
    session: Session, settings: Settings
) -> None:
    today = today_in_tz(settings)
    loan = _loan_with_schedule(
        session, today - timedelta(days=5), status=LoanStatus.OVERDUE
    )
    assert loan.id is not None
    payment = crud.create_payment(session, loan.id, 500.0, reported_by=CUST)
    assert payment.id is not None

    out = _send(session, settings, f"aprobar p{payment.id}", sender=SUPER)
    assert len(out) == 2
    session.refresh(loan)
    assert loan.status is LoanStatus.ACTIVE  # installment 2 isn't due for another 10 days


def test_approving_a_partial_payment_keeps_a_late_loan_overdue(
    session: Session, settings: Settings
) -> None:
    today = today_in_tz(settings)
    loan = _loan_with_schedule(
        session, today - timedelta(days=5), status=LoanStatus.OVERDUE
    )
    assert loan.id is not None
    payment = crud.create_payment(session, loan.id, 100.0, reported_by=CUST)
    assert payment.id is not None

    _send(session, settings, f"aprobar p{payment.id}", sender=SUPER)
    session.refresh(loan)
    assert loan.status is LoanStatus.OVERDUE  # installment 1 is still short $400


# ---------------------------------------------------------------------------
# 6. Renegotiating the rate DOWN could drop the total below what was already
#    paid: the borrower was shown a negative balance and kept being chased.
# ---------------------------------------------------------------------------
def test_lowering_the_rate_below_what_was_paid_settles_the_loan(
    session: Session, settings: Settings
) -> None:
    loan = _loan_with_schedule(
        session, date(2099, 8, 15), rate=100.0, installments=1,
        frequency=PaymentFrequency.UNICO,
    )
    assert loan.id is not None
    _approve_payment(session, loan.id, 1200.0)  # of a 2000 total

    confirm = _reply(session, settings, "interes 1 10")  # new total: 1100
    assert "$1,100 MXN" in confirm
    done = _reply(session, settings, "sí")

    assert M.interest_paid_off("Demo") in done
    session.refresh(loan)
    assert loan.status is LoanStatus.PAID


def test_a_settled_loan_never_reports_a_negative_balance(
    session: Session, settings: Settings
) -> None:
    loan = _loan_with_schedule(
        session, date(2099, 8, 15), rate=100.0, installments=1,
        frequency=PaymentFrequency.UNICO,
    )
    assert loan.id is not None
    _approve_payment(session, loan.id, 1200.0)
    _reply(session, settings, "interes 1 10")
    _reply(session, settings, "sí")

    # loan is PAID, so the client menu is the "nothing open" one — no "-$100"
    assert _reply(session, settings, "hola", sender=CUST) == M.client_no_loans("Demo")


# ---------------------------------------------------------------------------
# 7. The bot's own "no encontré... escribe *lista*" advice was swallowed as yet
#    another loan reference, trapping the admin in the ref step forever.
# ---------------------------------------------------------------------------
def test_lista_escapes_the_ref_step_and_keeps_the_flow(
    session: Session, settings: Settings
) -> None:
    _loan_with_schedule(session, date(2099, 8, 15))
    _reply(session, settings, "pagado")
    assert _reply(session, settings, "zzz") == M.not_found("zzz")

    listing = _reply(session, settings, "lista")
    assert "Demo" in listing
    state = crud.get_state(session, ADMIN)
    assert state is not None and state.flow == "pagado" and state.step == "ref"

    # ...and the reference the listing just showed still resolves
    assert "Demo" in _reply(session, settings, "1")


def test_menu_escapes_the_ref_step_and_clears_the_flow(
    session: Session, settings: Settings
) -> None:
    _loan_with_schedule(session, date(2099, 8, 15))
    _reply(session, settings, "pagado")
    assert _reply(session, settings, "menu") == M["MENU"]
    assert crud.get_state(session, ADMIN) is None


# ---------------------------------------------------------------------------
# 8. Approval/rejection notices went out as free-form text. The ruling often
#    lands days after the client's request, i.e. outside the 24h window, where
#    Meta drops free-form messages (131047) — the client was never told.
# ---------------------------------------------------------------------------
def test_payment_decision_notice_carries_the_update_template(
    session: Session, settings: Settings
) -> None:
    loan = _loan_with_schedule(session, date(2099, 8, 15))
    assert loan.id is not None
    payment = crud.create_payment(session, loan.id, 400.0, reported_by=CUST)
    assert payment.id is not None

    out = _send(session, settings, f"aprobar p{payment.id}", sender=SUPER)
    notice = out[1]
    assert notice.to == CUST
    assert notice.template == settings.meta_template_update
    assert notice.template_params == (
        "Demo", M.update_param_payment_approved(400.0), M.fmt_money(600.0)
    )


def test_arrangement_rejection_notice_carries_the_update_template(
    session: Session, settings: Settings
) -> None:
    loan = _loan_with_schedule(session, date(2099, 8, 15))
    assert loan.id is not None
    arrangement = crud.create_arrangement(
        session, loan.id, date(2099, 12, 20), reported_by=CUST
    )
    assert arrangement.id is not None

    out = _send(session, settings, f"rechazar a{arrangement.id}", sender=SUPER)
    notice = out[1]
    assert notice.to == CUST
    assert notice.template == settings.meta_template_update
    assert notice.template_params is not None
    assert notice.template_params[1] == M["UPDATE_PARAM_ARRANGEMENT_REJECTED"]


class _FlakyTemplateClient:
    """A provider whose template send fails (unapproved / paused) but whose
    free-form send works — the situation during Meta's template review."""

    def __init__(self) -> None:
        self.templates: list[str] = []
        self.texts: list[tuple[str, str]] = []

    async def send_template(
        self, to: str, name: str, params: list[str]  # noqa: ARG002
    ) -> bool:
        self.templates.append(name)
        return False

    async def send_text(self, to: str, body: str) -> bool:
        self.texts.append((to, body))
        return True


async def test_failed_template_falls_back_to_free_form_text() -> None:
    client = _FlakyTemplateClient()
    out = Outgoing(
        to=CUST, text="Tu pago fue confirmado.",
        template="actualizacion_cuenta", template_params=("Demo", "ok", "$0 MXN"),
    )
    assert await send_outgoing(client, out) is True  # type: ignore[arg-type]
    assert client.templates == ["actualizacion_cuenta"]
    assert client.texts == [(CUST, "Tu pago fue confirmado.")]
