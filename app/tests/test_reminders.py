"""Reminder-engine tests: which loans fire, idempotency (no double-send), overdue
spacing, status flip, and the token-guarded manual endpoint.

``today`` is injected explicitly everywhere, so selection is fully deterministic with no
timezone/clock flakiness. All sends are monkeypatched — zero network, zero ban risk.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from loanbot import crud
from loanbot.config import Settings, get_settings
from loanbot.evolution_client import EvolutionClient
from loanbot.main import app
from loanbot.messages import Language
from loanbot.models import Loan, LoanStatus, ReminderKind
from loanbot.reminders import plan_reminders, run_reminders

TODAY = date(2026, 6, 6)        # fixed reference "today"
CUST_A = "+12025550101"
CUST_B = "+12025550102"


# --- fixtures ---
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
        admin_phones=["+12025550100"],
        timezone="America/Mexico_City",
        default_country="MX",
        pre_due_days=3,
        overdue_every_days=2,
    )


# --- helpers ---
def _loan(
    session: Session,
    name: str,
    phone: str,
    due: date,
    principal: float = 500.0,
    status: LoanStatus = LoanStatus.ACTIVE,
) -> Loan:
    cust = crud.get_or_create_customer(session, name, phone)
    assert cust.id is not None
    loan = crud.create_loan(session, cust.id, principal, due)
    assert loan.id is not None
    if status is not LoanStatus.ACTIVE:
        crud.set_loan_status(session, loan.id, status)
    return loan


def _patch_sends(monkeypatch: pytest.MonkeyPatch, *, ok: bool = True) -> list[str]:
    """Replace network sends with a recorder. Returns the list of recipients sent to."""
    recipients: list[str] = []

    async def _fake_send(self: EvolutionClient, to: str, text: str) -> bool:
        if ok:
            recipients.append(to)
        return ok

    async def _noop() -> None:
        return None

    monkeypatch.setattr(EvolutionClient, "send_text", _fake_send)
    monkeypatch.setattr(EvolutionClient, "throttle_delay", staticmethod(_noop))
    return recipients


# --- plan_reminders: selection rules ---
def test_plan_pre_due(session: Session, settings: Settings) -> None:
    _loan(session, "Demo", CUST_A, TODAY + timedelta(days=3))
    planned = plan_reminders(session, settings, TODAY)
    assert [p.kind for p in planned] == [ReminderKind.PRE_DUE]
    assert "vence en 3 días" in planned[0].text


def test_plan_due_today(session: Session, settings: Settings) -> None:
    _loan(session, "Demo", CUST_A, TODAY)
    planned = plan_reminders(session, settings, TODAY)
    assert [p.kind for p in planned] == [ReminderKind.DUE]
    assert "hoy" in planned[0].text


def test_plan_overdue(session: Session, settings: Settings) -> None:
    _loan(session, "Demo", CUST_A, TODAY - timedelta(days=1))
    planned = plan_reminders(session, settings, TODAY)
    assert [p.kind for p in planned] == [ReminderKind.OVERDUE]
    assert "venció" in planned[0].text


def test_plan_skips_off_schedule_days(session: Session, settings: Settings) -> None:
    _loan(session, "Demo", CUST_A, TODAY + timedelta(days=5))  # not 3, not 0, not past
    assert plan_reminders(session, settings, TODAY) == []


def test_plan_skips_paid_and_cancelled(session: Session, settings: Settings) -> None:
    _loan(session, "Pagado", CUST_A, TODAY, status=LoanStatus.PAID)
    _loan(session, "Cancelado", CUST_B, TODAY, status=LoanStatus.CANCELLED)
    assert plan_reminders(session, settings, TODAY) == []


# --- idempotency + overdue spacing ---
def test_plan_idempotent_same_day(session: Session, settings: Settings) -> None:
    loan = _loan(session, "Demo", CUST_A, TODAY)
    assert loan.id is not None
    crud.record_reminder(session, loan.id, ReminderKind.DUE, TODAY, "ya enviado")
    assert plan_reminders(session, settings, TODAY) == []  # not a second time today


def test_overdue_respects_spacing(session: Session, settings: Settings) -> None:
    loan = _loan(session, "Demo", CUST_A, TODAY - timedelta(days=10))
    assert loan.id is not None
    # last overdue notice was yesterday; with overdue_every_days=2 it must wait
    crud.record_reminder(
        session, loan.id, ReminderKind.OVERDUE, TODAY - timedelta(days=1), "ayer"
    )
    assert plan_reminders(session, settings, TODAY) == []
    # two days after the last notice it fires again
    later = TODAY + timedelta(days=1)
    assert len(plan_reminders(session, settings, later)) == 1


# --- run_reminders: side effects ---
async def test_run_sends_and_is_idempotent(
    session: Session, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    recipients = _patch_sends(monkeypatch)
    _loan(session, "Demo", CUST_A, TODAY)  # due today

    first = await run_reminders(session, settings, TODAY)
    assert first["sent"] == 1
    assert recipients == [CUST_A]

    second = await run_reminders(session, settings, TODAY)  # same day, already logged
    assert second["sent"] == 0
    assert recipients == [CUST_A]  # no extra send


async def test_run_failed_send_is_retried(
    session: Session, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_sends(monkeypatch, ok=False)  # every send fails
    _loan(session, "Demo", CUST_A, TODAY)

    first = await run_reminders(session, settings, TODAY)
    assert first["sent"] == 0 and first["failed"] == 1

    # failure wasn't logged, so a later successful run still delivers it
    recipients = _patch_sends(monkeypatch, ok=True)
    second = await run_reminders(session, settings, TODAY)
    assert second["sent"] == 1 and recipients == [CUST_A]


async def test_run_claims_audit_row_before_sending(
    session: Session, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The double-send fix: the audit row must be written BEFORE the send, so a
    concurrent run loses the unique-constraint race and never sends a duplicate. We
    assert, from inside the send, that the row already exists for this loan."""
    loan = _loan(session, "Demo", CUST_A, TODAY)  # due today
    assert loan.id is not None
    seen_row_at_send: list[bool] = []

    async def _checking_send(self: EvolutionClient, to: str, text: str) -> bool:  # noqa: ARG001
        assert loan.id is not None
        seen_row_at_send.append(
            crud.reminder_already_sent(session, loan.id, ReminderKind.DUE, TODAY)
        )
        return True

    async def _noop() -> None:
        return None

    monkeypatch.setattr(EvolutionClient, "send_text", _checking_send)
    monkeypatch.setattr(EvolutionClient, "throttle_delay", staticmethod(_noop))

    result = await run_reminders(session, settings, TODAY)
    assert result["sent"] == 1
    assert seen_row_at_send == [True]  # claimed before the send, not after


