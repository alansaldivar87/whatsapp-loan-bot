"""Interest and amortization math + the WhatsApp "tabulador" rendering.

Money convention of the informal-lending world this bot serves: *simple* interest
over the whole term — "te presto $1,000 al 10%" means the borrower pays back
$1,100, full stop. No compounding, no APR. The total is split into N equal cuotas
(installments) spaced weekly / every 15 days / monthly.

Everything works in integer cents internally so cuotas always add up to the total
exactly (the last cuota absorbs the rounding remainder — never the first, so early
payments are round numbers).

The schedule is *derived* from the Loan row (principal, rate, installments,
frequency, first due date) and never stored: changing the rate or the date after a
renegotiation automatically reshapes the table with zero migration cost.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from loanbot.models import Loan, PaymentFrequency


def total_with_interest(principal: float, interest_rate: float) -> float:
    """Total owed: principal plus simple interest, in pesos rounded to cents."""
    return round(principal * (1 + interest_rate / 100), 2)


def add_months(day: date, months: int) -> date:
    """Same day-of-month `months` ahead, clamped to the target month's last day
    (Jan 31 + 1 month -> Feb 28/29). Stdlib-only on purpose."""
    month_index = day.month - 1 + months
    year = day.year + month_index // 12
    month = month_index % 12 + 1
    # clamp: walk back from day-of-month until the date exists. Days <= 28 always
    # exist, so the loop only runs for 29/30/31 and the fallback keeps the day as-is.
    for dom in range(day.day, 28, -1):
        try:
            return date(year, month, dom)
        except ValueError:
            continue
    return date(year, month, min(day.day, 28))


def _nth_due_date(first_due: date, frequency: PaymentFrequency, n: int) -> date:
    """Due date of cuota #(n+1), n starting at 0."""
    if n == 0 or frequency is PaymentFrequency.UNICO:
        return first_due
    if frequency is PaymentFrequency.SEMANAL:
        return first_due + timedelta(weeks=n)
    if frequency is PaymentFrequency.QUINCENAL:
        return first_due + timedelta(days=15 * n)
    return add_months(first_due, n)


@dataclass(frozen=True)
class Installment:
    number: int          # 1-based cuota number
    due: date
    amount: float        # this cuota, in pesos
    balance_after: float # what remains owed after paying it


def schedule(
    principal: float,
    interest_rate: float,
    installments: int,
    frequency: PaymentFrequency,
    first_due: date,
) -> list[Installment]:
    """The full payment plan. installments < 1 is treated as 1."""
    count = max(1, installments)
    total_cents = round(total_with_interest(principal, interest_rate) * 100)
    base_cents = total_cents // count
    rows: list[Installment] = []
    remaining = total_cents
    for i in range(count):
        cuota = base_cents if i < count - 1 else remaining  # last absorbs rounding
        remaining -= cuota
        rows.append(
            Installment(
                number=i + 1,
                due=_nth_due_date(first_due, frequency, i),
                amount=cuota / 100,
                balance_after=remaining / 100,
            )
        )
    return rows


@dataclass(frozen=True)
class NextPayment:
    number: int    # cuota number this belongs to (1-based)
    due: date
    amount: float  # what's still owed on it — the *whole* cuota unless partially paid


def next_unpaid(rows: list[Installment], paid: float) -> NextPayment | None:
    """The first cuota that `paid` (total approved payments) hasn't covered yet.

    This is what makes a loan in installments behave: once cuota 1 is approved the
    borrower's next due date moves to cuota 2, so they stop being reminded — and
    marked overdue — for money they already paid. ``None`` means everything owed is
    covered (the loan should be marked PAID).
    """
    cumulative = 0.0
    for row in rows:
        cumulative = round(cumulative + row.amount, 2)
        still_owed = round(cumulative - paid, 2)
        if still_owed > 0.005:
            return NextPayment(number=row.number, due=row.due, amount=still_owed)
    return None


def loan_next_payment(loan: Loan, paid: float) -> NextPayment | None:
    return next_unpaid(loan_schedule(loan), paid)


def loan_schedule(loan: Loan) -> list[Installment]:
    return schedule(
        loan.principal, loan.interest_rate, loan.installments,
        loan.frequency, loan.due_date,
    )


def loan_total(loan: Loan) -> float:
    return total_with_interest(loan.principal, loan.interest_rate)


# --------------------------------------------------------------- WhatsApp rendering
def _money(amount: float) -> str:
    """Compact money for table cells: no currency suffix, always cents."""
    return f"${amount:,.2f}"


def render_table(rows: list[Installment]) -> str:
    """Monospace tabulador for WhatsApp (wrapped in ``` by the caller's message).

    Kept narrow (~28 chars) so it doesn't wrap on a phone screen:

    #  Fecha     Cuota    Saldo
    1  05/08/26  $550.00  $550.00
    2  05/09/26  $550.00  $0.00
    """
    header = ("#", "Fecha", "Cuota", "Saldo")
    body = [
        (
            str(r.number),
            r.due.strftime("%d/%m/%y"),
            _money(r.amount),
            _money(r.balance_after),
        )
        for r in rows
    ]
    widths = [
        max(len(col[i]) for col in [header, *body])
        for i in range(len(header))
    ]
    lines = []
    for col in [header, *body]:
        num, fecha, cuota, saldo = (
            col[0].ljust(widths[0]),
            col[1].ljust(widths[1]),
            col[2].rjust(widths[2]),
            col[3].rjust(widths[3]),
        )
        lines.append(f"{num}  {fecha}  {cuota}  {saldo}")
    return "\n".join(lines)
