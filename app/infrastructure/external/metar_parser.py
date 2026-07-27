"""Deterministic METAR parser.

Numbers (wind, visibility, ceiling, temperature) are extracted by this parser,
never by the LLM — that is the safety-critical design decision of the project
(§2.5). The parser walks the report token by token rather than using one giant
regex, so an unrecognised group is simply skipped instead of failing the whole
parse.
"""

import re
from datetime import datetime

from app.domain.entities import DecodedMetar
from app.domain.rules import classify_flight_category
from app.infrastructure.external.report_tokens import (
    compute_ceiling_ft,
    is_bare_int,
    is_fraction_sm,
    meters_to_visibility_sm,
    parse_altimeter,
    parse_cloud,
    parse_meters,
    parse_sm_fraction,
    parse_temp_dew,
    parse_visibility_sm,
    parse_weather,
    parse_wind,
    resolve_calendar_datetime,
)
from app.utils.time import utcnow

# Trend / remark groups describe a FORECAST change, not the current
# observation — their cloud tokens must not corrupt the current ceiling, so the
# token walk stops at the first of these.
_STOP_TOKENS = frozenset(
    {"RMK", "NOSIG", "BECMG", "TEMPO", "INTER", "TREND", "PROB30", "PROB40"}
)
_OBS_TIME_RE = re.compile(r"^\d{6}Z$")
_FM_TREND_RE = re.compile(r"^FM\d{4,6}$")


class MetarParseError(Exception):
    """Raised when a METAR string cannot be parsed into a usable observation."""


def parse_metar(raw: str, now: datetime | None = None) -> DecodedMetar:
    """Parse a raw METAR string into a :class:`DecodedMetar`.

    ``now`` is the reference for resolving the day-of-month timestamp
    (injectable for deterministic tests).
    """
    reference = now or utcnow()
    tokens = raw.split()
    if not tokens:
        raise MetarParseError("empty METAR string")

    index = 0
    if tokens[0] in ("METAR", "SPECI"):
        index = 1  # the station is the second token when the report is prefixed
    if index >= len(tokens):
        raise MetarParseError(f"no station in METAR: {raw!r}")
    icao = tokens[index]
    index += 1

    direction: int | None = None
    speed: int | None = None
    gust: int | None = None
    visibility: float | None = None
    visibility_meters: int | None = None
    layers: list[tuple[str, int]] = []
    weather_phrases: list[str] = []
    temperature: int | None = None
    dewpoint: int | None = None
    altimeter_inhg: float | None = None
    altimeter_hpa: int | None = None
    observed_at: datetime | None = None

    count = len(tokens)
    while index < count:
        token = tokens[index]
        if token in _STOP_TOKENS or _FM_TREND_RE.match(token):
            break

        if observed_at is None and _OBS_TIME_RE.match(token):
            observed_at = resolve_calendar_datetime(
                int(token[0:2]), int(token[2:4]), int(token[4:6]), reference
            )
            index += 1
            continue

        if token == "CAVOK":
            # CAVOK is defined as visibility ≥10 km with no significant cloud →
            # metric ≥10 km for display, no ceiling.
            visibility = 10.0
            visibility_meters = 9999
            index += 1
            continue

        if speed is None:
            wind = parse_wind(token)
            if wind is not None:
                direction, speed, gust = wind
                index += 1
                continue

        # Mixed fraction "1 1/2SM" arrives as two tokens: "1" then "1/2SM".
        if (
            visibility is None
            and is_bare_int(token)
            and index + 1 < count
            and is_fraction_sm(tokens[index + 1])
        ):
            visibility = int(token) + parse_sm_fraction(tokens[index + 1][:-2])
            index += 2
            continue

        if visibility is None and token.endswith("SM"):
            statute = parse_visibility_sm(token)
            if statute is not None:
                visibility = statute
                index += 1
                continue

        if visibility is None:
            meters = parse_meters(token)
            if meters is not None:
                visibility_meters = meters
                visibility = meters_to_visibility_sm(meters)
                index += 1
                continue

        cloud = parse_cloud(token)
        if cloud is not None:
            layers.append(cloud)
            index += 1
            continue

        if temperature is None:
            temp_dew = parse_temp_dew(token)
            if temp_dew is not None:
                temperature, dewpoint = temp_dew
                index += 1
                continue

        if altimeter_inhg is None and altimeter_hpa is None:
            altimeter = parse_altimeter(token)
            if altimeter is not None:
                altimeter_inhg, altimeter_hpa = altimeter
                index += 1
                continue

        weather = parse_weather(token)
        if weather is not None:
            weather_phrases.append(weather)
            index += 1
            continue

        index += 1  # AUTO/COR and other groups we ignore

    if visibility is None:
        raise MetarParseError(f"no visibility in METAR: {raw!r}")
    if speed is None:
        speed = 0  # no wind group → treat as calm rather than fail the parse
    if observed_at is None:
        observed_at = reference

    ceiling_ft = compute_ceiling_ft(layers)
    return DecodedMetar(
        icao=icao,
        wind_direction=direction,
        wind_speed_kt=speed,
        visibility_sm=visibility,
        ceiling_ft=ceiling_ft,
        flight_category=classify_flight_category(ceiling_ft, visibility),
        observed_at=observed_at,
        raw_text=raw.strip(),
        wind_gust_kt=gust,
        temperature_c=temperature,
        dewpoint_c=dewpoint,
        altimeter_inhg=altimeter_inhg,
        visibility_meters=visibility_meters,
        altimeter_hpa=altimeter_hpa,
        weather=", ".join(weather_phrases) or None,
    )
