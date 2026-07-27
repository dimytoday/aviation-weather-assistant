"""Airport-metadata service — name/IATA/country for display headers.

Airport data is static, so successful lookups are memoized process-wide (a plain
dict; the dataset is tiny per run). Lookups are best-effort: a miss or a
transient failure returns ``None`` and is NOT cached, so the header simply falls
back to the ICAO code and a later request can still succeed.
"""

from app.domain.entities import Airport
from app.infrastructure.external.interfaces import WeatherClient

_cache: dict[str, Airport] = {}


def _clear_cache() -> None:
    """Reset the process-wide cache (used by tests)."""
    _cache.clear()


class AirportService:
    def __init__(self, weather_client: WeatherClient) -> None:
        self._weather_client = weather_client

    async def get(self, icao: str) -> Airport | None:
        if icao in _cache:
            return _cache[icao]
        airport = await self._weather_client.fetch_airport(icao)
        if airport is not None:
            _cache[icao] = airport
        return airport
