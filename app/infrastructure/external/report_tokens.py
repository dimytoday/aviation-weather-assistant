"""Shared token grammar for the METAR and TAF parsers.

Both parsers walk a whitespace-split report token by token and share the same
wind / cloud / temperature / altimeter / visibility grammar and the same
day-of-month → datetime resolution. Keeping that grammar here (rather than
duplicated in each parser) means a fix to, say, m/s wind conversion lands once.

Pure functions only — no I/O, no domain imports beyond what a token needs.
"""

import re
from datetime import UTC, datetime, timedelta

_KT_PER_MPS = 1.9438444924406
_METERS_PER_SM = 1609.344

_WIND_RE = re.compile(
    r"^(?P<dir>\d{3}|VRB)(?P<spd>\d{2,3})(?:G(?P<gust>\d{2,3}))?(?P<unit>KT|MPS)$"
)
_CLOUD_RE = re.compile(r"^(?P<cover>FEW|SCT|BKN|OVC|VV)(?P<height>\d{3})")
_TEMP_RE = re.compile(r"^(?P<t>M?\d{2})/(?P<d>M?\d{2})$")
_ALTIMETER_RE = re.compile(r"^(?P<kind>[AQ])(?P<value>\d{4})$")
_METERS_RE = re.compile(r"^(?P<m>\d{4})(?:NDV)?$")
_FRACTION_SM_RE = re.compile(r"^\d/\dSM$")
_BARE_INT_RE = re.compile(r"^\d{1,2}$")

# Present-weather group: optional intensity/proximity + optional descriptor +
# zero-or-more phenomena codes (FAA/WMO METAR weather).
_WEATHER_RE = re.compile(
    r"^(?P<intensity>[+-]|VC)?"
    r"(?P<descriptor>MI|PR|BC|DR|BL|SH|TS|FZ)?"
    r"(?P<phenomena>(?:DZ|RA|SN|SG|IC|PL|GR|GS|UP|BR|FG|FU|VA|DU|SA|HZ|PY|"
    r"PO|SQ|FC|SS|DS)*)$"
)
_WEATHER_INTENSITY = {"-": "light", "+": "heavy"}
_WEATHER_DESCRIPTOR = {
    "MI": "shallow",
    "PR": "partial",
    "BC": "patches of",
    "DR": "drifting",
    "BL": "blowing",
    "SH": "showers",
    "TS": "thunderstorm",
    "FZ": "freezing",
}
_WEATHER_PHENOMENA = {
    "DZ": "drizzle",
    "RA": "rain",
    "SN": "snow",
    "SG": "snow grains",
    "IC": "ice crystals",
    "PL": "ice pellets",
    "GR": "hail",
    "GS": "small hail",
    "UP": "unknown precipitation",
    "BR": "mist",
    "FG": "fog",
    "FU": "smoke",
    "VA": "volcanic ash",
    "DU": "dust",
    "SA": "sand",
    "HZ": "haze",
    "PY": "spray",
    "PO": "dust whirls",
    "SQ": "squalls",
    "FC": "funnel cloud",
    "SS": "sandstorm",
    "DS": "duststorm",
}

# Cloud covers that constitute a ceiling (broken/overcast/vertical visibility).
_CEILING_COVERS = frozenset({"BKN", "OVC", "VV"})


def mps_to_kt(mps: int) -> int:
    """Convert metres-per-second wind to whole knots."""
    return round(mps * _KT_PER_MPS)


def meters_to_sm(meters: int) -> float:
    """Convert metres of visibility to statute miles (2 dp)."""
    return round(meters / _METERS_PER_SM, 2)


def parse_sm_fraction(text: str) -> float:
    """Parse a statute-mile value: ``"1/2"``, ``"3/4"``, ``"1 1/2"``, ``"10"``.

    Uses ``str.partition("/")`` — never ``eval`` — so untrusted report text
    cannot execute anything.
    """
    text = text.strip()
    if " " in text:
        whole, _, frac = text.partition(" ")
        return float(whole) + parse_sm_fraction(frac)
    if "/" in text:
        num, _, den = text.partition("/")
        return float(num) / float(den)
    return float(text)


def parse_wind(token: str) -> tuple[int | None, int, int | None] | None:
    """Parse a wind token → ``(direction, speed_kt, gust_kt)`` or ``None``.

    Direction is ``None`` for calm (``00000KT``) and variable (``VRB``) winds.
    m/s winds (``MPS``) are converted to knots.
    """
    match = _WIND_RE.match(token)
    if match is None:
        return None
    speed = int(match.group("spd"))
    gust = int(match.group("gust")) if match.group("gust") else None
    if match.group("unit") == "MPS":
        speed = mps_to_kt(speed)
        gust = mps_to_kt(gust) if gust is not None else None
    raw_dir = match.group("dir")
    if raw_dir == "VRB" or (raw_dir == "000" and speed == 0):
        direction = None
    else:
        direction = int(raw_dir)
    return direction, speed, gust


def parse_cloud(token: str) -> tuple[str, int] | None:
    """Parse a cloud-layer token → ``(cover, height_ft)`` or ``None``."""
    match = _CLOUD_RE.match(token)
    if match is None:
        return None
    return match.group("cover"), int(match.group("height")) * 100