async def test_run_failed_send_leaves_no_audit_row(
    session: Session, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed send must roll back its claimed row, otherwise the reminder would be
    marked delivered and never retried."""
    _patch_sends(monkeypatch, ok=False)
    loan = _loan(session, "Demo", CUST_A, TODAY)
    assert loan.id is not None

    await run_reminders(session, settings, TODAY)
    assert crud.reminder_already_sent(session, loan.id, ReminderKind.DUE, TODAY) is False


async def test_run_flips_overdue_status(
    session: Session, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_sends(monkeypatch)
    loan = _loan(session, "Demo", CUST_A, TODAY - timedelta(days=1))  # active + past due
    assert loan.id is not None

    result = await run_reminders(session, settings, TODAY)
    assert result["flipped"] == 1

    refreshed = session.get(Loan, loan.id)
    assert refreshed is not None and refreshed.status == LoanStatus.OVERDUE


# --- the manual trigger endpoint ---
def test_endpoint_requires_token() -> None:
    with TestClient(app) as client:
        assert client.post("/admin/run-reminders").status_code == 401
        bad = client.post("/admin/run-reminders", headers={"X-Admin-Token": "nope"})
        assert bad.status_code == 401


def test_endpoint_runs_with_token() -> None:
    token = get_settings().admin_token
    with TestClient(app) as client:
        resp = client.post("/admin/run-reminders", headers={"X-Admin-Token": token})
    assert resp.status_code == 200
    body = resp.json()
    assert body["sent"] == 0  # the shared dev DB has no due loans


@pytest.mark.parametrize(
    ("language", "date_text", "fragments"),
    [
        ("en_US", "2030-08-05", ("due in 3 days", "due *today*", "was due on")),
        ("es_MX", "05/08/2030", ("vence en 3 días", "vence *hoy*", "venció el")),
    ],
)
def test_scheduler_localizes_reminder_text_and_template_parameters(
    session: Session, settings: Settings, language: Language,
    date_text: str, fragments: tuple[str, str, str],
) -> None:
    settings.bot_language = language
    due = date(2030, 8, 5)
    _loan(session, "Demo", CUST_A, due)
    scans = (
        (due - timedelta(days=3), settings.meta_template_pre_due),
        (due, settings.meta_template_due),
        (due + timedelta(days=1), settings.meta_template_overdue),
    )
    for (today, template), fragment in zip(scans, fragments, strict=True):
        [reminder] = plan_reminders(session, settings, today)
        assert reminder.customer_phone == CUST_A and reminder.template == template
        assert reminder.template_params == ("Demo", "$500 MXN", date_text)
        assert fragment in reminder.text and date_text in reminder.text
