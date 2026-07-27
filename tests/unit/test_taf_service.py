"""Unit tests for TafService (§14 Phase 6): no cache, no stale fallback."""

import pytest

from app.infrastructure.external.interfaces import WeatherSourceUnavailable
from app.services.taf_service import TafService
from app.services.weather_service import StationNotReporting
from tests.conftest import FakeWeatherClient


async def test_get_taf_success() -> None:
    taf = await TafService(FakeWeatherClient()).get_taf("KJFK")
    assert taf.icao == "KJFK"
    assert len(taf.periods) >= 1


async def test_get_taf_station_not_reporting() -> None:
    service = TafService(FakeWeatherClient(raw_taf=None))
    with pytest.raises(StationNotReporting):
        await service.get_taf("KJFK")


async def test_get_taf_source_unavailable_always_propagates() -> None:
    # No cache_repository for TAF → WeatherSourceUnavailable has no fallback.
    service = TafService(FakeWeatherClient(should_raise_unavailable=True))
    with pytest.raises(WeatherSourceUnavailable):
        await service.get_taf("KJFK")
