"""Shared fixtures for the (optional) DB-backed tests in
test_aggregation_integration.py. The other 57 tests in this suite are pure
unit tests with zero external dependencies (see README's "Tests" section);
this file exists only to support the handful that need a real Postgres to
exercise upsert/idempotency behaviour that can't be faked with mocks.

Points at QM_TEST_DATABASE_URL (or localhost:5432/qualimetrix_test by
default, matching docker-compose's `db` service exposed on the host) and
creates that database on first use if it doesn't exist yet. If no Postgres
is reachable there, the DB-backed tests are skipped rather than failing —
see `requires_db` in test_aggregation_integration.py.
"""
from __future__ import annotations

import asyncio
import os

import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import app.models  # noqa: F401 - registers every model's table on Base.metadata
from app.db.base import Base

_DEFAULT_ADMIN_URL = "postgresql+asyncpg://postgres:postgres@localhost:5432/postgres"
_DEFAULT_TEST_URL = "postgresql+asyncpg://postgres:postgres@localhost:5432/qualimetrix_test"

ADMIN_DATABASE_URL = os.environ.get("QM_TEST_ADMIN_DATABASE_URL", _DEFAULT_ADMIN_URL)
TEST_DATABASE_URL = os.environ.get("QM_TEST_DATABASE_URL", _DEFAULT_TEST_URL)
_TEST_DB_NAME = TEST_DATABASE_URL.rsplit("/", 1)[-1]


def _ensure_test_database_exists() -> bool:
    """Best-effort: create the test DB if missing. Returns False (rather
    than raising) if no Postgres is reachable at all, so callers can skip."""

    async def _probe() -> None:
        engine = create_async_engine(ADMIN_DATABASE_URL, isolation_level="AUTOCOMMIT")
        try:
            async with engine.connect() as conn:
                exists = (
                    await conn.execute(text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": _TEST_DB_NAME})
                ).scalar()
                if not exists:
                    await conn.execute(text(f'CREATE DATABASE "{_TEST_DB_NAME}"'))
        finally:
            await engine.dispose()

    try:
        asyncio.run(_probe())
        return True
    except Exception:
        return False


TEST_DB_AVAILABLE = _ensure_test_database_exists()


@pytest_asyncio.fixture
async def db_session():
    # Engine is created fresh per test (not session-scoped) because asyncpg
    # connections are bound to the event loop they were opened on, and
    # pytest-asyncio hands each test function its own loop by default — a
    # shared engine across tests intermittently raises "another operation
    # is in progress" from a stale connection tied to a closed loop.
    engine = create_async_engine(TEST_DATABASE_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Clean slate per test rather than a rolled-back transaction, since
        # the code under test (aggregation.recompute_all_rollups) calls
        # db.commit() itself mid-run — a wrapping transaction wouldn't
        # isolate that.
        for table in reversed(Base.metadata.sorted_tables):
            await conn.execute(table.delete())

    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with session_factory() as session:
        yield session

    await engine.dispose()
