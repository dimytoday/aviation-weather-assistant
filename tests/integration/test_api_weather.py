"""API tests for /health and the weather endpoints (§8)."""

from datetime import timedelta

import structlog
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.routers.weather import _bind_icao
from app.domain.entities import Airport
from app.infrastructure.db.repositories.cache_repository import CacheRepository
from app.utils.time import utcnow
from tests.conftest import FakeWeatherClient


async def test_bind_icao_dependency_binds_normalized_then_unbinds() -> None:
    structlog.contextvars.clear_contextvars()
    gen = _bind_icao("kjfk")
    await gen.__anext__()  # dependency setup
    assert structlog.contextvars.get_contextvars().get("icao") == "KJFK"
    try:
        await gen.__anext__()  # teardown
    except StopAsyncIteration:
        pass
    assert "icao" not in structlog.contextvars.get_contextvars()


async def test_health(client: AsyncClient) -> None:
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


async def test_get_weather_ok(client: AsyncClient) -> None:
    resp = await client.get("/v1/weather/KJFK")
    assert resp.status_code == 200
    data = resp.json()
    assert data["icao"] == "KJFK"
    assert data["flight_category"] == "VFR"
    assert data["wind"] == "270° at 10 kt"
    assert data["is_stale"] is False
    assert data["weather"] is None  # clear METAR → no present weather
    assert data["airport_name"] is None  # fake has no airport by default
    assert "KJFK" in data["raw_metar"]
    # full group-by-group decode is included (§ user request)
    assert isinstance(data["decoded"], list)
    assert any("Station:" in line for line in data["decoded"])
    assert any("Altimeter" in line for line in data["decoded"])


async def test_get_weather_includes_airport_metadata(
    client: AsyncClient, fake_weather: FakeWeatherClient
) -> None:
    fake_weather.airport = Airport(
        icao="KJFK", name="John F Kennedy Intl", iata="JFK", country="US"
    )
    data = (await client.get("/v1/weather/KJFK")).json()
    assert data["airport_name"] == "John F Kennedy Intl"
    assert data["iata"] == "JFK"
    assert data["country"] == "US"


async def test_get_weather_includes_weather_phenomena(
    client: AsyncClient, fake_weather: FakeWeatherClient
) -> None:
    fake_weather.raw_metar = "METAR KJFK 251200Z 09015KT 1/2SM +TSRA OVC008 24/22 A2990"
    resp = await client.get("/v1/weather/KJFK")
    assert resp.status_code == 200
    assert resp.json()["weather"] == "heavy thunderstorm rain"


async def test_get_weather_normalizes_lowercase(client: AsyncClient) -> None:
    resp = await client.get("/v1/weather/kjfk")
    assert resp.status_code == 200
    assert resp.json()["icao"] == "KJFK"


async def test_get_weather_invalid_icao_400(client: AsyncClient) -> None:
    resp = await client.get("/v1/weather/12")
    assert resp.status_code == 400
    assert "detail" in resp.json()


async def test_get_weather_station_not_reporting_404(
    client: AsyncClient, fake_weather: FakeWeatherClient
) -> None:
    fake_weather.raw_metar = None
    resp = await client.get("/v1/weather/KJFK")
    assert resp.status_code == 404


async def test_get_weather_source_unavailable_503(
    client: AsyncClient, fake_weather: FakeWeatherClient
) -> None:
    fake_weather.should_raise_unavailable = True
    resp = await client.get("/v1/weather/KJFK")
    assert resp.status_code == 503


async def test_get_weather_serves_stale_cache_200(
    client: AsyncClient, fake_weather: FakeWeatherClient, session: AsyncSession
) -> None:
    # populate the cache
    assert (await client.get("/v1/weather/KJFK")).status_code == 200
    # force the cached row to be expired
    row = await CacheRepository(session).get_any("KJFK")
    row.expires_at = utcnow() - timedelta(minutes=1)
    await session.flush()
    # source goes down → stale cache served with is_stale=true, not a 503
    fake_weather.should_raise_unavailable = True
    resp = await client.get("/v1/weather/KJFK")
    assert resp.status_code == 200
    assert resp.json()["is_stale"] is True


async def test_get_taf_ok(client: AsyncClient) -> None:
    resp = await client.get("/v1/weather/KJFK/taf")
    assert resp.status_code == 200
    data = resp.json()
    assert data["icao"] == "KJFK"
    assert len(data["periods"]) >= 1
    assert "flight_category" in data["periods"][0]
    assert isinstance(data["decoded"], list) and data["decoded"]


async def test_get_taf_source_unavailable_503(
    client: AsyncClient, fake_weather: FakeWeatherClient
) -> None:
    # TAF has no cache fallback → always 503 when the source is down
    fake_weather.should_raise_unavailable = True
    resp = await client.get("/v1/weather/KJFK/taf")
    assert resp.status_code == 503


async def test_get_category_ok(client: AsyncClient) -> None:
    resp = await client.get("/v1/weather/KJFK/category")
    assert resp.status_code == 200
    assert resp.json() == {
        "icao": "KJFK",
        "flight_category": "VFR",
        "is_stale": False,
    }


async def test_get_category_invalid_icao_400(client: AsyncClient) -> None:
    resp = await client.get("/v1/weather/XYZ/category")
    assert resp.status_code == 400
