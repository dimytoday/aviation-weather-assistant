"""Domain entities — pure business objects handed between layers.

These are framework-free (no SQLAlchemy, no Pydantic) frozen dataclasses, the
middle of the three data models from §3: ORM (how it is stored) ≠ domain (what
``services/`` work with) ≠ Pydantic schema (what the client sees).

Field-set note: §3 shows ``DecodedMetar`` with only 7 illustrative fields. The
real entity keeps those 7 verbatim and in order, then appends the fields that
downstream layers cannot render without — ``raw_text`` (§8 ``raw_metar``),
``wind_gust_kt`` (the "gusting" part of §8 ``wind``), and
``temperature_c``/``dewpoint_c``/``altimeter_inhg`` (§9 bot message). The
appended fields default to ``None`` so a report that omits them still parses.
"""

from dataclasses import dataclass
from datetime import datetime

from app.domain.enums import FlightCategory, SummarySource


@dataclass(frozen=True, slots=True)
class DecodedMetar:
    """A single parsed METAR observation with its classified flight category."""

    # ── §3 fields (exact, in order) ──────────────────────────────────────
    icao: str
    wind_direction: int | None
    wind_speed_kt: int
    visibility_sm: float
    ceiling_ft: int | None
    flight_category: FlightCategory
    observed_at: datetime
    # ── downstream display fields (§8 raw_metar / §9 bot message) ────────
    raw_text: str
    wind_gust_kt: int | None = None
    temperature_c: int | None = None
    dewpoint_c: int | None = None
    altimeter_inhg: float | None = None
    # Original reported units kept beside the normalized values so the display
    # can show what the station actually reported: visibility_meters when
    # reported in metres, altimeter_hpa when reported as Q####. visibility_sm
    # and ceiling_ft stay normalized for FAA classification.
    visibility_meters: int | None = None
    altimeter_hpa: int | None = None
    # decoded present-weather phenomena, e.g. "light rain, mist" (None if none)
    weather: str | None = None


@dataclass(frozen=True, slots=True)
class Airport:
    """Static airport metadata (name / codes / country) for display headers."""

    icao: str
    name: str
    iata: str | None = None
    country: str | None = None


@dataclass(frozen=True, slots=True)
class TafPeriod:
    """One forecast period within a TAF, with its own classified category.

    ``change_indicator`` is the raw group keyword (``FM``/``BECMG``/``TEMPO``/
    ``PROB30``/…) or ``None`` for the initial/base period. Numeric fields are
    the carry-forward-resolved values the parser assigns; ``None`` where a
    value is genuinely unknown for the period.
    """

    valid_from: datetime
    valid_to: datetime
    flight_category: FlightCategory
    change_indicator: str | None
    wind_direction: int | None = None
    wind_speed_kt: int | None = None
    wind_gust_kt: int | None = None
    visibility_sm: float | None = None
    ceiling_ft: int | None = None


@dataclass(frozen=True, slots=True)
class DecodedTaf:
    """A parsed TAF: overall validity window plus its ordered periods.

    ``periods`` is a ``tuple`` (not ``list``) so the whole entity stays truly
    immutable under ``frozen=True``.
    """

    icao: str
    issued_at: datetime
    valid_from: datetime
    valid_to: datetime
    periods: tuple[TafPeriod, ...]
    raw_text: str


@dataclass(frozen=True, slots=True)
class WeatherBriefing:
    """The object ``WeatherService.get_current()`` returns to the API/bot.

    Composition over flattening: it carries every ``DecodedMetar`` field via
    the embedded ``metar`` entity, plus the LLM-summary result and the
    ``is_stale`` flag (§2.12 fallback, read by ``WeatherResponse.from_domain``).
    """

    metar: DecodedMetar
    summary: str
    summary_source: SummarySource
    is_stale: bool = False
