"""TAF forecast service.

No cache and no ``cache_repository`` — TAF is fetched and parsed fresh each time
(§2.12), so ``WeatherSourceUnavailable`` has no stale fallback and always
propagates (→ 503). Reuses ``StationNotReporting`` from ``weather_service``.
"""

from app.domain.entities import DecodedTaf
from app.infrastructure.external.interfaces import WeatherClient
from app.infrastructure.external.taf_parser import TafParseError, parse_taf
from app.services.weather_service import StationNotReporting


class TafService:
    def __init__(self, weather_client: WeatherClient) -> None:
        self._weather_client = weather_client

    async def get_taf(self, icao: str) -> DecodedTaf:
        # WeatherSourceUnavailable propagates (no cache fallback for TAF).
        raw_taf = await self._weather_client.fetch_raw_taf(icao)
        if raw_taf is None:
            raise StationNotReporting(icao)
        try:
            return parse_taf(raw_taf)
        except TafParseError as exc:
            raise StationNotReporting(icao) from exc
