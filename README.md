# WhatsApp Loan Bot

Track personal loans, record repayments, and see the next installment due. A lender can manage a portfolio from a chat. A borrower can check their own balance, report a payment, or request a new due date. The owner reviews each request before it changes the ledger.

**Try the console demo first.** It runs the same FastAPI service, database, and reminder scheduler locally, with simulated message delivery. WhatsApp Business restricts peer-to-peer lending and debt collection. Use the console for those scenarios. An approved template or a working test number does not establish permission for a live use case. [WhatsApp Business Messaging Policy](https://business.whatsapp.com/policy)

## Run the offline demo

Install Python 3.12+ and [uv](https://docs.astral.sh/uv/). From the repository root, install the dependencies and copy the example settings:

```sh
uv sync --project app
cp .env.example .env
```

On PowerShell, use `Copy-Item .env.example .env`. In your local `.env`, set `WHATSAPP_PROVIDER=console`, `CONSOLE_OUTBOX_PATH=./demo_outbox.jsonl`, and `ADMIN_PHONES=+12025550100` (a fictional number). Set `ADMIN_TOKEN` to a fresh value from `python -c "import secrets; print(secrets.token_hex(24))"`. The demo uses SQLite in the working directory. Use a fresh demo database for a clean transcript.

Start the service from the repository root so it reads the same `.env` as the demo:

```sh
uv run --project app uvicorn loanbot.main:app --host 127.0.0.1 --port 8020
```

In a second terminal at the repository root, run `uv run --project app python scripts/demo_conversation.py`. It registers two fictional loans, shows a schedule, records a payoff, and runs the daily scan twice so you can see how duplicate reminders are prevented. `GET /health` reports the database and provider status.

## Commands

English is the default reply language. Set `BOT_LANGUAGE=es_MX` to use Mexican Spanish throughout an installation, including reminders. For an existing Spanish installation, set this before upgrading. Both sets of commands work with either setting. Money is denominated in Mexican pesos (MXN) in both languages.

| Lender command | Spanish alias | What it does |
| --- | --- | --- |
| `menu` | `menú` | Show available commands |
| `new` | `nuevo` | Enter a borrower's name and phone, principal, interest rate, installments, and due date, then confirm |
| `list` | `lista` | Show active and overdue loans |
| `schedule <ref>` | `tabla <ref>` | Show installment dates, amounts, and remaining balances |
| `interest <ref> <rate>` | `interes <ref> <tasa>` | Change the simple interest rate after confirmation |
| `paid <ref>` | `pagado <ref>` | Mark a loan paid in full after confirmation |
| `remind <ref>` | `recordar <ref>` | Send the next installment reminder now |
| `cancel <ref>` | `cancelar <ref>` | Cancel a loan after confirmation |
| `pending` | `pendientes` | List reported payments and proposed due dates |
| `approve p1` / `reject p1` | `aprobar p1` / `rechazar p1` | Decide a payment request as the owner. Use `a1` for an arrangement |
| `preview` | `probar` | Use the borrower menu for a loan registered to your own number |
| `exit` | `salir` | Leave a guided conversation |

A reference can be a loan number or a borrower's name. The bot asks for a number if several loans match. Enter dates as `YYYY-MM-DD` or `DD/MM/YYYY`. Unfinished conversations expire after 12 hours.

| Borrower command | Spanish alias | What it does |
| --- | --- | --- |
| `balance` | `saldo` | Show approved payments, pending payments, and the amount owed |
| `schedule` | `tabla` | Show the installment schedule |
| `paid` | `pagué` | Report a payment for the owner's approval |
| `arrangement` | `arreglo` | Propose a different due date |

`ADMIN_PHONES` grants lender access. `SUPER_ADMIN_PHONES` designates the owner(s) who decide borrower requests. If this list is empty, the configured admins can decide requests. A registered borrower can access their own loans. An unknown phone receives a generic reply.

## Interest and reminders

The default is 10% simple interest over the whole term. A loan of 1,000 MXN at 10% totals 1,100 MXN. Split it into one or more payments, weekly, every **15 days**, or monthly. Approved partial payments advance the next amount due. A loan entered with a past due date joins the overdue schedule.

The daily job runs at 09:00 in `America/Mexico_City` by default. It schedules a reminder three days before the next unpaid installment, on its due date, and every two days while overdue. A database constraint prevents two scans from claiming the same loan, reminder type, and day. A failed send releases the claim for retry.

## Providers and deployment

The service uses FastAPI for incoming webhooks, APScheduler for daily scans, and Postgres in Docker. Local development defaults to SQLite.

| Provider | Setup |
| --- | --- |
| `console` | Offline demo. Simulated messages go to the optional local outbox. |
| `meta` | Official WhatsApp Cloud API for eligible use cases. Configure a public HTTPS webhook, verify its handshake token, and validate signed incoming events. Business-initiated messages require approved templates in the configured language. |
| `evolution` | Legacy Evolution/Baileys adapter. Start its optional services with `docker compose --profile evolution up -d`. The pairing helper is `pwsh ./infra/connect.ps1`. |

To run Postgres and the app locally, set your own database password and admin token in `.env`, then run `docker compose up -d --build`. The app binds its host port to `127.0.0.1:8000`. The Compose service supplies its own Postgres connection URL.

| Setting | Purpose |
| --- | --- |
| `BOT_LANGUAGE` | `en_US` or `es_MX` for replies, schedules, and Meta template delivery |
| `WHATSAPP_PROVIDER` / `CONSOLE_OUTBOX_PATH` | Provider and optional private demo transcript |
| `ADMIN_PHONES` / `SUPER_ADMIN_PHONES` | Comma-separated E.164 phone numbers |
| `ADMIN_TOKEN` | Protects `POST /admin/run-reminders` via `X-Admin-Token` |
| `TIMEZONE` / `DEFAULT_COUNTRY` | Scheduler timezone and region for parsing local phone numbers |
| `DEFAULT_INTEREST_RATE` | Default percentage offered when creating a loan |
| `PRE_DUE_DAYS` / `OVERDUE_EVERY_DAYS` / `SEND_HOUR` | Reminder lead time, repeat interval, and local hour |
| `DATABASE_URL` / `POSTGRES_USER` / `POSTGRES_PASSWORD` | Local database or Compose credentials |
| `META_ACCESS_TOKEN` / `META_PHONE_NUMBER_ID` / `META_WABA_ID` | Credentials and identifiers from your own WhatsApp Business account |
| `META_VERIFY_TOKEN` / `META_APP_SECRET` | Webhook handshake and signature verification |

## Development

```sh
cd app
uv sync --locked
uv run pytest
uv run ruff check src tests
uv run mypy src
```

The command engine and localized replies live in `app/src/loanbot/`. Providers send the resulting messages. The reminder planner reads the ledger, and its runner handles sends and retries. Treat environment files, outbox transcripts, pairing QR codes, and database backups as private.

## Documentation

- [Lender and borrower guide](docs/USER-GUIDE.md)
- [Architecture and data model](docs/ARCHITECTURE.md)
- [Deployment, backup, and restore](docs/DEPLOY.md)
- [Business number setup](docs/BUSINESS-NUMBER.md)
- [Operator scripts](scripts/README.md)
- [Public release work plan](docs/PUBLIC-RELEASE-PLAN.md)

## License

You can use, modify, and redistribute this project under the [MIT License](LICENSE).
