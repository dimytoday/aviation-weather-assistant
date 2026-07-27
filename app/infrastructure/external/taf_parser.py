"""Deterministic TAF parser.

A TAF is one baseline forecast plus change groups. ``FM``/``BECMG`` are LASTING
changes that update the running baseline; ``TEMPO``/``PROB``/``INTER`` are
temporary OVERLAYS that inherit the baseline's un-restated fields but never
change it. Fields not restated in a group carry forward (carry-forward), and
hour ``24`` in a validity slot means 00:00 of the following day.

Known limitation (inherited from the report grammar): overlays inherit fields
by TEXTUAL position, not by matching their chronological window to the lasting
period that actually contains them — fine for the overwhelmingly common case
where change groups are listed in time order.
"""

import re
from datetime import datetime, timedelta

from app.domain.entities import DecodedTaf, TafPeriod
from app.domain.rules import classify_flight_category
from app.infrastructure.external.report_tokens import (
    compute_ceiling_ft,
    is_bare_int,
    is_fraction_sm,
    meters_to_visibility_sm,
    parse_cloud,
    parse_meters,
    parse_sm_fraction,
    parse_visibility_sm,
    parse_wind,
    resolve_calendar_datetime,
    resolve_ddhh,
)
from app.utils.time import utcnow

_ISSUE_TIME_RE = re.compile(r"^\d{6}Z$")
_VALIDITY_RE = re.compile(r"^\d{4}/\d{4}$")
_FM_RE = re.compile(r"^FM\d{6}$")
_PROB_RE = re.compile(r"^PROB\d{2}$")
_SKY_CLEAR = frozenset({"SKC", "CLR", "NSC", "NCD"})
_LASTING_KINDS = frozenset({"BASE", "FM", "BECMG"})


class TafParseError(Exception):
    """Raised when a TAF string cannot be parsed into usable periods."""


def parse_taf(raw: str, now: datetime | None = None) -> DecodedTaf:
    """Parse a raw TAF string into a :class:`DecodedTaf` with classified periods.

    ``now`` is the reference for resolving day-of-month timestamps (injectable
    for deterministic tests).
    """
    reference = now or utcnow()
    tokens = raw.split()
    index = 0
    if index < len(tokens) and tokens[index] == "TAF":
        index += 1
    while index < len(tokens) and tokens[index] in ("AMD", "COR"):
        index += 1
    if index >= len(tokens):
        raise TafParseError(f"no station in TAF: {raw!r}")
    icao = tokens[index]
    index += 1

    issued_at: datetime | None = None
    if index < len(tokens) and _ISSUE_TIME_RE.match(tokens[index]):
        token = tokens[index]
        issued_at = resolve_calendar_datetime(
            int(token[0:2]), int(token[2:4]), int(token[4:6]), reference
        )
        index += 1

    if index >= len(tokens) or not _VALIDITY_RE.match(tokens[index]):
        raise TafParseError(f"missing validity period in TAF: {raw!r}")
    anchor = issued_at or reference
    valid_from, valid_to = _parse_validity(tokens[index], anchor)
    index += 1
    if issued_at is None:
        issued_at = valid_from

    segments = _split_segments(tokens[index:])
    _resolve_times(segments, valid_from, valid_to, issued_at)
    periods = _build_periods(segments)
    return DecodedTaf(
        icao=icao,
        issued_at=issued_at,
        valid_from=valid_from,
        valid_to=valid_to,
        periods=tuple(periods),
        raw_text=raw.strip(),
    )


def _parse_validity(token: str, reference: datetime) -> tuple[datetime, datetime]:
    start, _, end = token.partition("/")
    return (
        resolve_ddhh(int(start[0:2]), int(start[2:4]), reference),
        resolve_ddhh(int(end[0:2]), int(end[2:4]), reference),
    )


def _parse_fm_time(digits: str, reference: datetime) -> datetime:
    day, hour, minute = int(digits[0:2]), int(digits[2:4]), int(digits[4:6])
    if hour == 24:
        base = resolve_calendar_datetime(day, 0, minute, reference)
        return base + timedelta(days=1)
    return resolve_calendar_datetime(day, hour, minute, reference)


