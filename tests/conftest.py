"""Shared test fixtures.

Tests run against a dedicated ``aviation_weather_test`` database on the same
Postgres server as dev (§10) — NOT SQLite. The test database URL is derived in
code from ``DATABASE_URL`` (swap the database name), so there is no separate
``TEST_DATABASE_URL`` to keep in ``.env``. The database is created automatically
if it does not exist.

Schema is created once per session (``drop_all`` → ``create_all`` — the current
schema, not Alembic history). Each test runs inside a transaction that is
rolled back afterwards, so tests are isolated and leave no data behind.
``join_transaction_mode="create_savepoint"`` keeps that rollback correct even if
code under test commits; ``NullPool`` keeps every connection fresh, sidestepping
asyncpg's "attached to a different event loop" issue under pytest-asyncio.
"""

from __future__ import annotations

import asyncio
import sys

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from collections.abc import AsyncIterator  # noqa: E402

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402

import app.infrastructure.db.models  # noqa: E402, F401 — registers tables on Base
from app.api.deps import (  # noqa: E402
    get_db_session,
    get_llm_service,
    get_weather_client,
)
from app.config import settings  # noqa: E402
from app.domain.entities import Airport, DecodedMetar  # noqa: E402
from app.infrastructure.db.base import Base  # noqa: E402
from app.infrastructure.external.interfaces import (  # noqa: E402
    WeatherSourceUnavailable,
)
from app.main import app  # noqa: E402
from app.services.llm_service import LLMSummaryService  # noqa: E402

# A valid default METAR the fake weather client hands back.
DEFAULT_RAW_METAR = "METAR KJFK 251200Z 27010KT 10SM FEW250 24/17 A3000"
DEFAULT_RAW_TAF = "TAF KJFK 251130Z 2512/2618 27010KT P6SM FEW250"

TEST_DB = "aviation_weather_test"
_BASE_URL = make_url(settings.database_url.get_secret_value())
TEST_URL = _BASE_URL.set(database=TEST_DB).render_as_string(hide_password=False)
# The maintenance DB to connect to for the CREATE DATABASE statement.
ADMIN_URL = _BASE_URL.set(database="postgres").render_as_string(hide_password=False)


async def _prepare_database() -> None:
    # CREATE DATABASE cannot run inside a transaction → AUTOCOMMIT.
    admin_engine = create_async_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    async with admin_engine.connect() as conn:
        exists = await conn.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"),
            {"name": TEST_DB},
        )
        if not exists:
            await conn.execute(text(f'CREATE DATABASE "{TEST_DB}"'))
    await admin_engine.dispose()

    engine = create_async_engine(TEST_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    await engine.dispose()


@pytest.fixture(scope="session", autouse=True)
def _database() -> None:
    asyncio.run(_prepare_database())


@pytest_asyncio.fixture
async def session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(TEST_URL, poolclass=NullPool)
    connection = await engine.connect()
    transaction = await connection.begin()
    async_session = AsyncSession(
        bind=connection,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )
    try:
        yield async_session
    finally:
        await async_session.close()
        if transaction.is_active:
            await transaction.rollback()
        await connection.close()
        await engine.dispose()


@pytest.fixture(autouse=True)
def _clear_airport_cache():
    """The airport service memoizes process-wide; reset it around each test."""
    from app.services.airport_service import _clear_cache

    _clear_cache()
    yield
    _clear_cache()


# ── Fakes (implement the real Protocols, not bare Mocks — §10) ───────────────


class FakeWeatherClient:
    """Fake WeatherClient with call counters and a switchable outage."""

    def __init__(
        self,
        raw_metar: str | None = DEFAULT_RAW_METAR,
        raw_taf: str | None = DEFAULT_RAW_TAF,
        should_raise_unavailable: bool = False,
        airport: Airport | None = None,
    ) -> None:
        self.raw_metar = raw_metar
        self.raw_taf = raw_taf
        self.should_raise_unavailable = should_raise_unavailable
        self.airport = airport
        self.metar_calls = 0
        self.taf_calls = 0
        self.airport_calls = 0

    async def fetch_raw_metar(self, icao: str) -> str | None:
        self.metar_calls += 1
        if self.should_raise_unavailable:
            raise WeatherSourceUnavailable(f"weather source unavailable for {icao}")
        return self.raw_metar

    async def fetch_raw_taf(self, icao: str) -> str | None:
        self.taf_calls += 1
        if self.should_raise_unavailable:
            raise WeatherSourceUnavailable(f"weather source unavailable for {icao}")
        return self.raw_taf

    async def fetch_airport(self, icao: str) -> Airport | None:
        self.airport_calls += 1
        return self.airport


class FakeLLMClient:
    """Fake LLMClient: returns a fixed summary, can fail or stall."""

    def __init__(
        self,
        response: str = "Clear skies with light winds; good VFR conditions.",
        should_fail: bool = False,
        delay_seconds: float = 0.0,
    ) -> None:
        self.response = response
        self.should_fail = should_fail
        self.delay_seconds = delay_seconds
        self.calls = 0

    async def summarize(self, metar: DecodedMetar) -> str:
        self.calls += 1
        if self.delay_seconds:
            await asyncio.sleep(self.delay_seconds)
        if self.should_fail:
            raise TimeoutError("llm timed out")
        return self.response


# ── API test client (aurum pattern) ──────────────────────────────────────────


@pytest_asyncio.fixture
async def fake_weather() -> FakeWeatherClient:
    """The fake weather source backing the API client — tests tweak it to
    drive 200 / 404 / 503 outcomes."""
    return FakeWeatherClient()


@pytest_asyncio.fixture
async def client(
    session: AsyncSession, fake_weather: FakeWeatherClient
) -> AsyncIterator[AsyncClient]:
    """HTTP client bound to the ASGI app, with the DB session, weather client,
    and LLM service overridden so requests never touch the network."""

    async def _override_db() -> AsyncIterator[AsyncSession]:
        yield session

    app.dependency_overrides[get_db_session] = _override_db
    app.dependency_overrides[get_weather_client] = lambda: fake_weather
    app.dependency_overrides[get_llm_service] = lambda: LLMSummaryService(
        FakeLLMClient(), timeout_seconds=5
    )
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client
    app.dependency_overrides.clear()
