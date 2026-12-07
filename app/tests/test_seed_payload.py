"""Verify the fictional portfolio and cleanup using an isolated in-memory ledger."""

from __future__ import annotations

import importlib
from datetime import date
from pathlib import Path

import pytest
from sqlmodel import Session, SQLModel, create_engine, select

from loanbot import crud
from loanbot.config import Settings
from loanbot.models import ApprovalStatus, Arrangement, Customer, Loan, Payment, ReminderLog


def test_seed_actions_keep_destinations_private_and_preserve_untagged_loans(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    payload = importlib.import_module("seed_payload")
    admin = "+12025550188"
    monkeypatch.setattr(payload, "get_settings", lambda: Settings(admin_phones=[admin]))
    monkeypatch.setattr(payload, "today_in_tz", lambda settings: date(2030, 1, 10))
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(payload, "engine", engine)

    def run(action: str) -> int:
        monkeypatch.setattr("sys.argv", ["seed_payload.py", action])
        return payload.main()

    try:
        assert run("seed") == 0
        assert run("sembrar") == 2
        assert run("self") == 0
        assert run("yo") == 2
        assert run("status") == 0
        with Session(engine) as session:
            demos = session.exec(select(Customer).where(Customer.notes == "SEED_DEMO")).all()
            assert {customer.phone_e164 for customer in demos} == {
                f"+120255501{n:02d}" for n in range(10, 15)
            }
            assert len(session.exec(select(Loan)).all()) == 6
            payments = session.exec(select(Payment)).all()
            assert len(payments) == 3
            assert sum(p.status == ApprovalStatus.APPROVED for p in payments) == 2
            assert len(session.exec(select(Arrangement)).all()) == 1
            assert len(session.exec(select(ReminderLog)).all()) == 2
            keep = demos[0]
            assert keep.id is not None
            kept_id = keep.id
            keep.name = "Private fixture label"
            session.add(keep)
            crud.create_loan(session, kept_id, 100, date(2030, 2, 10))

        assert run("estado") == 0
        assert run("limpiar") == 0
        assert run("limpiar-yo") == 0
        assert run("clean") == 0
        assert run("clean-self") == 0
        # The surviving untagged customer's demo-range number now blocks a new seed.
        assert run("seed") == 2
        with Session(engine) as session:
            customers = session.exec(select(Customer)).all()
            assert len(customers) == 1 and customers[0].id == kept_id
            assert customers[0].notes is None
            loans = session.exec(select(Loan)).all()
            assert len(loans) == 1 and loans[0].notes is None
            assert not session.exec(select(Payment)).all()
            assert not session.exec(select(Arrangement)).all()
            assert not session.exec(select(ReminderLog)).all()
        output = capsys.readouterr().out
        assert admin not in output
        assert "Private fixture label" not in output
    finally:
        engine.dispose()
