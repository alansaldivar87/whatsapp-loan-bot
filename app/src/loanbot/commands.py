"""The conversation engine — a guided-flow state machine for admins AND clients.

`handle_message` is a pure function: given a DB session, settings, and an inbound message,
it returns the list of replies to send. All WhatsApp I/O happens at the caller (webhook),
which makes every flow unit-testable without a real connection.

Administrators operate the ledger and the owner decides borrower requests.
Registered borrowers can view schedules, report payments, and propose dates.
Both languages share validation, confirmation, approval, and persisted flow state.
"""

from __future__ import annotations

import math
import unicodedata
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlmodel import Session

from loanbot import crud
from loanbot.amortization import (
    NextPayment,
    loan_next_payment,
    loan_schedule,
    loan_total,
    render_table,
    schedule,
    total_with_interest,
)
from loanbot.config import Settings
from loanbot.models import (
    ApprovalStatus,
    ConvState,
    Customer,
    Loan,
    LoanStatus,
    PaymentFrequency,
)
from loanbot.phones import to_e164
from loanbot.schema import InboundMessage


@dataclass(frozen=True)
class Outgoing:
    to: str    # E.164
    text: str  # free-form body; ALSO the fallback when a template can't be used
    # When set and the provider supports templates (Meta), the send goes out as this
    # pre-approved template instead of free-form text — that's what lets the bot open
    # the conversation outside the 24h window (first contact, reminders).
    template: str | None = None
    template_params: tuple[str, ...] | None = None


# A half-finished flow older than this is abandoned, not in progress: discard it so the
# sender's next message starts fresh instead of being swallowed as e.g. a customer name.
FLOW_TTL = timedelta(hours=12)


def _state_is_stale(state: ConvState, now: datetime) -> bool:
    updated = state.updated_at
    # SQLite returns naive datetimes; we always store UTC, so re-attach the zone.
    if updated.tzinfo is None:
        updated = updated.replace(tzinfo=UTC)
    return now - updated > FLOW_TTL


