"""Integration tests for WeatherService against real Postgres (§14 Phase 6)."""

from datetime import timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import SummarySource
from app.infrastructure.db.repositories.cache_repository import CacheRepository
from app.infrastructure.external.interfaces import WeatherSourceUnavailable
from app.services.llm_service import LLMSummaryService
from app.services.weather_service import StationNotReporting, WeatherService
from app.utils.time import utcnow
from tests.conftest import FakeLLMClient, FakeWeatherClient


def _make_service(
    session: AsyncSession,
    weather_client: FakeWeatherClient,
    llm_client: FakeLLMClient | None = None,
) -> WeatherService:
    llm = LLMSummaryService(llm_client or FakeLLMClient(), timeout_seconds=5)
    return WeatherService(weather_client, llm, CacheRepository(session))


async def test_successful_briefing(session: AsyncSession) -> None:
    client = FakeWeatherClient()
    briefing = await _make_service(session, client).get_current("KJFK")
    assert briefing.metar.icao == "KJFK"
    assert briefing.summary_source is SummarySource.LLM
    assert briefing.is_stale is False
    assert client.metar_calls == 1


async def test_station_not_reporting(session: AsyncSession) -> None:
    client = FakeWeatherClient(raw_metar=None)
    with pytest.raises(StationNotReporting):
        await _make_service(session, client).get_current("ZZZZ")


async def test_second_call_served_from_cache(session: AsyncSession) -> None:
    client = FakeWeatherClient()
    llm_client = FakeLLMClient()
    service = _make_service(session, client, llm_client)

    await service.get_current("KJFK")
    await service.get_current("KJFK")

    # The second call was served from the fresh cache: no extra fetch or LLM.
    assert client.metar_calls == 1
    assert llm_client.calls == 1


async def test_unavailable_without_cache_propagates(session: AsyncSession) -> None:
    client = FakeWeatherClient(should_raise_unavailable=True)
    with pytest.raises(WeatherSourceUnavailable):
        await _make_service(session, client).get_current("ZZZZ")


async def test_unavailable_with_expired_cache_serves_stale(
    session: AsyncSession,
) -> None:
    client = FakeWeatherClient()
    llm_client = FakeLLMClient()
    cache = CacheRepository(session)
    service = WeatherService(
        client, LLMSummaryService(llm_client, timeout_seconds=5), cache
    )

    await service.get_current("KJFK")  # populate the cache
    # force the row to be expired
    row = await cache.get_any("KJFK")
    row.expires_at = utcnow() - timedelta(minutes=1)
    await session.flush()

    # now the source goes down
    client.should_raise_unavailable = True
    briefing = await service.get_current("KJFK")

    assert briefing.is_stale is True
    assert client.metar_calls == 2  # it did try a fresh fetch again
    assert llm_client.calls == 1  # but the LLM was NOT called again


async def test_llm_failure_still_returns_and_caches_template(
    session: AsyncSession,
) -> None:
    client = FakeWeatherClient()
    cache = CacheRepository(session)
    service = WeatherService(
        client,
        LLMSummaryService(FakeLLMClient(should_fail=True), timeout_seconds=5),
        cache,
    )

    briefing = await service.get_current("KJFK")
    assert briefing.summary_source is SummarySource.TEMPLATE

    row = await cache.get_any("KJFK")
    assert row.summary_source is SummarySource.TEMPLATE
    assert row.llm_summary is not None  # the template text was cached
