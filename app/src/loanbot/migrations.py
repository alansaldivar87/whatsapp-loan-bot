"""Additive, idempotent schema migrations.

``SQLModel.metadata.create_all`` creates *missing tables* but never alters existing
ones, so every new column on an existing table must be added here. Runs on every
startup before ``create_all`` (see ``db.init_db``); each step checks the live schema
first, so re-running is always safe — on SQLite (dev/tests) and Postgres (prod) alike.

Policy: additive only (ADD COLUMN with a server default, CREATE INDEX). Anything
destructive (dropping/renaming) deserves a human and a backup, not an auto-migration.

Existing loans get ``interest_rate 0``, not the product default of 10: a schema
upgrade must never silently grow a borrower's debt. New loans set their rate
explicitly at creation time.
"""

from __future__ import annotations

import logging

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

logger = logging.getLogger("loanbot.migrations")

# (table, column, DDL type + default). VARCHAR/FLOAT/INTEGER are understood by both
# SQLite and Postgres; keep it that way.
#
# The frequency default is the enum MEMBER NAME ('UNICO'), not its value ('unico'):
# SQLAlchemy's Enum type persists and reads back names, so backfilling lowercase makes
# every later ORM read of that row raise LookupError.
_ADDITIVE_COLUMNS: list[tuple[str, str, str]] = [
    ("loan", "interest_rate", "FLOAT NOT NULL DEFAULT 0"),
    ("loan", "installments", "INTEGER NOT NULL DEFAULT 1"),
    ("loan", "frequency", "VARCHAR NOT NULL DEFAULT 'UNICO'"),
]

# Idempotent data repairs, applied after the columns exist. (table, SQL).
_FIXUPS: list[tuple[str, str]] = [
    # Repairs rows written by an earlier build that backfilled the enum *value*.
    ("loan", "UPDATE loan SET frequency = UPPER(frequency) WHERE frequency <> UPPER(frequency)"),
]


def run_migrations(engine: Engine) -> None:
    """Bring an existing database up to the current schema. No-op on fresh DBs
    (create_all will build the tables complete) and on already-migrated ones."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    applied = 0
    for table, column, ddl in _ADDITIVE_COLUMNS:
        if table not in tables:
            continue  # fresh DB: create_all will create the full table
        existing = {col["name"] for col in inspector.get_columns(table)}
        if column in existing:
            continue
        with engine.begin() as conn:
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
        logger.info("migration: added %s.%s", table, column)
        applied += 1
    if applied:
        logger.info("migrations applied: %d column(s)", applied)

    for table, sql in _FIXUPS:
        if table not in tables:
            continue
        with engine.begin() as conn:
            result = conn.execute(text(sql))
        if result.rowcount:
            logger.info("migration fixup on %s: %d row(s)", table, result.rowcount)