# --- small parsers ---
def _norm(text: str) -> str:
    """Accent-stripped, casefolded text so 'Pagué', 'pague' and 'PAGUE' all match."""
    decomposed = unicodedata.normalize("NFD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return stripped.strip().casefold()


def _today(settings: Settings) -> date:
    return datetime.now(ZoneInfo(settings.timezone)).date()


def _canon_phone(raw: str, region: str) -> str:
    """Canonical E.164 if valid, else a digits-only fallback so comparison still works."""
    e164 = to_e164(raw, region)
    return e164 if e164 is not None else "+" + "".join(ch for ch in raw if ch.isdigit())


def _is_admin(phone_e164: str, settings: Settings) -> bool:
    region = settings.default_country
    allowed = {
        _canon_phone(p, region)
        for p in [*settings.admin_phones, *settings.super_admin_phones]
    }
    return _canon_phone(phone_e164, region) in allowed


def _is_super_admin(phone_e164: str, settings: Settings) -> bool:
    """Super admins approve client requests. If SUPER_ADMIN_PHONES is unset, every
    admin is a super admin (single-operator setups shouldn't need two env vars)."""
    region = settings.default_country
    pool = settings.super_admin_phones or settings.admin_phones
    return _canon_phone(phone_e164, region) in {_canon_phone(p, region) for p in pool}


def _super_admin_targets(settings: Settings) -> list[str]:
    region = settings.default_country
    pool = settings.super_admin_phones or settings.admin_phones
    return [_canon_phone(p, region) for p in pool]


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


def _parse_rate(text: str) -> float | None:
    cleaned = text.replace("%", "").replace(",", ".").strip()
    try:
        value = float(cleaned)
    except ValueError:
        return None
    if not math.isfinite(value) or value < 0 or value > 100:
        return None
    return value


def _parse_installments(text: str) -> int | None:
    cleaned = text.strip()
    if not cleaned.isdigit():
        return None
    value = int(cleaned)
    if value < 1 or value > 120:
        return None
    return value


_FREQ_WORDS = {
    "weekly": PaymentFrequency.SEMANAL,
    "every 15 days": PaymentFrequency.QUINCENAL,
    "monthly": PaymentFrequency.MENSUAL,
    "semanal": PaymentFrequency.SEMANAL,
    "semana": PaymentFrequency.SEMANAL,
    "cada semana": PaymentFrequency.SEMANAL,
    "quincenal": PaymentFrequency.QUINCENAL,
    "quincena": PaymentFrequency.QUINCENAL,
    "cada quincena": PaymentFrequency.QUINCENAL,
    "mensual": PaymentFrequency.MENSUAL,
    "mes": PaymentFrequency.MENSUAL,
    "cada mes": PaymentFrequency.MENSUAL,
}


def _parse_frequency(text: str) -> PaymentFrequency | None:
    return _FREQ_WORDS.get(_norm(text))


def _parse_due_date(text: str) -> date | None:
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            continue
    return None


def _parse_yes_no(text: str) -> bool | None:
    low = _norm(text)
    if low in {"si", "s", "yes", "y", "claro", "ok", "va", "sale"}:
        return True
    if low in {"no", "n", "nel", "nop"}:
        return False
    return None


def _reply(to: str, text: str) -> list[Outgoing]:
    return [Outgoing(to, text)]


# --- reminders as templates (deliverable outside the 24h window) ---
def _reminder_template(settings: Settings, due: date, today: date) -> str:
    if due < today:
        return settings.meta_template_overdue
    if due == today:
        return settings.meta_template_due
    return settings.meta_template_pre_due


def _reminder_text(settings: Settings, amount: float, due: date, name: str) -> str:
    messages = settings.messages
    today = _today(settings)
    if due < today:
        return messages.reminder_overdue(name, amount, due)
    if due == today:
        return messages.reminder_due(name, amount, due)
    return messages.reminder_pre_due(name, amount, due, (due - today).days)


def _next_payment(session: Session, loan: Loan) -> NextPayment:
    """The installment the customer actually owes next: the first one their approved payments
    haven't covered. For a single-payment loan that's the whole (interest-inclusive)
    total minus whatever they've already paid.

    Everything the customer sees — due date, amount, overdue banner, reminders — hangs
    off this, so paying an installment moves them forward. The fallback (all installments
    covered but the loan still open) can only happen transiently; it keeps the loan's own
    date so nothing downstream has to handle None.
    """
    assert loan.id is not None
    paid = crud.approved_paid_total(session, loan.id)
    nxt = loan_next_payment(loan, paid)
    if nxt is not None:
        return nxt
    rows = loan_schedule(loan)
    return NextPayment(number=rows[-1].number, due=rows[-1].due, amount=0.0)


def _reminder_outgoing(
    session: Session, settings: Settings, loan: Loan, cust: Customer
) -> Outgoing:
    """A customer-bound reminder that works even if the customer never wrote to us:
    carries the approved-template name + params for Meta, and the equivalent free-form
    text as the body/fallback for other providers."""
    messages = settings.messages
    nxt = _next_payment(session, loan)
    today = _today(settings)
    return Outgoing(
        to=cust.phone_e164,
        text=_reminder_text(settings, nxt.amount, nxt.due, cust.name),
        template=_reminder_template(settings, nxt.due, today),
        template_params=(cust.name, messages.fmt_money(nxt.amount), messages.fmt_date(nxt.due)),
    )


# --- entrypoint ---
def handle_message(
    session: Session, settings: Settings, msg: InboundMessage
) -> list[Outgoing]:
    messages = settings.messages
    if msg.from_me:
        return []
    sender = msg.sender_e164
    if sender is None:  # group chat or unparseable number — ignore
        return []

    text = msg.text.strip()
    state = crud.get_state(session, sender)
    if state is not None and _state_is_stale(state, datetime.now(UTC)):
        crud.clear_state(session, sender)
        state = None

    if _is_admin(sender, settings):
        if _norm(text) in {"exit", "salir"}:
            crud.clear_state(session, sender)
            return _reply(sender, messages["ABORTED"])
        if state is not None and state.flow == "as_client":
            customer = crud.find_customer_by_phone(session, sender)
            if customer is None:  # loan deleted mid-simulation
                crud.clear_state(session, sender)
                return _reply(sender, messages["AS_CLIENT_NOT_CUSTOMER"])
            return _client_engine(
                session, settings, sender, customer, state, text, flow="as_client"
            )
        if state is not None:
            return _continue_flow(session, settings, sender, state, text)
        return _start(session, settings, sender, text)

    customer = crud.find_customer_by_phone(session, sender)
    if customer is None:
        return _reply(sender, messages["NON_ADMIN"])
    if _norm(text) in {"exit", "salir"}:
        crud.clear_state(session, sender)
        state = None
        text = ""
    return _client_engine(session, settings, sender, customer, state, text, flow="client")


# =============================== ADMIN ENGINE ===============================
# Stored flow identifiers predate English commands. Translate only the command token
# so an argument (including a borrower's name) reaches the original flow intact.
_ADMIN_ALIASES = {
    "hello": "menu", "hi": "menu", "help": "menu", "new": "nuevo", "list": "lista",
    "schedule": "tabla", "remind": "recordar", "paid": "pagado", "interest": "interes",
    "pending": "pendientes", "approve": "aprobar", "reject": "rechazar",
    "cancel": "cancelar", "preview": "probar",
}


def _admin_command(word: str) -> str:
    command = _norm(word)
    return _ADMIN_ALIASES.get(command, command)


def _start(
    session: Session, settings: Settings, sender: str, text: str
) -> list[Outgoing]:
    messages = settings.messages
    parts = text.split(maxsplit=1)
    cmd = _admin_command(parts[0]) if parts else ""
    arg = parts[1].strip() if len(parts) > 1 else ""

    if cmd in {"menu", "ayuda", "hola", "start", "/start", "/menu"}:
        return _reply(sender, messages["MENU"])
    if cmd == "nuevo":
        crud.set_state(session, sender, "nuevo", "name", {})
        return _reply(sender, messages["ASK_NAME"])
    if cmd == "lista":
        return _render_list(session, settings, sender)
    if cmd == "pagado":
        return _begin_select(session, settings, sender, "pagado", arg, messages["ASK_REF_PAGADO"])
    if cmd == "cancelar":
        return _begin_select(
            session, settings, sender, "cancelar", arg, messages["ASK_REF_CANCELAR"])
    if cmd == "recordar":
        return _begin_select(
            session, settings, sender, "recordar", arg, messages["ASK_REF_RECORDAR"])
    if cmd == "tabla":
        return _begin_select(session, settings, sender, "tabla", arg, messages["ASK_REF_TABLA"])
    if cmd == "interes":
        return _start_interest(session, settings, sender, arg)
    if cmd == "pendientes":
        return _render_pending(session, settings, sender)
    if cmd in {"aprobar", "rechazar"}:
        return _decide_request(session, settings, sender, cmd, arg)
    if cmd == "probar":
        customer = crud.find_customer_by_phone(session, sender)
        if customer is None:
            return _reply(sender, messages["AS_CLIENT_NOT_CUSTOMER"])
        crud.set_state(session, sender, "as_client", "idle", {})
        return _reply(sender, messages["AS_CLIENT_ON"])
    return _reply(sender, messages["UNKNOWN"])


def _render_list(
    session: Session, settings: Settings, sender: str
) -> list[Outgoing]:
    messages = settings.messages
    rows = crud.list_active_loans(session)
    if not rows:
        return _reply(sender, messages["LIST_EMPTY"])
    today = _today(settings)
    lines = [messages.list_header()]
    for loan, cust in rows:
        assert loan.id is not None
        lines.append(
            messages.list_line(loan.id, cust.name, loan_total(loan), loan.due_date,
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
    messages = settings.messages
    matches = crud.find_active_loans_by_ref(session, ref)
    today = _today(settings)

    if not matches:
        crud.set_state(session, sender, flow, "ref", {})
        return _reply(sender, messages.not_found(ref))

    if len(matches) > 1:
        crud.set_state(session, sender, flow, "ref", {})
        lines = [
            messages.list_line(loan.id, cust.name, loan_total(loan), loan.due_date,  # type: ignore[arg-type]
                        loan.due_date < today)
            for loan, cust in matches
        ]
        return _reply(sender, messages.multiple_matches(lines))

    loan, cust = matches[0]
    assert loan.id is not None

    if flow == "recordar":
        crud.clear_state(session, sender)
        return [
            _reminder_outgoing(session, settings, loan, cust),
            Outgoing(sender, messages.reminder_sent(cust.name)),
        ]

    if flow == "tabla":
        crud.clear_state(session, sender)
        table = render_table(loan_schedule(loan), messages)
        return _reply(sender, messages.amortization_message(
            cust.name, loan_total(loan), loan.interest_rate, table))

    crud.set_state(session, sender, flow, "confirm",
                   {"loan_id": loan.id, "name": cust.name})
    if flow == "pagado":
        return _reply(sender, messages.confirm_paid(cust.name, loan_total(loan), loan.due_date))
    return _reply(sender, messages.confirm_cancel(cust.name, loan_total(loan), loan.due_date))


# --- interes (renegotiate the rate) ---
def _start_interest(
    session: Session, settings: Settings, sender: str, arg: str
) -> list[Outgoing]:
    messages = settings.messages
    tokens = arg.split()
    if len(tokens) < 2:
        return _reply(sender, messages["USAGE_INTERES"])
    rate = _parse_rate(tokens[-1])
    if rate is None:
        return _reply(sender, messages["BAD_INTEREST_CMD"])
    ref = " ".join(tokens[:-1])
    matches = crud.find_active_loans_by_ref(session, ref)
    if not matches:
        return _reply(sender, messages.not_found(ref))
    if len(matches) > 1:
        today = _today(settings)
        lines = [
            messages.list_line(loan.id, cust.name, loan_total(loan), loan.due_date,  # type: ignore[arg-type]
                        loan.due_date < today)
            for loan, cust in matches
        ]
        return _reply(sender, messages.multiple_matches(lines))
    loan, cust = matches[0]
    assert loan.id is not None
    new_total = total_with_interest(loan.principal, rate)
    crud.set_state(session, sender, "interes", "confirm",
                   {"loan_id": loan.id, "name": cust.name, "rate": rate})
    return _reply(sender, messages.confirm_interest(
        cust.name, loan.interest_rate, rate, new_total))


# --- pendientes / aprobar / rechazar ---
def _render_pending(session: Session, settings: Settings, sender: str) -> list[Outgoing]:
    messages = settings.messages
    payments = crud.pending_payments(session)
    arrangements = crud.pending_arrangements(session)
    if not payments and not arrangements:
        return _reply(sender, messages["PENDING_EMPTY"])
    lines = [messages.pending_header()]
    for payment, loan, cust in payments:
        assert payment.id is not None and loan.id is not None
        lines.append(messages.pending_payment_line(payment.id, cust.name, payment.amount, loan.id))
    for arrangement, loan, cust in arrangements:
        assert arrangement.id is not None and loan.id is not None
        lines.append(messages.pending_arrangement_line(
            arrangement.id, cust.name, arrangement.proposed_due_date, loan.id))
    lines.append(messages["PENDING_FOOTER"])
    return _reply(sender, "\n".join(lines))


def _decide_request(
    session: Session, settings: Settings, sender: str, cmd: str, arg: str
) -> list[Outgoing]:
    messages = settings.messages
    ref = _norm(arg)
    if not ref or len(ref) < 2 or ref[0] not in {"p", "a"} or not ref[1:].isdigit():
        return _reply(sender, messages["USAGE_APPROVE"])
    if not _is_super_admin(sender, settings):
        return _reply(sender, messages["ONLY_SUPER_ADMIN"])
    approved = cmd == "aprobar"
    status = ApprovalStatus.APPROVED if approved else ApprovalStatus.REJECTED
    entity_id = int(ref[1:])
    if ref[0] == "p":
        return _decide_payment(session, settings, sender, entity_id, status, ref)
    return _decide_arrangement(session, settings, sender, entity_id, status, ref)


def _decide_payment(
    session: Session, settings: Settings, sender: str, payment_id: int,
    status: ApprovalStatus, ref: str,
) -> list[Outgoing]:
    messages = settings.messages
    payment = crud.decide_payment(session, payment_id, status)
    if payment is None:
        return _reply(sender, messages.request_not_found(ref))
    loan = session.get(Loan, payment.loan_id)
    assert loan is not None and loan.id is not None
    cust = session.get(Customer, loan.customer_id)
    assert cust is not None

    if status is ApprovalStatus.REJECTED:
        return [
            Outgoing(sender, messages.payment_decided_admin(
                payment_id, cust.name, approved=False, balance=0.0, paid_off=False)),
            _client_update(settings, cust, messages.payment_rejected_client(payment.amount),
                           messages.update_param_payment_rejected(payment.amount),
                           _loan_balance(session, loan)),
        ]

    balance = _loan_balance(session, loan)
    paid_off = balance <= 0.005
    if paid_off:
        crud.set_loan_status(session, loan.id, LoanStatus.PAID)
        client_text = messages.payment_paid_off_client(payment.amount)
        param = messages.update_param_payment_paid_off(payment.amount)
    else:
        # Paying a installment moves the borrower to the next one: if that date hasn't
        # arrived, they're current again and the loan must stop being OVERDUE.
        if (loan.status is LoanStatus.OVERDUE
                and _next_payment(session, loan).due >= _today(settings)):
            crud.set_loan_status(session, loan.id, LoanStatus.ACTIVE)
        client_text = messages.payment_approved_client(payment.amount, balance)
        param = messages.update_param_payment_approved(payment.amount)
    return [
        Outgoing(sender, messages.payment_decided_admin(
            payment_id, cust.name, approved=True, balance=balance, paid_off=paid_off)),
        _client_update(settings, cust, client_text, param, balance),
    ]


def _decide_arrangement(
    session: Session, settings: Settings, sender: str, arrangement_id: int,
    status: ApprovalStatus, ref: str,
) -> list[Outgoing]:
    messages = settings.messages
    arrangement = crud.decide_arrangement(session, arrangement_id, status)
    if arrangement is None:
        return _reply(sender, messages.request_not_found(ref))
    loan = session.get(Loan, arrangement.loan_id)
    assert loan is not None and loan.id is not None
    cust = session.get(Customer, loan.customer_id)
    assert cust is not None
    proposed = arrangement.proposed_due_date

    if status is ApprovalStatus.APPROVED:
        # Moving the date un-overdues the loan when the new date is in the future.
        new_status = (
            LoanStatus.ACTIVE
            if loan.status is LoanStatus.OVERDUE and proposed >= _today(settings)
            else None
        )
        crud.update_loan_terms(session, loan.id, due_date=proposed, status=new_status)
        client_text = messages.arrangement_approved_client(proposed)
        param = messages.update_param_arrangement_approved(proposed)
    else:
        client_text = messages["ARRANGEMENT_REJECTED_CLIENT"]
        param = messages["UPDATE_PARAM_ARRANGEMENT_REJECTED"]
    return [
        Outgoing(sender, messages.arrangement_decided_admin(
            arrangement_id, cust.name, status is ApprovalStatus.APPROVED, proposed)),
        _client_update(settings, cust, client_text, param, _loan_balance(session, loan)),
    ]


def _client_update(
    settings: Settings, cust: Customer, text: str, param: str, balance: float
) -> Outgoing:
    """A decision notice bound for the client. Hours (or days) can pass between the
    client's request and the admin's ruling, so this may well land outside the 24h
    window — it goes as a template, with the richer free-form text as fallback."""
    messages = settings.messages
    return Outgoing(
        to=cust.phone_e164,
        text=text,
        template=settings.meta_template_update,
        template_params=(cust.name, param, messages.fmt_money(balance)),
    )


# --- continuing an active admin flow ---
def _continue_flow(
    session: Session, settings: Settings, sender: str, state: ConvState, text: str
) -> list[Outgoing]:
    messages = settings.messages
    draft = crud.load_draft(state)
    if state.flow == "nuevo":
        return _new_loan_flow(session, settings, sender, state.step, draft, text)
    if state.flow in {"pagado", "cancelar", "recordar", "tabla"}:
        if state.step == "ref":
            # The suggestion to list loans used to be swallowed
            # as another reference and fail forever. Navigation words win over refs.
            nav = _admin_command(text)
            if nav == "lista":
                return _render_list(session, settings, sender)
            if nav in {"menu", "ayuda"}:
                crud.clear_state(session, sender)
                return _reply(sender, messages["MENU"])
            return _resolve_ref(session, settings, sender, state.flow, text)
        if state.step == "confirm":
            return _confirm_action(session, settings, sender, state.flow, draft, text)
    if state.flow == "interes" and state.step == "confirm":
        return _confirm_interest(session, settings, sender, draft, text)
    crud.clear_state(session, sender)
    return _reply(sender, messages["UNKNOWN"])


def _new_loan_flow(
    session: Session, settings: Settings, sender: str, step: str,
    draft: dict[str, object], text: str,
) -> list[Outgoing]:
    messages = settings.messages
    if step == "name":
        name = text.strip()
        if not name:
            return _reply(sender, messages["ASK_NAME"])
        draft["name"] = name
        crud.set_state(session, sender, "nuevo", "phone", draft)
        return _reply(sender, messages["ASK_PHONE"])

    if step == "phone":
        e164 = to_e164(text, settings.default_country)
        if e164 is None:
            return _reply(sender, messages["BAD_PHONE"])
        draft["phone"] = e164
        crud.set_state(session, sender, "nuevo", "amount", draft)
        return _reply(sender, messages["ASK_AMOUNT"])

    if step == "amount":
        amount = _parse_amount(text)
        if amount is None:
            return _reply(sender, messages["BAD_AMOUNT"])
        draft["amount"] = amount
        crud.set_state(session, sender, "nuevo", "interest", draft)
        return _reply(sender, messages.ask_interest(settings.default_interest_rate))

    if step == "interest":
        if _norm(text) in {"ok", "yes", "si", "va", "sale", "default"}:
            rate = settings.default_interest_rate
        else:
            parsed = _parse_rate(text)
            if parsed is None:
                return _reply(sender, messages["BAD_INTEREST"])
            rate = parsed
        draft["rate"] = rate
        crud.set_state(session, sender, "nuevo", "installments", draft)
        return _reply(sender, messages["ASK_INSTALLMENTS"])

    if step == "installments":
        if _norm(text) in {"ok", "1", "one", "single", "uno", "unico"}:
            count = 1
        else:
            parsed_count = _parse_installments(text)
            if parsed_count is None:
                return _reply(sender, messages["BAD_INSTALLMENTS"])
            count = parsed_count
        draft["installments"] = count
        if count == 1:
            draft["frequency"] = PaymentFrequency.UNICO.value
            crud.set_state(session, sender, "nuevo", "due", draft)
            return _reply(sender, messages["ASK_DUE"])
        crud.set_state(session, sender, "nuevo", "frequency", draft)
        return _reply(sender, messages["ASK_FREQUENCY"])

    if step == "frequency":
        freq = _parse_frequency(text)
        if freq is None:
            return _reply(sender, messages["BAD_FREQUENCY"])
        draft["frequency"] = freq.value
        crud.set_state(session, sender, "nuevo", "due", draft)
        return _reply(sender, messages["ASK_DUE"])

    if step == "due":
        due = _parse_due_date(text)
        if due is None:
            return _reply(sender, messages["BAD_DATE"])
        # Past dates are ALLOWED: real portfolios include already-overdue loans
        # that still need to be recorded.
        draft["due"] = due.isoformat()
        crud.set_state(session, sender, "nuevo", "confirm", draft)
        amount = float(draft["amount"])  # type: ignore[arg-type]
        rate = float(draft.get("rate", 0.0))  # type: ignore[arg-type]
        count = int(draft.get("installments", 1))  # type: ignore[call-overload]
        freq = PaymentFrequency(str(draft.get("frequency", "unico")))
        rows = schedule(amount, rate, count, freq, due)
        return _reply(sender, messages.confirm_new_loan(
            name=str(draft["name"]),
            phone=str(draft["phone"]),
            amount=amount,
            rate=rate,
            total=total_with_interest(amount, rate),
            installments=count,
            frequency=freq,
            installment_amount=rows[0].amount,
            due=due,
            already_overdue=due < _today(settings),
        ))

    if step == "confirm":
        ans = _parse_yes_no(text)
        if ans is None:
            return _reply(sender, messages["ASK_YES_NO"])
        if not ans:
            crud.clear_state(session, sender)
            return _reply(sender, messages["NOT_CONFIRMED"])
        due = date.fromisoformat(str(draft["due"]))
        overdue = due < _today(settings)
        customer = crud.get_or_create_customer(
            session, str(draft["name"]), str(draft["phone"]))
        assert customer.id is not None
        loan = crud.create_loan(
            session,
            customer.id,
            float(draft["amount"]),  # type: ignore[arg-type]
            due,
            interest_rate=float(draft.get("rate", 0.0)),  # type: ignore[arg-type]
            installments=int(draft.get("installments", 1)),  # type: ignore[call-overload]
            frequency=PaymentFrequency(str(draft.get("frequency", "unico"))),
            status=LoanStatus.OVERDUE if overdue else LoanStatus.ACTIVE,
        )
        crud.clear_state(session, sender)
        ack = (messages["LOAN_CREATED_OVERDUE"] if overdue
               else messages.loan_created(settings.pre_due_days))
        # Instant first contact: the customer gets their reminder right now, as a
        # template (they've never written to us, so free-form would die with 131047).
        return [
            Outgoing(sender, ack),
            _reminder_outgoing(session, settings, loan, customer),
        ]

    crud.clear_state(session, sender)
    return _reply(sender, messages["UNKNOWN"])


def _confirm_action(
    session: Session, settings: Settings, sender: str, flow: str,
    draft: dict[str, object], text: str,
) -> list[Outgoing]:
    messages = settings.messages
    ans = _parse_yes_no(text)
    if ans is None:
        return _reply(sender, messages["ASK_YES_NO"])
    name = str(draft.get("name", ""))
    loan_id = int(draft["loan_id"])  # type: ignore[call-overload]
    if not ans:
        crud.clear_state(session, sender)
        return _reply(sender, messages["ABORTED"])
    if flow == "pagado":
        crud.set_loan_status(session, loan_id, LoanStatus.PAID)
        crud.clear_state(session, sender)
        return _reply(sender, messages.paid_done(name))
    crud.set_loan_status(session, loan_id, LoanStatus.CANCELLED)
    crud.clear_state(session, sender)
    return _reply(sender, messages.cancel_done(name))


def _confirm_interest(
    session: Session, settings: Settings, sender: str,
    draft: dict[str, object], text: str,
) -> list[Outgoing]:
    messages = settings.messages
    ans = _parse_yes_no(text)
    if ans is None:
        return _reply(sender, messages["ASK_YES_NO"])
    if not ans:
        crud.clear_state(session, sender)
        return _reply(sender, messages["ABORTED"])
    loan_id = int(draft["loan_id"])  # type: ignore[call-overload]
    rate = float(draft["rate"])  # type: ignore[arg-type]
    name = str(draft.get("name", ""))
    loan = crud.update_loan_terms(session, loan_id, interest_rate=rate)
    crud.clear_state(session, sender)
    if loan is None:
        return _reply(sender, messages.not_found(f"#{loan_id}"))
    done = messages.interest_done(name, rate, loan_total(loan))
    # Lowering the rate can drop the total below what's already been paid: settle the
    # loan here, or it would keep being chased for a debt that no longer exists.
    if loan.status in {LoanStatus.ACTIVE, LoanStatus.OVERDUE} \
            and _loan_balance(session, loan) <= 0.005:
        crud.set_loan_status(session, loan_id, LoanStatus.PAID)
        return _reply(sender, f"{done}\n\n{messages.interest_paid_off(name)}")
    return _reply(sender, done)


# =============================== CLIENT ENGINE ===============================
# `flow` is "client" for real customers and "as_client" for an admin simulating
# their own customer record (command `probar`). Both share the same step machine;
# the only difference is what "done" means: as_client stays in simulation, a real
# client's state is simply cleared.
def _client_idle(session: Session, sender: str, flow: str) -> None:
    if flow == "as_client":
        crud.set_state(session, sender, "as_client", "idle", {})
    else:
        crud.clear_state(session, sender)


def _client_engine(
    session: Session, settings: Settings, sender: str, customer: Customer,
    state: ConvState | None, text: str, flow: str,
) -> list[Outgoing]:
    messages = settings.messages
    assert customer.id is not None
    loans = crud.loans_for_customer(session, customer.id)

    in_substep = state is not None and state.flow == flow and state.step not in {"", "idle"}
    if in_substep:
        assert state is not None
        return _client_continue(
            session, settings, sender, customer, loans, state, text, flow)

    if not loans:
        return _reply(sender, messages.client_no_loans(customer.name))

    # Intent parsing — order matters: "arreglo de pago" contains "pago", so
    # arrangement keywords are checked before payment ones.
    t = _norm(text)
    if t in {"balance", "statement"} or "saldo" in t or "debo" in t or "estado" in t:
        return _client_dispatch(session, settings, sender, customer, loans, "saldo", flow)
    if t == "schedule" or "tabla" in t or "tabulador" in t or "plan" in t:
        return _client_dispatch(session, settings, sender, customer, loans, "tabla", flow)
    if t == "arrangement" or "arregl" in t or "acuerd" in t or "prorrog" in t or "fecha" in t:
        return _client_dispatch(session, settings, sender, customer, loans, "arreglo", flow)
    payment_words = {"paid", "i paid", "payment", "pago", "ya pago", "deposite", "ya deposite"}
    if "pagu" in t or "abon" in t or t in payment_words:
        return _client_dispatch(session, settings, sender, customer, loans, "pague", flow)

    loan = loans[0]
    assert loan.id is not None
    balance = _loan_balance(session, loan)
    nxt = _next_payment(session, loan)
    return _reply(sender, messages.client_menu(
        customer.name, balance, nxt.due, nxt.due < _today(settings)))


def _loan_balance(session: Session, loan: Loan) -> float:
    """What's still owed, never below zero: renegotiating the rate downwards can leave
    approved payments above the new total, and nobody should be shown a negative debt."""
    assert loan.id is not None
    return max(0.0, round(loan_total(loan) - crud.approved_paid_total(session, loan.id), 2))


def _client_dispatch(
    session: Session, settings: Settings, sender: str, customer: Customer,
    loans: list[Loan], action: str, flow: str,
) -> list[Outgoing]:
    """Run `action` if there's exactly one loan; otherwise ask which loan first."""
    messages = settings.messages
    if len(loans) == 1:
        return _client_run(session, settings, sender, customer, loans[0], action, flow)
    lines = [
        messages["pick_line"].format(
            index=i, amount=messages.fmt_money(loan_total(loan)),
            due=messages.fmt_date(loan.due_date))
        for i, loan in enumerate(loans, start=1)
    ]
    crud.set_state(session, sender, flow, "pick",
                   {"action": action, "loan_ids": [loan.id for loan in loans]})
    return _reply(sender, messages.client_pick_loan(lines))


def _client_run(
    session: Session, settings: Settings, sender: str, customer: Customer,
    loan: Loan, action: str, flow: str,
) -> list[Outgoing]:
    messages = settings.messages
    assert loan.id is not None
    today = _today(settings)

    if action == "saldo":
        pending_amount = round(sum(
            p.amount for p, pl, _ in crud.pending_payments(session) if pl.id == loan.id
        ), 2)
        _client_idle(session, sender, flow)
        nxt = _next_payment(session, loan)
        return _reply(sender, messages.client_statement(
            name=customer.name,
            total=loan_total(loan),
            paid=crud.approved_paid_total(session, loan.id),
            balance=_loan_balance(session, loan),
            pending_amount=pending_amount,
            due=nxt.due,
            overdue=nxt.due < today,
        ))

    if action == "tabla":
        _client_idle(session, sender, flow)
        table = render_table(loan_schedule(loan), messages)
        return _reply(sender, messages.amortization_message(
            customer.name, loan_total(loan), loan.interest_rate, table))

    if action == "pague":
        crud.set_state(session, sender, flow, "pago_amount", {"loan_id": loan.id})
        return _reply(sender, messages["ASK_PAYMENT_AMOUNT"])

    # action == "arreglo"
    crud.set_state(session, sender, flow, "arreglo_date", {"loan_id": loan.id})
    return _reply(sender, messages["ASK_ARRANGEMENT_DATE"])


def _client_continue(
    session: Session, settings: Settings, sender: str, customer: Customer,
    loans: list[Loan], state: ConvState, text: str, flow: str,
) -> list[Outgoing]:
    messages = settings.messages
    draft = crud.load_draft(state)
    step = state.step

    if step == "pick":
        raw_ids = draft.get("loan_ids", [])  # JSON round-trip: type it defensively
        loan_ids = [int(x) for x in raw_ids] if isinstance(raw_ids, list) else []
        choice = text.strip().rstrip(")")
        if not choice.isdigit() or not (1 <= int(choice) <= len(loan_ids)):
            lines = [
                messages["pick_retry"].format(index=i, id=loan_id)
                for i, loan_id in enumerate(loan_ids, start=1)
            ]
            return _reply(sender, messages.client_pick_loan(lines))
        loan = session.get(Loan, loan_ids[int(choice) - 1])
        if loan is None:
            _client_idle(session, sender, flow)
            return _reply(sender, messages["CLIENT_UNKNOWN"])
        return _client_run(
            session, settings, sender, customer, loan, str(draft.get("action", "saldo")),
            flow)

    if step == "pago_amount":
        amount = _parse_amount(text)
        if amount is None:
            return _reply(sender, messages["BAD_AMOUNT"])
        draft["amount"] = amount
        crud.set_state(session, sender, flow, "pago_confirm", draft)
        return _reply(sender, messages.confirm_payment_report(amount))

    if step == "pago_confirm":
        ans = _parse_yes_no(text)
        if ans is None:
            return _reply(sender, messages["ASK_YES_NO"])
        _client_idle(session, sender, flow)
        if not ans:
            return _reply(sender, messages["CLIENT_UNKNOWN"])
        loan_id = int(draft["loan_id"])  # type: ignore[call-overload]
        amount = float(draft["amount"])  # type: ignore[arg-type]
        payment = crud.create_payment(session, loan_id, amount, reported_by=sender)
        assert payment.id is not None
        loan = session.get(Loan, loan_id)
        balance = _loan_balance(session, loan) if loan is not None else 0.0
        out = [Outgoing(sender, messages.payment_reported_client(amount))]
        for admin in _super_admin_targets(settings):
            out.append(Outgoing(admin, messages.payment_request_admin(
                payment.id, customer.name, amount, loan_id, balance)))
        return out

    if step == "arreglo_date":
        proposed = _parse_due_date(text)
        if proposed is None:
            return _reply(sender, messages["BAD_DATE"])
        if proposed < _today(settings):
            return _reply(sender, messages["ARRANGEMENT_DATE_PAST"])
        draft["proposed"] = proposed.isoformat()
        crud.set_state(session, sender, flow, "arreglo_confirm", draft)
        return _reply(sender, messages.confirm_arrangement_client(proposed))

    if step == "arreglo_confirm":
        ans = _parse_yes_no(text)
        if ans is None:
            return _reply(sender, messages["ASK_YES_NO"])
        _client_idle(session, sender, flow)
        if not ans:
            return _reply(sender, messages["CLIENT_UNKNOWN"])
        loan_id = int(draft["loan_id"])  # type: ignore[call-overload]
        proposed = date.fromisoformat(str(draft["proposed"]))
        arrangement = crud.create_arrangement(
            session, loan_id, proposed, reported_by=sender)
        assert arrangement.id is not None
        out = [Outgoing(sender, messages.arrangement_reported_client(proposed))]
        for admin in _super_admin_targets(settings):
            out.append(Outgoing(admin, messages.arrangement_request_admin(
                arrangement.id, customer.name, proposed, loan_id, note=None)))
        return out

    _client_idle(session, sender, flow)
    return _reply(sender, messages["CLIENT_UNKNOWN"])
