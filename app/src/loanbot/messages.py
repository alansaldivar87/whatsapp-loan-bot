"""Shared formatting for the English and Mexican Spanish message catalogs."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import date
from importlib.resources import files
from typing import Literal

from loanbot.models import PaymentFrequency

Language = Literal["en_US", "es_MX"]


@dataclass(frozen=True)
class Messages:
    language: Language
    strings: dict[str, str]

    def __getitem__(self, key: str) -> str:
        return self.strings[key]

    def fmt_date(self, d: date) -> str:
        return d.isoformat() if self.language == "en_US" else d.strftime("%d/%m/%Y")

    @staticmethod
    def fmt_money(amount: float, currency: str = "MXN") -> str:
        if math.isfinite(amount) and amount == int(amount):
            return f"${amount:,.0f} {currency}"
        return f"${amount:,.2f} {currency}"

    def confirm_new_loan(
        self,
        name: str,
        phone: str,
        amount: float,
        rate: float,
        total: float,
        installments: int,
        frequency: PaymentFrequency,
        installment_amount: float,
        due: date,
        already_overdue: bool,
    ) -> str:
        principal = self.fmt_money(amount)
        plan = [
            f"💵 {principal} + {rate:g}% = *{self.fmt_money(total)}*"
            if rate > 0
            else self["no_interest"].format(amount=principal)
        ]
        if installments > 1:
            plan.append(
                self["installments"].format(
                    count=installments,
                    amount=self.fmt_money(installment_amount),
                    frequency=self[frequency.value],
                    due=self.fmt_date(due),
                )
            )
        else:
            plan.append(self["due"].format(due=self.fmt_date(due)))
        if already_overdue:
            plan.append(self["overdue_warning"])
        return self["confirm_new"].format(name=name, phone=phone, plan="\n".join(plan))

    def list_line(self, loan_id: int, name: str, amount: float, due: date, overdue: bool) -> str:
        return self["list_line"].format(
            id=loan_id,
            name=name,
            amount=self.fmt_money(amount),
            due=self.fmt_date(due),
            flag=self["overdue_flag"] if overdue else "",
        )

    def amortization_message(self, name: str, total: float, rate: float, table: str) -> str:
        interest = self["rate_label"].format(rate=rate) if rate > 0 else ""
        return self["schedule"].format(
            name=name, amount=self.fmt_money(total), interest=interest, table=table
        )

    def payment_decided_admin(
        self, payment_id: int, client: str, approved: bool, balance: float, paid_off: bool
    ) -> str:
        key = "payment_declined"
        if approved:
            key = "payment_closed" if paid_off else "payment_accepted"
        return self[key].format(id=payment_id, name=client, balance=self.fmt_money(balance))

    def arrangement_decided_admin(
        self, arrangement_id: int, client: str, approved: bool, proposed: date
    ) -> str:
        key = "arrangement_accepted" if approved else "arrangement_declined"
        return self[key].format(id=arrangement_id, name=client, due=self.fmt_date(proposed))

    def client_menu(self, name: str, balance: float, due: date, overdue: bool) -> str:
        state = self["menu_overdue" if overdue else "menu_next"].format(due=self.fmt_date(due))
        return self["client_menu"].format(name=name, balance=self.fmt_money(balance), state=state)

    def client_statement(
        self,
        name: str,
        total: float,
        paid: float,
        balance: float,
        pending_amount: float,
        due: date,
        overdue: bool,
    ) -> str:
        lines = [
            self["statement"].format(
                name=name, total=self.fmt_money(total), paid=self.fmt_money(paid)
            )
        ]
        if pending_amount > 0:
            lines.append(self["statement_pending"].format(amount=self.fmt_money(pending_amount)))
        lines.append(self["statement_balance"].format(amount=self.fmt_money(balance)))
        lines.append(
            self["statement_overdue" if overdue else "statement_next"].format(
                due=self.fmt_date(due)
            )
        )
        return "\n".join(lines)

    def ask_interest(self, default_rate: float) -> str:
        return self["ask_interest"].format(rate=default_rate)

    def loan_created(self, pre_due_days: int) -> str:
        return self["loan_created"].format(days=pre_due_days)

    def list_header(self) -> str:
        return self["list_header"]

    def not_found(self, ref: str) -> str:
        return self["not_found"].format(ref=ref)

    def multiple_matches(self, lines: list[str]) -> str:
        return self["multiple_matches"].format(lines="\n".join(lines))

    def confirm_paid(self, name: str, amount: float, due: date) -> str:
        return self["confirm_paid"].format(
            name=name, amount=self.fmt_money(amount), due=self.fmt_date(due)
        )

    def confirm_cancel(self, name: str, amount: float, due: date) -> str:
        return self["confirm_cancel"].format(
            name=name, amount=self.fmt_money(amount), due=self.fmt_date(due)
        )

    def paid_done(self, name: str) -> str:
        return self["paid_done"].format(name=name)

    def cancel_done(self, name: str) -> str:
        return self["cancel_done"].format(name=name)

    def reminder_sent(self, name: str) -> str:
        return self["reminder_sent"].format(name=name)

    def confirm_interest(
        self, name: str, old_rate: float, new_rate: float, new_total: float
    ) -> str:
        return self["confirm_interest"].format(
            name=name, old=old_rate, new=new_rate, total=self.fmt_money(new_total)
        )

    def interest_done(self, name: str, new_rate: float, new_total: float) -> str:
        return self["interest_done"].format(
            name=name, rate=new_rate, total=self.fmt_money(new_total)
        )

    def interest_paid_off(self, name: str) -> str:
        return self["interest_paid_off"].format(name=name)

    def pending_header(self) -> str:
        return self["pending_header"]

    def pending_payment_line(
        self, payment_id: int, client: str, amount: float, loan_id: int
    ) -> str:
        return self["pending_payment"].format(
            id=payment_id, name=client, amount=self.fmt_money(amount), loan=loan_id
        )

    def pending_arrangement_line(
        self, arrangement_id: int, client: str, proposed: date, loan_id: int
    ) -> str:
        return self["pending_arrangement"].format(
            id=arrangement_id, name=client, due=self.fmt_date(proposed), loan=loan_id
        )

    def request_not_found(self, ref: str) -> str:
        return self["request_not_found"].format(ref=ref)

    def payment_request_admin(
        self, payment_id: int, client: str, amount: float, loan_id: int, balance: float
    ) -> str:
        return self["payment_request"].format(
            id=payment_id,
            name=client,
            amount=self.fmt_money(amount),
            loan=loan_id,
            balance=self.fmt_money(balance),
        )

    def arrangement_request_admin(
        self, arrangement_id: int, client: str, proposed: date, loan_id: int, note: str | None
    ) -> str:
        return self["arrangement_request"].format(
            id=arrangement_id,
            name=client,
            due=self.fmt_date(proposed),
            loan=loan_id,
            note=f"\n📝 «{note}»" if note else "",
        )

    def reminder_pre_due(self, name: str, amount: float, due: date, days: int) -> str:
        return self["reminder_pre"].format(
            name=name, amount=self.fmt_money(amount), due=self.fmt_date(due), days=days
        )

    def reminder_due(self, name: str, amount: float, due: date) -> str:
        return self["reminder_due"].format(
            name=name, amount=self.fmt_money(amount), due=self.fmt_date(due)
        )

    def reminder_overdue(self, name: str, amount: float, due: date) -> str:
        return self["reminder_overdue"].format(
            name=name, amount=self.fmt_money(amount), due=self.fmt_date(due)
        )

    def client_no_loans(self, name: str) -> str:
        return self["client_no_loans"].format(name=name)

    def confirm_payment_report(self, amount: float) -> str:
        return self["confirm_payment"].format(amount=self.fmt_money(amount))

    def payment_reported_client(self, amount: float) -> str:
        return self["payment_reported"].format(amount=self.fmt_money(amount))

    def payment_approved_client(self, amount: float, balance: float) -> str:
        return self["payment_approved"].format(
            amount=self.fmt_money(amount), balance=self.fmt_money(balance)
        )

    def payment_paid_off_client(self, amount: float) -> str:
        return self["payment_paid_off"].format(amount=self.fmt_money(amount))

    def payment_rejected_client(self, amount: float) -> str:
        return self["payment_rejected"].format(amount=self.fmt_money(amount))

    def confirm_arrangement_client(self, proposed: date) -> str:
        return self["confirm_arrangement"].format(due=self.fmt_date(proposed))

    def arrangement_reported_client(self, proposed: date) -> str:
        return self["arrangement_reported"].format(due=self.fmt_date(proposed))

    def arrangement_approved_client(self, proposed: date) -> str:
        return self["arrangement_approved"].format(due=self.fmt_date(proposed))

    def update_param_payment_approved(self, amount: float) -> str:
        return self["param_approved"].format(amount=self.fmt_money(amount))

    def update_param_payment_paid_off(self, amount: float) -> str:
        return self["param_paid_off"].format(amount=self.fmt_money(amount))

    def update_param_payment_rejected(self, amount: float) -> str:
        return self["param_rejected"].format(amount=self.fmt_money(amount))

    def update_param_arrangement_approved(self, proposed: date) -> str:
        return self["param_arrangement"].format(due=self.fmt_date(proposed))

    def client_pick_loan(self, lines: list[str]) -> str:
        return self["pick"].format(lines="\n".join(lines))


def _load(language: Language) -> Messages:
    path = files("loanbot").joinpath(f"messages_{language.lower()}.json")
    return Messages(language, json.loads(path.read_text(encoding="utf-8")))


ENGLISH = _load("en_US")
SPANISH = _load("es_MX")


def messages_for(language: Language) -> Messages:
    return SPANISH if language == "es_MX" else ENGLISH
