"""Current-weather (METAR) service: fetch, parse, classify, summarize, cache.

``get_current`` is the main path (§2.12):
  fresh cache → serve it; else fetch → parse → summarize → cache → serve.
On ``WeatherSourceUnavailable`` during the fetch, if ANY cached row exists (even
expired) it is served with ``is_stale=True`` and the LLM is not called again;
if no row exists at all, the error propagates (→ 503). ``StationNotReporting``
(empty response or unparseable METAR) has no fallback and always propagates.
"""

from datetime import datetime, timedelta

import structlog

from app.domain.entities import DecodedMetar, WeatherBriefing
from app.domain.enums import FlightCategory
from app.infrastructure.db.models import AirportCache
from app.infrastructure.db.repositories.cache_repository import CacheRepository
from app.infrastructure.external.interfaces import (
    WeatherClient,
    WeatherSourceUnavailable,
)
from app.infrastructure.external.metar_parser import MetarParseError, parse_metar
from app.services.llm_service import LLMSummaryService
from app.utils.time import utcnow

logger = structlog.get_logger(__name__)

_CACHE_TTL = timedelta(minutes=10)


class StationNotReporting(Exception):
    """The station returned no usable METAR (empty response or unparseable)."""

    def __init__(self, icao: str) -> None:
        super().__init__(f"station {icao} is not reporting")
        self.icao = icao


class WeatherService:
    def __init__(
        self,
        weather_client: WeatherClient,
        llm_service: LLMSummaryService,
        cache_repository: CacheRepository,
    ) -> None:
        self._weather_client = weather_client
        self._llm_service = llm_service
        self._cache = cache_repository

    async def get_current(self, icao: str) -> WeatherBriefing:
        fresh = await self._cache.get_fresh(icao)
        if fresh is not None:
            return self._briefing_from_cache(fresh, is_stale=False)

        try:
            raw_metar = await self._weather_client.fetch_raw_metar(icao)
        except WeatherSourceUnavailable:
            stale = await self._cache.get_any(icao)
            if stale is not None:
                logger.warning("serving_stale_cache", icao=icao)
                return self._briefing_from_cache(stale, is_stale=True)
            raise  # no cache at all → propagate (503)

        if raw_metar is None:
            raise StationNotReporting(icao)
        try:
            metar = parse_metar(raw_metar)
        except MetarParseError as exc:
            raise StationNotReporting(icao) from exc

        summary, source = await self._llm_service.summarize(metar)

        now = utcnow()
        await self._cache.upsert(
            icao=icao,
            raw_metar=metar.raw_text,
            parsed_metar=self._metar_to_dict(metar),
            flight_category=metar.flight_category,
            llm_summary=summary,
            summary_source=source,
            fetched_at=now,
            expires_at=now + _CACHE_TTL,
        )
        return WeatherBriefing(
            metar=metar, summary=summary, summary_source=source, is_stale=False
        )

    # ── cache (de)serialization ──────────────────────────────────────────
    # Round-tripping DecodedMetar through the JSON cache is a caching concern,
    # so it lives here, not on the domain entity.

    def _briefing_from_cache(
        self, row: AirportCache, is_stale: bool
    ) -> WeatherBriefing:
        return WeatherBriefing(
            metar=self._metar_from_dict(row.parsed_metar),
            summary=row.llm_summary or "",
            summary_source=row.summary_source,
            is_stale=is_stale,
        )

    @staticmethod
    def _metar_to_dict(metar: DecodedMetar) -> dict:
        return {
            "icao": metar.icao,
            "wind_direction": metar.wind_direction,
            "wind_speed_kt": metar.wind_speed_kt,
            "visibility_sm": metar.visibility_sm,
            "ceiling_ft": metar.ceiling_ft,
            "flight_category": metar.flight_category.value,
            "observed_at": metar.observed_at.isoformat(),
            "raw_text": metar.raw_text,
            "wind_gust_kt": metar.wind_gust_kt,
            "temperature_c": metar.temperature_c,
            "dewpoint_c": metar.dewpoint_c,
            "altimeter_inhg": metar.altimeter_inhg,
            "visibility_meters": metar.visibility_meters,
            "altimeter_hpa": metar.altimeter_hpa,
            "weather": metar.weather,
        }

    @staticmethod
    def _metar_from_dict(data: dict) -> DecodedMetar:
        return DecodedMetar(
            icao=data["icao"],
            wind_direction=data["wind_direction"],
            wind_speed_kt=data["wind_speed_kt"],
            visibility_sm=data["visibility_sm"],
            ceiling_ft=data["ceiling_ft"],
            flight_category=FlightCategory(data["flight_category"]),
            observed_at=datetime.fromisoformat(data["observed_at"]),
            raw_text=data["raw_text"],
            wind_gust_kt=data["wind_gust_kt"],
            temperature_c=data["temperature_c"],
            dewpoint_c=data["dewpoint_c"],
            altimeter_inhg=data["altimeter_inhg"],
            visibility_meters=data.get("visibility_meters"),
            altimeter_hpa=data.get("altimeter_hpa"),
            weather=data.get("weather"),
        )
