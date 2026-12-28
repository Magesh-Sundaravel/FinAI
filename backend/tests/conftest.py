import datetime
import os
import uuid

import psycopg2
import pytest
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession

TEST_DATABASE_URL = make_url(
    os.environ.get("TEST_DATABASE_URL") or "postgresql://finai:finai@localhost:5432/finai_test"
)
# app.db needs a URL at import time; the tests themselves never use its engine.
os.environ.setdefault("DATABASE_URL", TEST_DATABASE_URL.render_as_string(hide_password=False))

from app.models import Expense, User  # noqa: E402


@pytest.fixture(scope="session")
def test_database():
    """Create the test database if it is missing."""
    name = TEST_DATABASE_URL.database or ""
    # Every test drops all tables, so never run against a real database.
    if not name.endswith("_test"):
        pytest.exit(f"TEST_DATABASE_URL must name a database ending in '_test', got '{name}'", returncode=1)

    admin_url = TEST_DATABASE_URL.set(drivername="postgresql", database="postgres")
    try:
        conn = psycopg2.connect(admin_url.render_as_string(hide_password=False))
    except psycopg2.OperationalError as e:
        pytest.exit(f"Tests need PostgreSQL. Start it with `docker compose up -d db`.\n{e}", returncode=1)
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,))
        if not cur.fetchone():
            cur.execute(f'CREATE DATABASE "{name}"')
    conn.close()


@pytest.fixture
async def test_engine(test_database):
    engine = create_async_engine(TEST_DATABASE_URL.set(drivername="postgresql+asyncpg"), poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.drop_all)
        await conn.run_sync(SQLModel.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
async def session_factory(test_engine):
    return async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)


@pytest.fixture
def user_id():
    return uuid.uuid4()


@pytest.fixture
def other_user_id():
    return uuid.uuid4()


@pytest.fixture
async def seeded_expenses(session_factory, user_id, other_user_id):
    """
    Seed a mix of expenses for two users so tests can verify user_id isolation.
    """
    rows = [
        Expense(
            date=datetime.date(2025, 1, 10),
            season="Winter",
            description="Esselunga",
            category="Groceries",
            amount=50.0,
            user_id=user_id,
        ),
        Expense(
            date=datetime.date(2025, 1, 20),
            season="Winter",
            description="Conad",
            category="Groceries",
            amount=30.0,
            user_id=user_id,
        ),
        Expense(
            date=datetime.date(2025, 6, 5),
            season="Summer",
            description="Enel",
            category="Electricity",
            amount=80.0,
            user_id=user_id,
        ),
        Expense(
            date=datetime.date(2025, 6, 15),
            season="Summer",
            description="Esselunga",
            category="Groceries",
            amount=999.0,
            user_id=other_user_id,
        ),
    ]
    async with session_factory() as session:
        session.add(User(id=user_id, email="user@example.com"))
        session.add(User(id=other_user_id, email="other@example.com"))
        await session.flush()  # users must exist before expenses reference them
        for row in rows:
            session.add(row)
        await session.commit()
    return rows


@pytest.fixture(autouse=True)
def patch_readonly_db(monkeypatch, session_factory):
    """
    app/agent/tools.py talks to the readonly sessionmaker imported at
    module load time from app.db; point that name at the test database
    instead of the real one.
    """
    monkeypatch.setattr("app.agent.tools.AsyncReadonlySessionLocal", session_factory)
