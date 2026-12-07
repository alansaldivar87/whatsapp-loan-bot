# Architecture

Each installation runs one portfolio. Administrators and borrowers share a chat interface and have different permissions. The database stores those records for that installation.

```mermaid
flowchart LR
    A[Lender or borrower] <--> W[WhatsApp provider]
    W -->|HTTPS webhook| F[FastAPI]
    F --> C[Command engine]
    C <--> D[(Loan database)]
    S[Daily scheduler] --> R[Reminder planner and runner]
    R <--> D
    C --> O[Outgoing messages]
    R --> O
    O --> W
```

## Incoming messages

The webhook verifies Meta signatures against the raw request body or checks the configured Evolution token for legacy events. The Meta provider rejects other payload shapes. The parser normalizes the sender to E.164, handles legacy Mexican mobile identifiers, and skips non-actionable events.

The command engine checks the sender's role and resumes their conversation state. Both languages route to the same actions. Locale catalogs provide prompts, decisions, and reminder text. The sender adapter delivers free-form messages or a configured template with positional parameters. The console adapter records simulated sends locally.

## Ledger

| Record | Purpose |
| --- | --- |
| Customer | Borrower name and normalized phone number |
| Loan | Principal, simple interest, installment count and frequency, first due date, status |
| Payment | Reported amount, loan, and approval status |
| Arrangement | Proposed due date and approval status |
| ConvState | Current flow, step, draft fields, and update time per sender |
| ReminderLog | Unique claim for one loan, reminder kind, and local date |

The amortization code derives installments from the loan. It calculates in cents and assigns any rounding remainder to the last installment. Approved payments determine the next unpaid installment. Changing the rate or first due date recalculates the schedule.

## Daily delivery

APScheduler calls the reminder runner at the configured local hour. The planner selects pre-due, due, and overdue installments using an explicit date. The runner claims a unique database row before sending and releases the claim after an immediate provider failure. Provider acceptance and confirmed delivery are different events. Approval notices and initial reminders use templates as well.

For an additional independent portfolio, run a separate installation with separate credentials and database. Each installation selects one reply language. [Additional language support](https://github.com/alansaldivar87/whatsapp-loan-bot/issues/8)
