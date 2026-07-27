"""aviationweather.gov Data API client.

The source is free and needs no key. A single pooled ``httpx.AsyncClient`` is
built once (``build_http_client``) and injected — never a new client per call,
which would lose connection pooling and leak if unclosed (§2.9).

Two distinct outcomes the caller must tell apart (§14 Phase 3):
- an empty ``200`` body → the station is not reporting → return ``None``;
- an ``httpx.HTTPError`` (timeout, 5xx, network) → the source is down →
  raise :class:`WeatherSourceUnavailable`.
"""

import httpx

from app.domain.entities import Airport
from app.infrastructure.external.interfaces import WeatherSourceUnavailable

_USER_AGENT = (
    "aviation-weather-assistant/0.1 (+https://github.com/aviation-weather-assistant)"
)


def build_http_client(timeout_seconds: float = 10.0) -> httpx.AsyncClient:
    """Build the shared pooled HTTP client with a descriptive User-Agent."""
    return httpx.AsyncClient(
        timeout=timeout_seconds,
        headers={"User-Agent": _USER_AGENT},
    )


class AviationWeatherGovClient:
    """Fetches raw METAR/TAF text from the aviationweather.gov Data API."""

    def __init__(self, base_url: str, http_client: httpx.AsyncClient) -> None:
        self._base_url = base_url.rstrip("/")
        self._http = http_client

    async def fetch_raw_metar(self, icao: str) -> str | None:
        return await self._fetch("metar", icao)

    async def fetch_raw_taf(self, icao: str) -> str | None:
        return await self._fetch("taf", icao)

    async def fetch_airport(self, icao: str) -> Airport | None:
        """Static airport metadata. Best-effort: any failure (network, empty,
        malformed JSON) returns ``None`` so the weather flow is never broken."""
        try:
            response = await self._http.get(
                f"{self._base_url}/airport",
                params={"ids": icao, "format": "json"},
            )
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError):
            return None
        if not data:
            return None
        entry = data[0]
        name = entry.get("name")
        if not name:
            return None
        return Airport(
            icao=entry.get("icaoId") or icao,
            # source is ALL-CAPS with stray whitespace → normalize + title-case
            name=" ".join(str(name).split()).title(),
            iata=entry.get("iataId") or None,
            country=entry.get("country") or None,
        )

    async def _fetch(self, report: str, icao: str) -> str | None:
        url = f"{self._base_url}/{report}"
        try:
            response = await self._http.get(url, params={"ids": icao, "format": "raw"})
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise WeatherSourceUnavailable(
                f"weather source unavailable for {icao}"
            ) from exc
        text = response.text.strip()
        return text or None