def compute_ceiling_ft(layers: list[tuple[str, int]]) -> int | None:
    """Lowest BKN/OVC/VV layer height, or ``None`` if there is no ceiling."""
    heights = [h for cover, h in layers if cover in _CEILING_COVERS]
    return min(heights) if heights else None


def parse_temp_dew(token: str) -> tuple[int, int] | None:
    """Parse a ``TT/DD`` token (``M`` = minus) → ``(temp_c, dewpoint_c)``."""
    match = _TEMP_RE.match(token)
    if match is None:
        return None
    return _signed(match.group("t")), _signed(match.group("d"))


def _signed(value: str) -> int:
    return -int(value[1:]) if value.startswith("M") else int(value)


def parse_altimeter(token: str) -> tuple[float | None, int | None] | None:
    """Parse an altimeter token → ``(inhg, hpa)`` with exactly one set, or None.

    ``A2992`` → ``(29.92, None)``; ``Q1013`` → ``(None, 1013)``. The value is
    kept in the reported unit (no conversion) so the display shows what the
    station actually reported.
    """
    match = _ALTIMETER_RE.match(token)
    if match is None:
        return None
    value = int(match.group("value"))
    if match.group("kind") == "A":
        return value / 100.0, None
    return None, value


def parse_visibility_sm(token: str) -> float | None:
    """Parse a statute-mile visibility token (``10SM``/``1/2SM``/``P6SM``).

    A leading ``M`` (less than) or ``P`` (more than) prefix is dropped — the
    numeric value is what matters for classification.
    """
    if not token.endswith("SM"):
        return None
    body = token[:-2]
    if body[:1] in ("M", "P"):
        body = body[1:]
    try:
        return parse_sm_fraction(body)
    except (ValueError, ZeroDivisionError):
        return None


def parse_meters(token: str) -> int | None:
    """Parse a 4-digit metres visibility token → the raw metres value, or None."""
    match = _METERS_RE.match(token)
    if match is None:
        return None
    return int(match.group("m"))


def meters_to_visibility_sm(meters: int) -> float:
    """Metres of visibility → statute miles; ``9999``+ means ≥10 km → 10 sm."""
    if meters >= 9999:
        return 10.0
    return meters_to_sm(meters)


def parse_weather(token: str) -> str | None:
    """Decode a present-weather token to plain English, or ``None``.

    ``"-RA"`` → ``"light rain"``, ``"+TSRA"`` → ``"heavy thunderstorm rain"``,
    ``"VCSH"`` → ``"showers in the vicinity"``, ``"FZFG"`` → ``"freezing fog"``.
    Intensity-only / non-weather tokens return ``None``.
    """
    match = _WEATHER_RE.match(token)
    if match is None:
        return None
    descriptor = match.group("descriptor")
    phenomena = match.group("phenomena")
    if not descriptor and not phenomena:
        return None  # bare intensity or empty is not a weather group
    intensity = match.group("intensity")
    parts: list[str] = []
    if intensity in _WEATHER_INTENSITY:
        parts.append(_WEATHER_INTENSITY[intensity])
    if descriptor:
        parts.append(_WEATHER_DESCRIPTOR[descriptor])
    for start in range(0, len(phenomena), 2):
        parts.append(_WEATHER_PHENOMENA[phenomena[start : start + 2]])
    text = " ".join(parts)
    if intensity == "VC":
        text += " in the vicinity"
    return text


def is_fraction_sm(token: str) -> bool:
    """Whether ``token`` is a bare ``d/dSM`` fraction (mixed-fraction 2nd part)."""
    return _FRACTION_SM_RE.match(token) is not None


def is_bare_int(token: str) -> bool:
    """Whether ``token`` is a 1–2 digit integer (mixed-fraction whole part)."""
    return _BARE_INT_RE.match(token) is not None


def resolve_calendar_datetime(
    day: int, hour: int, minute: int, reference: datetime
) -> datetime:
    """Resolve a day-of-month + time to the full datetime nearest ``reference``.

    METAR/TAF carry only the day of month, so the month/year come from the
    reference (usually "now"). Tries the reference month and its neighbours,
    skips impossible dates (e.g. day 31 in a 30-day month), and returns the
    valid candidate closest in time to the reference — handling month and year
    rollover at the edges.
    """
    candidates: list[datetime] = []
    for month_offset in (-1, 0, 1):
        year = reference.year
        month = reference.month + month_offset
        if month < 1:
            month += 12
            year -= 1
        elif month > 12:
            month -= 12
            year += 1
        try:
            candidates.append(datetime(year, month, day, hour, minute, tzinfo=UTC))
        except ValueError:
            continue
    return min(candidates, key=lambda dt: abs((dt - reference).total_seconds()))


def resolve_ddhh(day: int, hour: int, reference: datetime) -> datetime:
    """Resolve a ``DDHH`` slot; hour ``24`` means 00:00 of the NEXT day."""
    if hour == 24:
        return resolve_calendar_datetime(day, 0, 0, reference) + timedelta(days=1)
    return resolve_calendar_datetime(day, hour, 0, reference)