def _split_segments(tokens: list[str]) -> list[dict]:
    """Break the post-validity tokens into baseline + change-group segments."""
    segments: list[dict] = []
    current: dict = {"kind": "BASE", "indicator": None, "time": None, "tokens": []}
    i = 0
    count = len(tokens)
    while i < count:
        token = tokens[i]
        if _FM_RE.match(token):
            segments.append(current)
            current = {
                "kind": "FM",
                "indicator": "FM",
                "time": token[2:],
                "tokens": [],
            }
            i += 1
            continue
        if token in ("BECMG", "TEMPO", "INTER"):
            time = None
            if i + 1 < count and _VALIDITY_RE.match(tokens[i + 1]):
                time = tokens[i + 1]
                i += 1
            segments.append(current)
            current = {
                "kind": token,
                "indicator": token,
                "time": time,
                "tokens": [],
            }
            i += 1
            continue
        if _PROB_RE.match(token):
            indicator = token
            if i + 1 < count and tokens[i + 1] == "TEMPO":
                indicator = f"{token} TEMPO"
                i += 1
            time = None
            if i + 1 < count and _VALIDITY_RE.match(tokens[i + 1]):
                time = tokens[i + 1]
                i += 1
            segments.append(current)
            current = {
                "kind": "PROB",
                "indicator": indicator,
                "time": time,
                "tokens": [],
            }
            i += 1
            continue
        current["tokens"].append(token)
        i += 1
    segments.append(current)
    return segments


def _resolve_times(
    segments: list[dict],
    valid_from: datetime,
    valid_to: datetime,
    reference: datetime,
) -> None:
    """Assign start/end datetimes to each segment (mutates in place)."""
    for segment in segments:
        kind = segment["kind"]
        if kind == "BASE":
            segment["start"] = valid_from
        elif kind == "FM":
            segment["start"] = _parse_fm_time(segment["time"], reference)
        elif segment["time"] is not None:
            start, end = _parse_validity(segment["time"], reference)
            segment["start"] = start
            segment["range_end"] = end
        else:  # a change group without an explicit range — span whole validity
            segment["start"] = valid_from
            segment["range_end"] = valid_to

    # A lasting period runs until the NEXT lasting change starts (overlays in
    # between do not truncate it), or until the overall validity end.
    lasting = [s for s in segments if s["kind"] in _LASTING_KINDS]
    for position, segment in enumerate(lasting):
        if position + 1 < len(lasting):
            segment["end"] = lasting[position + 1]["start"]
        else:
            segment["end"] = valid_to
    for segment in segments:
        if segment["kind"] not in _LASTING_KINDS:
            segment["end"] = segment["range_end"]


def _parse_segment_fields(tokens: list[str]) -> dict:
    """Extract the fields present in one segment (absent keys carry forward)."""
    fields: dict = {}
    layers: list[tuple[str, int]] = []
    sky_restated = False
    i = 0
    count = len(tokens)
    while i < count:
        token = tokens[i]
        if "wind_speed_kt" not in fields:
            wind = parse_wind(token)
            if wind is not None:
                (
                    fields["wind_direction"],
                    fields["wind_speed_kt"],
                    fields["wind_gust_kt"],
                ) = wind
                i += 1
                continue
        if token == "CAVOK":
            fields["visibility_sm"] = 10.0
            sky_restated = True
            i += 1
            continue
        if token in _SKY_CLEAR:
            sky_restated = True
            i += 1
            continue
        if (
            "visibility_sm" not in fields
            and is_bare_int(token)
            and i + 1 < count
            and is_fraction_sm(tokens[i + 1])
        ):
            fields["visibility_sm"] = int(token) + parse_sm_fraction(tokens[i + 1][:-2])
            i += 2
            continue
        if "visibility_sm" not in fields and token.endswith("SM"):
            statute = parse_visibility_sm(token)
            if statute is not None:
                fields["visibility_sm"] = statute
                i += 1
                continue
        if "visibility_sm" not in fields:
            meters = parse_meters(token)
            if meters is not None:
                fields["visibility_sm"] = meters_to_visibility_sm(meters)
                i += 1
                continue
        cloud = parse_cloud(token)
        if cloud is not None:
            layers.append(cloud)
            sky_restated = True
            i += 1
            continue
        i += 1
    if sky_restated:
        # Restating the sky sets the ceiling explicitly, even to None (lifted).
        fields["ceiling_ft"] = compute_ceiling_ft(layers)
    return fields


def _build_periods(segments: list[dict]) -> list[TafPeriod]:
    baseline: dict = {}
    periods: list[TafPeriod] = []
    for segment in segments:
        fields = _parse_segment_fields(segment["tokens"])
        if segment["kind"] in _LASTING_KINDS:
            baseline.update(fields)
            resolved = dict(baseline)
        else:
            resolved = dict(baseline)
            resolved.update(fields)
        visibility = resolved.get("visibility_sm")
        ceiling = resolved.get("ceiling_ft")
        category = classify_flight_category(
            ceiling, visibility if visibility is not None else 10.0
        )
        periods.append(
            TafPeriod(
                valid_from=segment["start"],
                valid_to=segment["end"],
                flight_category=category,
                change_indicator=segment["indicator"],
                wind_direction=resolved.get("wind_direction"),
                wind_speed_kt=resolved.get("wind_speed_kt"),
                wind_gust_kt=resolved.get("wind_gust_kt"),
                visibility_sm=visibility,
                ceiling_ft=ceiling,
            )
        )
    return periods
