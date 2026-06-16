"""The admin command engine — a guided-flow state machine.

`handle_message` is a pure function: given a DB session, settings, and an inbound message,
it returns the list of replies to send. All WhatsApp I/O happens at the caller (webhook),
which makes every flow unit-testable without a real connection.

Guard-rails live here: admin whitelist, per-field validation, confirm-before-commit, and
an always-available *salir* to abort.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlmodel import Session

from loanbot import crud
from loanbot import messages_es_mx as M
from loanbot.config import Settings
from loanbot.models import ConvState, LoanStatus
from loanbot.phones import to_e164
from loanbot.schema import InboundMessage


@dataclass(frozen=True)
class Outgoing:
    to: str   # E.164
    text: str


# A half-finished flow older than this is abandoned, not in progress: discard it so the
# admin's next message starts fresh instead of being swallowed as e.g. a customer name.
FLOW_TTL = timedelta(hours=12)


def _state_is_stale(state: ConvState, now: datetime) -> bool:
    updated = state.updated_at
    # SQLite returns naive datetimes; we always store UTC, so re-attach the zone.
    if updated.tzinfo is None:
        updated = updated.replace(tzinfo=UTC)
    return now - updated > FLOW_TTL


# --- small parsers ---
def _today(settings: Settings) -> date:
    return datetime.now(ZoneInfo(settings.timezone)).date()


def _canon_phone(raw: str, region: str) -> str:
    """Canonical E.164 if valid, else a digits-only fallback so comparison still works."""
    e164 = to_e164(raw, region)
    return e164 if e164 is not None else "+" + "".join(ch for ch in raw if ch.isdigit())


def _is_admin(phone_e164: str, settings: Settings) -> bool:
    region = settings.default_country
    allowed = {_canon_phone(p, region) for p in settings.admin_phones}
    return _canon_phone(phone_e164, region) in allowed


def _parse_amount(text: str) -> float | None:
    cleaned = text.replace("$", "").replace(",", "").replace(" ", "").strip()
    try:
        value = float(cleaned)
    except ValueError:
        return None
    # float() happily parses "inf"/"infinity"/"1e400" -> these later overflow in
    # fmt_money (int(inf) raises OverflowError -> HTTP 500, wedged flow) and an infinite
    # principal would brick `lista`. Require a finite, positive amount.
    if not math.isfinite(value) or value <= 0:
        return None
    return value


def _parse_due_date(text: str) -> date | None:
    for fmt in ("%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            continue
    return None


def _parse_yes_no(text: str) -> bool | None:
    low = text.strip().casefold()
    if low in {"sí", "si", "s", "yes", "y", "claro", "ok", "va", "sale"}:
        return True
    if low in {"no", "n", "nel", "nop"}:
        return False
    return None


def _reply(to: str, text: str) -> list[Outgoing]:
    return [Outgoing(to, text)]


# --- entrypoint ---
def handle_message(
    session: Session, settings: Settings, msg: InboundMessage
) -> list[Outgoing]:
    if msg.from_me:
        return []
    sender = msg.sender_e164
    if sender is None:  # group chat or unparseable number — ignore
        return []
    if not _is_admin(sender, settings):
        return _reply(sender, M.NON_ADMIN)

    text = msg.text.strip()
    if text.casefold() == "salir":
        crud.clear_state(session, sender)
        return _reply(sender, M.ABORTED)

    state = crud.get_state(session, sender)
    if state is not None and _state_is_stale(state, datetime.now(UTC)):
        crud.clear_state(session, sender)
        state = None
    if state is not None:
        return _continue_flow(session, settings, sender, state, text)
    return _start(session, settings, sender, text)


# --- starting a command (no active flow) ---
def _start(
    session: Session, settings: Settings, sender: str, text: str
) -> list[Outgoing]:
    parts = text.split(maxsplit=1)
    cmd = parts[0].casefold() if parts else ""
    arg = parts[1].strip() if len(parts) > 1 else ""

    if cmd in {"menú", "menu", "ayuda", "hola", "start", "/start", "/menu"}:
        return _reply(sender, M.MENU)
    if cmd == "nuevo":
        crud.set_state(session, sender, "nuevo", "name", {})
        return _reply(sender, M.ASK_NAME)
    if cmd == "lista":
        return _render_list(session, settings, sender)
    if cmd == "pagado":
        return _begin_select(session, settings, sender, "pagado", arg, M.ASK_REF_PAGADO)
    if cmd == "cancelar":
        return _begin_select(session, settings, sender, "cancelar", arg, M.ASK_REF_CANCELAR)
    if cmd == "recordar":
        return _begin_select(session, settings, sender, "recordar", arg, M.ASK_REF_RECORDAR)
    return _reply(sender, M.UNKNOWN)


def _render_list(
    session: Session, settings: Settings, sender: str
) -> list[Outgoing]:
    rows = crud.list_active_loans(session)
    if not rows:
        return _reply(sender, M.LIST_EMPTY)
    today = _today(settings)
    lines = [M.list_header()]
    for loan, cust in rows:
        assert loan.id is not None
        lines.append(
            M.list_line(loan.id, cust.name, loan.principal, loan.due_date,
                        loan.due_date < today)
        )
    return _reply(sender, "\n".join(lines))


def _begin_select(
    session: Session, settings: Settings, sender: str, flow: str, arg: str, ask: str
) -> list[Outgoing]:
    if arg:
        return _resolve_ref(session, settings, sender, flow, arg)
    crud.set_state(session, sender, flow, "ref", {})
    return _reply(sender, ask)


def _resolve_ref(
    session: Session, settings: Settings, sender: str, flow: str, ref: str
) -> list[Outgoing]:
    matches = crud.find_active_loans_by_ref(session, ref)
    today = _today(settings)

    if not matches:
        crud.set_state(session, sender, flow, "ref", {})
        return _reply(sender, M.not_found(ref))

    if len(matches) > 1:
        crud.set_state(session, sender, flow, "ref", {})
        lines = [
            M.list_line(loan.id, cust.name, loan.principal, loan.due_date,  # type: ignore[arg-type]
                        loan.due_date < today)
            for loan, cust in matches
        ]
        return _reply(sender, M.multiple_matches(lines))

    loan, cust = matches[0]
    assert loan.id is not None

    if flow == "recordar":
        crud.clear_state(session, sender)
        return [
            Outgoing(cust.phone_e164, _reminder_text(settings, loan.principal,
                                                     loan.due_date, cust.name)),
            Outgoing(sender, M.reminder_sent(cust.name)),
        ]

    crud.set_state(session, sender, flow, "confirm",
                   {"loan_id": loan.id, "name": cust.name})
    if flow == "pagado":
        return _reply(sender, M.confirm_paid(cust.name, loan.principal, loan.due_date))
    return _reply(sender, M.confirm_cancel(cust.name, loan.principal, loan.due_date))


# --- continuing an active flow ---
def _continue_flow(
    session: Session, settings: Settings, sender: str, state: ConvState, text: str
) -> list[Outgoing]:
    draft = crud.load_draft(state)
    if state.flow == "nuevo":
        return _flow_nuevo(session, settings, sender, state.step, draft, text)
    if state.flow in {"pagado", "cancelar", "recordar"}:
        if state.step == "ref":
            return _resolve_ref(session, settings, sender, state.flow, text)
        if state.step == "confirm":
            return _confirm_action(session, settings, sender, state.flow, draft, text)
    crud.clear_state(session, sender)
    return _reply(sender, M.UNKNOWN)


def _flow_nuevo(
    session: Session, settings: Settings, sender: str, step: str,
    draft: dict[str, object], text: str,
) -> list[Outgoing]:
    if step == "name":
        name = text.strip()
        if not name:
            return _reply(sender, M.ASK_NAME)
        draft["name"] = name
        crud.set_state(session, sender, "nuevo", "phone", draft)
        return _reply(sender, M.ASK_PHONE)

    if step == "phone":
        e164 = to_e164(text, settings.default_country)
        if e164 is None:
            return _reply(sender, M.BAD_PHONE)
        draft["phone"] = e164
        crud.set_state(session, sender, "nuevo", "amount", draft)
        return _reply(sender, M.ASK_AMOUNT)

    if step == "amount":
        amount = _parse_amount(text)
        if amount is None:
            return _reply(sender, M.BAD_AMOUNT)
        draft["amount"] = amount
        crud.set_state(session, sender, "nuevo", "due", draft)
        return _reply(sender, M.ASK_DUE)

    if step == "due":
        due = _parse_due_date(text)
        if due is None:
            return _reply(sender, M.BAD_DATE)
        if due < _today(settings):
            return _reply(sender, M.DATE_IN_PAST)
        draft["due"] = due.isoformat()
        crud.set_state(session, sender, "nuevo", "confirm", draft)
        return _reply(sender, M.confirm_new_loan(
            str(draft["name"]), str(draft["phone"]), float(draft["amount"]), due))  # type: ignore[arg-type]

    if step == "confirm":
        ans = _parse_yes_no(text)
        if ans is None:
            return _reply(sender, M.ASK_YES_NO)
        if not ans:
            crud.clear_state(session, sender)
            return _reply(sender, M.NOT_CONFIRMED)
        customer = crud.get_or_create_customer(
            session, str(draft["name"]), str(draft["phone"]))
        assert customer.id is not None
        crud.create_loan(session, customer.id, float(draft["amount"]),  # type: ignore[arg-type]
                         date.fromisoformat(str(draft["due"])))
        crud.clear_state(session, sender)
        return _reply(sender, M.loan_created(settings.pre_due_days))

    crud.clear_state(session, sender)
    return _reply(sender, M.UNKNOWN)


def _confirm_action(
    session: Session, settings: Settings, sender: str, flow: str,
    draft: dict[str, object], text: str,
) -> list[Outgoing]:
    ans = _parse_yes_no(text)
    if ans is None:
        return _reply(sender, M.ASK_YES_NO)
    name = str(draft.get("name", ""))
    loan_id = int(draft["loan_id"])  # type: ignore[call-overload]
    if not ans:
        crud.clear_state(session, sender)
        return _reply(sender, M.ABORTED)
    if flow == "pagado":
        crud.set_loan_status(session, loan_id, LoanStatus.PAID)
        crud.clear_state(session, sender)
        return _reply(sender, M.paid_done(name))
    crud.set_loan_status(session, loan_id, LoanStatus.CANCELLED)
    crud.clear_state(session, sender)
    return _reply(sender, M.cancel_done(name))


def _reminder_text(
    settings: Settings, amount: float, due: date, name: str
) -> str:
    today = _today(settings)
    if due < today:
        return M.reminder_overdue(name, amount, due)
    if due == today:
        return M.reminder_due(name, amount, due)
    return M.reminder_pre_due(name, amount, due, (due - today).days)
