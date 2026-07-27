"""Unit tests for AviationWeatherGovClient (mocked transport via respx)."""

import httpx
import pytest
import respx

from app.infrastructure.external.interfaces import WeatherSourceUnavailable
from app.infrastructure.external.weather_client import (
    AviationWeatherGovClient,
    build_http_client,
)

BASE_URL = "https://aviationweather.gov/api/data"


async def _fetch_metar(route_response=None, side_effect=None) -> str | None:
    route = respx.get(f"{BASE_URL}/metar")
    if side_effect is not None:
        route.mock(side_effect=side_effect)
    else:
        route.mock(return_value=route_response)
    client = build_http_client()
    try:
        return await AviationWeatherGovClient(BASE_URL, client).fetch_raw_metar("KJFK")
    finally:
        await client.aclose()


@respx.mock
async def test_fetch_metar_returns_text_and_hits_correct_url() -> None:
    route = respx.get(f"{BASE_URL}/metar").mock(
        return_value=httpx.Response(
            200, text="KJFK 251200Z 27010KT 10SM CLR 24/17 A3000"
        )
    )
    client = build_http_client()
    try:
        result = await AviationWeatherGovClient(BASE_URL, client).fetch_raw_metar(
            "KJFK"
        )
    finally:
        await client.aclose()

    assert result == "KJFK 251200Z 27010KT 10SM CLR 24/17 A3000"
    assert route.called
    request = route.calls.last.request
    assert request.url.params["ids"] == "KJFK"
    assert request.url.params["format"] == "raw"
    assert "aviation-weather-assistant" in request.headers["user-agent"]


@respx.mock
async def test_fetch_taf_hits_taf_endpoint() -> None:
    respx.get(f"{BASE_URL}/taf").mock(
        return_value=httpx.Response(200, text="TAF KJFK 251130Z 2512/2618 24010KT P6SM")
    )
    client = build_http_client()
    try:
        result = await AviationWeatherGovClient(BASE_URL, client).fetch_raw_taf("KJFK")
    finally:
        await client.aclose()
    assert result is not None and result.startswith("TAF KJFK")


@respx.mock
async def test_empty_body_returns_none_station_not_reporting() -> None:
    result = await _fetch_metar(route_response=httpx.Response(200, text=""))
    assert result is None


@respx.mock
async def test_whitespace_only_body_returns_none() -> None:
    result = await _fetch_metar(route_response=httpx.Response(200, text="\n  \n"))
    assert result is None


@respx.mock
async def test_server_error_raises_unavailable() -> None:
    with pytest.raises(WeatherSourceUnavailable):
        await _fetch_metar(route_response=httpx.Response(503))


@respx.mock
async def test_timeout_raises_unavailable() -> None:
    with pytest.raises(WeatherSourceUnavailable):
        await _fetch_metar(side_effect=httpx.ConnectTimeout("timed out"))


@respx.mock
async def test_network_error_raises_unavailable() -> None:
    with pytest.raises(WeatherSourceUnavailable):
        await _fetch_metar(side_effect=httpx.ConnectError("no route"))
