"""airport_cache persistence (METAR only). Repositories never commit."""

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import FlightCategory, SummarySource
from app.infrastructure.db.models import AirportCache
from app.utils.time import ensure_utc, utcnow


class CacheRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_fresh(self, icao: str) -> AirportCache | None:
        """The cached row for ``icao`` only if it has not expired (TTL)."""
        row = await self._session.get(AirportCache, icao)
        if row is None:
            return None
        # ensure_utc on both sides: a naive DB-returned datetime cannot be
        # compared to an aware one without raising.
        if ensure_utc(row.expires_at) <= utcnow():
            return None
        return row

    async def get_any(self, icao: str) -> AirportCache | None:
        """The cached row for ``icao`` regardless of TTL — the §2.12 stale
        fallback. ``None`` only when there is no row for this ICAO at all."""
        return await self._session.get(AirportCache, icao)

    async def upsert(
        self,
        icao: str,
        raw_metar: str,
        parsed_metar: dict,
        flight_category: FlightCategory,
        llm_summary: str | None,
        summary_source: SummarySource,
        fetched_at: datetime,
        expires_at: datetime,
    ) -> AirportCache:
        """Insert or update the cache row for ``icao``.

        ``flight_category``/``summary_source`` are passed as enum members, not
        ``.value`` strings — the model persists ``.value`` via the shared
        ``SAEnum`` (``values_callable``).
        """
        row = await self._session.get(AirportCache, icao)
        if row is None:
            row = AirportCache(icao=icao)
            self._session.add(row)
        row.raw_metar = raw_metar
        row.parsed_metar = parsed_metar
        row.flight_category = flight_category
        row.llm_summary = llm_summary
        row.summary_source = summary_source
        row.fetched_at = fetched_at
        row.expires_at = expires_at
        await self._session.flush()
        return row
