"""Database engine and session management."""

from __future__ import annotations

from collections.abc import Iterator

from sqlmodel import Session, SQLModel, create_engine

from loanbot.config import get_settings

_settings = get_settings()

# check_same_thread is a SQLite-only quirk (the dev default). For Postgres on the VPS the
# URL changes and this connect-arg is simply ignored.
_connect_args = (
    {"check_same_thread": False} if _settings.database_url.startswith("sqlite") else {}
)

engine = create_engine(_settings.database_url, echo=False, connect_args=_connect_args)


def init_db() -> None:
    """Migrate existing tables, then create the missing ones.

    Order matters: ``run_migrations`` adds new columns to tables that already
    exist (create_all would silently skip them), and ``create_all`` then builds
    any brand-new tables."""
    from loanbot import models  # noqa: F401  (registers tables on SQLModel.metadata)
    from loanbot.migrations import run_migrations

    run_migrations(engine)
    SQLModel.metadata.create_all(engine)


def get_session() -> Iterator[Session]:
    """FastAPI dependency: yields a session and always closes it."""
    with Session(engine) as session:
        yield session
