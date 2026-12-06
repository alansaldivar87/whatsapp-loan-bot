# Lending from chat

Use the console demo for personal lending. Each installation has one ledger. The administrator enters loans, and each borrower can see their own account. The owner decides which reported payments and date changes to accept.

## Record a loan

Type `new`. Enter the borrower's name, WhatsApp number with its country code, and the amount in Mexican pesos. Enter the simple interest rate for the whole loan, or type `ok` to use the configured default. Enter the number of payments. For more than one, choose `weekly`, `every 15 days`, or `monthly`. Enter the first due date and check the summary before replying `yes`. Type `exit` to discard the draft.

For example, lending 1,000 MXN at 10% across two payments produces two installments of 550 MXN. Use `list` to find the loan number and `schedule 1` to see each due date and the balance after each scheduled payment.

## Manage the portfolio

- `interest 1 5` shows the effect of changing loan 1 to 5%. Confirm to apply it.
- `remind 1` requests a reminder for the next unpaid installment. Registering a loan also requests an initial reminder.
- `paid 1` marks the whole loan paid after confirmation. A borrower reporting a partial payment uses their own `paid` command.
- `cancel 1` asks for confirmation before taking the loan out of the active portfolio.

To try the borrower view as an admin, register a demo loan to your own configured demo number, type `preview`, and type `exit` when finished.

## Report and review a payment

A registered borrower sends `balance` to see the loan total, approved payments, pending payments, and remaining balance. To report a payment, send `paid`, enter the amount, and confirm. For a new due date, send `arrangement`, enter the proposed date, and confirm. If several loans match, choose the loan first.

The owner receives a request ID. Send `pending` to find it again. Use `approve p1` or `reject p1` for a payment, and `approve a1` or `reject a1` for an arrangement. Only approved payments reduce the balance. The borrower receives a decision notice.

## Language, dates, and reminders

The owner can set `BOT_LANGUAGE=es_MX` for Mexican Spanish replies and `en_US` for English. Commands in either language work in both modes. Spanish speakers can use `nuevo`, `saldo`, `pagué`, `arreglo`, `aprobar`, `rechazar`, and `salir`. The README lists every command pair. English prompts use ISO dates, and Spanish prompts use day/month/year.

A monthly installment falls on the same day of the month, or the last day of a shorter month. An approved payment can cover some or all of an installment. Reminders follow the next unpaid installment. An overdue loan stays in the portfolio until it is settled or canceled.

If a name matches several loans, use the number shown by `list`. If a conversation expires, start the command again. For installation or delivery problems, the operator can check `/health` and the configured provider.

[Command reference](../README.md#commands) · [Operator guide](DEPLOY.md)
