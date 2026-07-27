"""Unit tests for AirportService (in-memory caching, best-effort miss)."""

from app.domain.entities import Airport
from app.services.airport_service import AirportService
from tests.conftest import FakeWeatherClient

_KOLTSOVO = Airport(icao="USSS", name="Koltsovo", iata="SVX", country="RU")


async def test_returns_airport() -> None:
    service = AirportService(FakeWeatherClient(airport=_KOLTSOVO))
    assert await service.get("USSS") == _KOLTSOVO


async def test_successful_lookup_is_cached() -> None:
    client = FakeWeatherClient(airport=_KOLTSOVO)
    service = AirportService(client)
    await service.get("USSS")
    await service.get("USSS")
    assert client.airport_calls == 1  # second call served from cache


async def test_miss_returns_none_and_is_not_cached() -> None:
    client = FakeWeatherClient(airport=None)
    service = AirportService(client)
    assert await service.get("ZZZZ") is None
    await service.get("ZZZZ")
    assert client.airport_calls == 2  # None is not cached → retried
