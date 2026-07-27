"""Weather API response schemas (§8).

The domain → Pydantic conversion happens here via ``from_domain`` classmethods,
called by the router right before responding — so an ORM/domain object is never
handed to FastAPI's serializer directly (§3). Numbers are pre-formatted for
humans (``wind``/``visibility``/``ceiling`` as strings, times as
``YYYY-MM-DD HH:MM UTC``).
"""

from pydantic import BaseModel

from app.domain.entities import Airport, DecodedTaf, TafPeriod, WeatherBriefing
from app.domain.enums import FlightCategory
from app.infrastructure.external.report_decoder import decode_metar, decode_taf
from app.utils.formatting import format_ceiling, format_visibility, format_wind
from app.utils.time import format_utc


class WeatherResponse(BaseModel):
    icao: str
    airport_name: str | None
    iata: str | None
    country: str | None
    flight_category: FlightCategory
    summary: str
    wind: str
    visibility: str
    weather: str | None
    ceiling: str
    observed_at: str
    raw_metar: str
    decoded: list[str]
    is_stale: bool

    @classmethod
    def from_domain(
        cls, briefing: WeatherBriefing, airport: Airport | None = None
    ) -> "WeatherResponse":
        metar = briefing.metar
        return cls(
            icao=metar.icao,
            airport_name=airport.name if airport else None,
            iata=airport.iata if airport else None,
            country=airport.country if airport else None,
            flight_category=metar.flight_category,
            summary=briefing.summary,
            wind=format_wind(
                metar.wind_direction, metar.wind_speed_kt, metar.wind_gust_kt
            ),
            visibility=format_visibility(metar.visibility_sm, metar.visibility_meters),
            weather=metar.weather,
            ceiling=format_ceiling(metar.ceiling_ft),
            observed_at=format_utc(metar.observed_at),
            raw_metar=metar.raw_text,
            decoded=decode_metar(metar.raw_text),
            is_stale=briefing.is_stale,
        )


class CategoryResponse(BaseModel):
    icao: str
    flight_category: FlightCategory
    is_stale: bool


class TafPeriodResponse(BaseModel):
    valid_from: str
    valid_to: str
    flight_category: FlightCategory
    change_indicator: str | None

    @classmethod
    def from_domain(cls, period: TafPeriod) -> "TafPeriodResponse":
        return cls(
            valid_from=format_utc(period.valid_from),
            valid_to=format_utc(period.valid_to),
            flight_category=period.flight_category,
            change_indicator=period.change_indicator,
        )


class TafResponse(BaseModel):
    icao: str
    airport_name: str | None
    iata: str | None
    country: str | None
    issued_at: str
    valid_from: str
    valid_to: str
    periods: list[TafPeriodResponse]
    raw_taf: str
    decoded: list[str]

    @classmethod
    def from_domain(
        cls, taf: DecodedTaf, airport: Airport | None = None
    ) -> "TafResponse":
        return cls(
            icao=taf.icao,
            airport_name=airport.name if airport else None,
            iata=airport.iata if airport else None,
            country=airport.country if airport else None,
            issued_at=format_utc(taf.issued_at),
            valid_from=format_utc(taf.valid_from),
            valid_to=format_utc(taf.valid_to),
            periods=[TafPeriodResponse.from_domain(p) for p in taf.periods],
            raw_taf=taf.raw_text,
            decoded=decode_taf(taf.raw_text),
        )
