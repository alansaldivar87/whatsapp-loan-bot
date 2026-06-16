# AGENTS.md

WhatsApp loan-reminder bot: Mexican Spanish (tú) admin commands + automated daily
overdue reminders via Evolution API (Baileys) + FastAPI + Postgres + APScheduler.

## Setup commands

- Install deps:  `cd app && uv sync`
- Start dev:     `cd app && uv run uvicorn loanbot.main:app --reload`
- Build (docker): `docker compose up -d --build`
- Test:          `cd app && uv run pytest`
- Lint:          `cd app && uv run ruff check src tests`
- Typecheck:     `cd app && uv run mypy src`
- Connect QR:    `pwsh ./infra/connect.ps1` (after `docker compose ps` is healthy)

## Project layout

- `app/src/loanbot/` — the FastAPI service (12 modules; see `.harness/docs/architecture.md`)
- `app/tests/` — pytest suite (6 files, fixtures in `conftest.py`)
- `app/pyproject.toml` + `app/uv.lock` — Python 3.12+ deps via uv
- `app/Dockerfile` — non-root, uv-based production image
- `infra/postgres/init.sql` — creates the `loanbot` Postgres database on first boot
- `infra/connect.ps1` — creates Evolution instance, sets webhook, prints QR
- `docker-compose.yml` — postgres + redis + evolution-api + app
- `.env.example` — copy to `.env`; never commit the real `.env`
- `.harness/` — project agent team (orchestrator + reins)

## Code style

- Python 3.12+, full type hints, `from __future__ import annotations` on every file
- mypy strict (one override for `apscheduler.*` because no type stubs ship)
- ruff: line length 100, rules E/F/I/UP/B/SIM
- No logic in `__init__.py` files (just `__version__`)
- All user-facing copy lives in `src/loanbot/messages_es_mx.py` (Spanish tú, NEVER voseo)
- DB ops in `src/loanbot/crud.py`; command logic in `commands.py`; HTTP in `evolution_client.py`
- Pure planner / effectful runner split (see `reminders.py`); keep new engine code in the same shape

## Testing instructions

- All tests must pass before opening a PR: `cd app && uv run pytest`
- New behavior = new test in the matching `tests/test_*.py` file
- Lint + typecheck must stay clean: `uv run ruff check src tests && uv run mypy src`
- Async tests use `pytest-asyncio` (`asyncio_mode = "auto"`)
- Tests inject `today` explicitly; never use real `datetime.now()` in business logic

## PR & commit conventions

- Branch from `main`; never push to `main` directly
- Commit message: conventional commits (`feat:` / `fix:` / `docs:` / `refactor:` / `test:`)
- PR body: link the milestone, list new env vars, note any DB or Evolution schema changes

## Security

- Never commit secrets — `.env` is in `.gitignore`; `docker-compose.yml` only reads `${VAR}` from `.env`
- All admin endpoints (`/admin/*`) require the `X-Admin-Token` header matching `settings.admin_token`
- Inbound webhook accepts only Evolution `messages.upsert` events; everything else returns 200 and is ignored
- Evolution REST API key is shared with the app; both sides read it from `.env`
- Local dev binds 127.0.0.1 only; on the VPS, only the docker network is exposed
