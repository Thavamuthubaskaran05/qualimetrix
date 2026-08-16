"""Ensures the target Postgres *database* exists before Alembic tries to
connect to it — checks first, creates only if missing.

Normally Postgres creates POSTGRES_DB itself, but only the very first time
its data volume is initialized; that env var is silently ignored on every
later boot against an existing volume. If the database is ever dropped
afterwards (manually, by a bad reset, whatever) while the Postgres
*cluster* itself keeps running, every subsequent container start fails
outright with "database ... does not exist" before Alembic — or this
script's own sibling, bootstrap_reference.py — ever get to run. This makes
that self-healing instead of requiring someone to notice and run
`CREATE DATABASE` by hand.

Runs first in backend/Dockerfile's CMD, before `alembic upgrade head`.
Connects to the server's default `postgres` maintenance database (same
host/port/user/password the app itself uses) purely to check
pg_database and create the target database if it's missing — never
touches its own tables/schema, that's what Alembic is for.
"""
from __future__ import annotations

import logging
import os
from urllib.parse import urlsplit, urlunsplit

import psycopg2

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("bootstrap_database")


def _sync_dsn() -> str:
    # Same resolution order as alembic/env.py's _sync_db_url, so this
    # always agrees with what migrations connect to next.
    url = os.environ.get("QM_DATABASE_URL_SYNC")
    if not url:
        async_url = os.environ.get("QM_DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/qualimetrix")
        url = async_url.replace("+asyncpg", "+psycopg2")
    # psycopg2.connect() wants a plain libpq DSN, not a SQLAlchemy dialect URL.
    return url.replace("+psycopg2", "").replace("+asyncpg", "")


def main() -> None:
    target_dsn = _sync_dsn()
    parts = urlsplit(target_dsn)
    target_db = parts.path.lstrip("/")
    if not target_db:
        raise RuntimeError(f"could not determine a database name from {target_dsn!r}")

    admin_dsn = urlunsplit((parts.scheme, parts.netloc, "/postgres", parts.query, parts.fragment))

    conn = psycopg2.connect(admin_dsn)
    try:
        conn.autocommit = True  # CREATE DATABASE can't run inside a transaction block
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (target_db,))
            if cur.fetchone() is not None:
                logger.info("bootstrap: database %r already exists, nothing to do", target_db)
            else:
                cur.execute(f'CREATE DATABASE "{target_db}"')
                logger.info("bootstrap: created missing database %r", target_db)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
