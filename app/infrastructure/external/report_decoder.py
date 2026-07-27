"""Full human-readable decode of a METAR/TAF — every group, including RMK.

Complements the classification parser: where ``parse_metar``/``parse_taf``
extract only the fields needed to classify and summarize, this walks EVERY token
and explains it, so nothing (RVR, runway state, NOSIG, RMK/QFE, …) is hidden.
Any group we do not recognize is shown verbatim rather than dropped, so "all
data" is always present.
"""

import re

from app.infrastructure.external.report_tokens import (
    is_bare_int,
    is_fraction_sm,
    parse_altimeter,
    parse_sm_fraction,
    parse_temp_dew,
    parse_weather,
    parse_wind,
)

_TIME_RE = re.compile(r"^(\d{2})(\d{2})(\d{2})Z$")
_WIND_VAR_RE = re.compile(r"^(\d{3})V(\d{3})$")
_RVR_RE = re.compile(
    r"^R(?P<rwy>\d{2}[LCR]?)/(?P<lo>[PM]?\d{3,4})"
    r"(?:V(?P<hi>[PM]?\d{3,4}))?(?P<trend>[UDN])?(?P<ft>FT)?$"
)
_RUNWAY_STATE_RE = re.compile(r"^R(?P<rwy>\d{2}[LCR]?|88|99)/(?P<state>.+)$")
_CLOUD_RE = re.compile(
    r"^(?P<cover>FEW|SCT|BKN|OVC|VV)(?P<height>\d{3})(?P<type>CB|TCU)?$"
)
_QFE_RE = re.compile(r"^QFE(?P<a>\d{3,4})(?:/(?P<b>\d{3,4}))?$")
_SLP_RE = re.compile(r"^SLP(?P<v>\d{3})$")
_METERS_RE = re.compile(r"^(\d{4})$")

_COVERAGE = {
    "FEW": "Few clouds",
    "SCT": "Scattered clouds",
    "BKN": "Broken clouds",
    "OVC": "Overcast",
    "VV": "Vertical visibility",
}
_CLOUD_TYPE = {"CB": "cumulonimbus", "TCU": "towering cumulus"}
_SKY_CLEAR = {
    "SKC": "Sky clear",
    "CLR": "Sky clear (no clouds below 12,000 ft, automated)",
    "NSC": "No significant cloud",
    "NCD": "No cloud detected (automated)",
}
_MODIFIERS = {
    "AUTO": "Automated observation (no human intervention)",
    "COR": "Corrected report",
    "CCA": "Corrected report",
    "NIL": "NIL — no data available",
    "AMD": "Amended report",
}

# RMK codes decoded as-is (single token).
_T_GROUP_RE = re.compile(r"^T([01])(\d{3})([01])(\d{3})$")
_SIMPLE_REMARKS = {
    "AO1": "AO1 — automated station without a precipitation sensor",
    "AO2": "AO2 — automated station with a precipitation sensor",
    "$": "$ — automated station needs maintenance",
    "SLPNO": "Sea-level pressure not available",
    "PRESRR": "Pressure rising rapidly",
    "PRESFR": "Pressure falling rapidly",
    "PNO": "Hourly precipitation amount not available",
    "RVRNO": "Runway visual range not available",
    "TSNO": "Thunderstorm sensor not available",
    "PWINO": "Present-weather sensor not available",
    "FZRANO": "Freezing-rain sensor not available",
}


def _decode_time(match: re.Match) -> str:
    return f"Observed: day {int(match[1])} of the month at {match[2]}:{match[3]} UTC"


def _decode_wind(token: str, wind: tuple[int | None, int, int | None]) -> str:
    direction, speed, gust = wind
    if speed == 0 and direction is None:
        return "Wind: calm"
    heading = "variable direction" if direction is None else f"from {direction:03d}°"
    text = f"Wind: {heading} at {speed} kt"
    if gust:
        text += f", gusting to {gust} kt"
    return text


def _decode_visibility_sm(token: str) -> str:
    body = token[:-2]
    prefix = suffix = ""
    if body.startswith("P"):
        body, suffix = body[1:], " or more"
    elif body.startswith("M"):
        body, prefix = body[1:], "less than "
    try:
        value = parse_sm_fraction(body)
    except (ValueError, ZeroDivisionError):
        return f"Visibility: {token}"
    return f"Visibility: {prefix}{value:g} statute miles{suffix}"


def _decode_meters(token: str) -> str:
    meters = int(token)
    if meters >= 9999:
        return "Visibility: 10 km or more"
    if meters >= 1000:
        return f"Visibility: {meters} m ({meters / 1000:g} km)"
    return f"Visibility: {meters} m"


def _decode_rvr(match: re.Match) -> str:
    def _val(raw: str | None) -> str:
        if raw is None:
            return ""
        more = raw.startswith("P")
        less = raw.startswith("M")
        digits = raw.lstrip("PM")
        text = f"{int(digits)} m"
        if more:
            text += " or more"
        if less:
            text = "less than " + text
        return text

    text = f"Runway {match['rwy']} visual range: {_val(match['lo'])}"
    if match["hi"]:
        text += f" varying to {_val(match['hi'])}"
    trend = {"U": "increasing", "D": "decreasing", "N": "no change"}.get(
        match["trend"] or ""
    )
    if trend:
        text += f", {trend}"
    if match["ft"]:
        text = text.replace(" m", " ft")
    return text


def _decode_runway_state(match: re.Match) -> str:
    rwy = match["rwy"]
    where = "all runways" if rwy in ("88", "99") else f"runway {rwy}"
    state = match["state"]
    if state == "SNOCLO":
        return f"Runway state: {where} closed due to snow"
    if state.startswith("CLRD"):
        friction = state[4:]
        note = _friction(friction)
        return f"Runway state: {where} contamination cleared{note}"
    if state == "//////":
        return f"Runway state: {where} not reported"
    return f"Runway state: {where} — {state}"


def _friction(code: str) -> str:
    if not code or code == "//":
        return ""
    if code.isdigit():
        value = int(code)
        if value <= 90:
            return f", braking coefficient {value / 100:.2f}"
        actions = {
            91: "poor",
            92: "medium/poor",
            93: "medium",
            94: "medium/good",
            95: "good",
        }
        if value in actions:
            return f", braking action {actions[value]}"
        if value == 99:
            return ", braking unreliable"
    return ""


def _decode_cloud(match: re.Match) -> str:
    cover = _COVERAGE[match["cover"]]
    height = int(match["height"]) * 100
    if match["cover"] == "VV":
        text = f"Vertical visibility: {height} ft"
    else:
        text = f"{cover} at {height} ft"
    if match["type"]:
        text += f" ({_CLOUD_TYPE[match['type']]})"
    return text


def _decode_altimeter(inhg: float | None, hpa: int | None) -> str:
    if hpa is not None:
        return f"Altimeter (QNH): {hpa} hPa"
    return f"Altimeter (QNH): {inhg:.2f} inHg"


def _decode_temp_group(match: re.Match) -> str:
    def _tenths(sign: str, digits: str) -> float:
        value = int(digits) / 10
        return -value if sign == "1" else value

    temp = _tenths(match[1], match[2])
    dew = _tenths(match[3], match[4])
    return f"Precise temperature {temp:.1f}°C, dewpoint {dew:.1f}°C"


def _decode_remarks(tokens: list[str]) -> list[str]:
    lines: list[str] = []
    leftover: list[str] = []
    for token in tokens:
        if token in _SIMPLE_REMARKS:
            lines.append(_SIMPLE_REMARKS[token])
            continue
        qfe = _QFE_RE.match(token)
        if qfe:
            label = "QFE (pressure at field elevation):"
            if qfe["b"]:
                lines.append(f"{label} {int(qfe['a'])} mmHg ({int(qfe['b'])} hPa)")
            else:
                lines.append(f"{label} {int(qfe['a'])} hPa")
            continue
        slp = _SLP_RE.match(token)
        if slp:
            value = int(slp["v"])
            hpa = 1000 + value / 10 if value < 500 else 900 + value / 10
            lines.append(f"Sea-level pressure: {hpa:.1f} hPa")
            continue
        temp_group = _T_GROUP_RE.match(token)
        if temp_group:
            lines.append(_decode_temp_group(temp_group))
            continue
        leftover.append(token)
    if leftover:
        lines.append("Other remarks: " + " ".join(leftover))
    return lines


def decode_metar(raw: str) -> list[str]:
    """Return a full group-by-group plain-English decode of ``raw``."""
    tokens = raw.split()
    lines: list[str] = []
    index = 0
    count = len(tokens)

    if index < count and tokens[index] in ("METAR", "SPECI"):
        lines.append(
            "SPECI — special (off-schedule) report"
            if tokens[index] == "SPECI"
            else "METAR — routine scheduled report"
        )
        index += 1
    if index < count:
        lines.append(f"Station: {tokens[index]}")
        index += 1

    while index < count:
        token = tokens[index]
        if token == "RMK":
            lines.append("Remarks (RMK):")
            lines.extend(_decode_remarks(tokens[index + 1 :]))
            break
        text, consumed = _decode_metar_token(token, tokens, index)
        lines.append(text)
        index += consumed
    return lines


def _decode_metar_token(token: str, tokens: list[str], index: int) -> tuple[str, int]:
    time_match = _TIME_RE.match(token)
    if time_match:
        return _decode_time(time_match), 1
    if token in _MODIFIERS:
        return _MODIFIERS[token], 1
    if token == "CAVOK":
        return (
            "CAVOK — visibility 10 km or more, no cloud below 5000 ft / MSA, "
            "no CB or TCU, no significant weather"
        ), 1
    wind = parse_wind(token)
    if wind is not None:
        return _decode_wind(token, wind), 1
    var = _WIND_VAR_RE.match(token)
    if var:
        return f"Wind direction variable between {int(var[1])}° and {int(var[2])}°", 1
    if (
        is_bare_int(token)
        and index + 1 < len(tokens)
        and is_fraction_sm(tokens[index + 1])
    ):
        value = int(token) + parse_sm_fraction(tokens[index + 1][:-2])
        return f"Visibility: {value:g} statute miles", 2
    if token.endswith("SM"):
        return _decode_visibility_sm(token), 1
    rvr = _RVR_RE.match(token)
    if rvr:
        return _decode_rvr(rvr), 1
    weather = parse_weather(token)
    if weather is not None:
        return f"Weather: {weather}", 1
    cloud = _CLOUD_RE.match(token)
    if cloud:
        return _decode_cloud(cloud), 1
    if token in _SKY_CLEAR:
        return _SKY_CLEAR[token], 1
    if _METERS_RE.match(token):
        return _decode_meters(token), 1
    temp_dew = parse_temp_dew(token)
    if temp_dew is not None:
        return f"Temperature: {temp_dew[0]}°C, dewpoint: {temp_dew[1]}°C", 1
    altimeter = parse_altimeter(token)
    if altimeter is not None:
        return _decode_altimeter(*altimeter), 1
    if token.startswith("RE") and len(token) > 2:
        recent = parse_weather(token[2:])
        if recent is not None:
            return f"Recent weather: {recent}", 1
    if token == "NOSIG":
        return "NOSIG — no significant change expected in the next 2 hours", 1
    if token == "BECMG":
        return "Trend BECMG — conditions gradually becoming:", 1
    if token in ("TEMPO", "INTER"):
        return "Trend TEMPO — temporary fluctuations:", 1
    runway = _RUNWAY_STATE_RE.match(token)
    if runway:
        return _decode_runway_state(runway), 1
    return f"{token} — (not decoded)", 1


# ── TAF ──────────────────────────────────────────────────────────────────────

_VALIDITY_RE = re.compile(r"^(\d{2})(\d{2})/(\d{2})(\d{2})$")
_FM_RE = re.compile(r"^FM(\d{2})(\d{2})(\d{2})$")
_PROB_RE = re.compile(r"^PROB(\d{2})$")


def _hour(hh: str) -> str:
    return "24:00 (midnight, end of day)" if hh == "24" else f"{hh}:00"


def _consume_range(tokens: list[str], index: int, lines: list[str], label: str) -> int:
    match = _VALIDITY_RE.match(tokens[index]) if index < len(tokens) else None
    if match:
        lines.append(
            f"{label} between day {int(match[1])} {_hour(match[2])} and "
            f"day {int(match[3])} {_hour(match[4])} UTC:"
        )
        return index + 1
    lines.append(f"{label}:")
    return index


def decode_taf(raw: str) -> list[str]:
    """Return a full group-by-group plain-English decode of a TAF."""
    tokens = raw.split()
    lines: list[str] = []
    index = 0
    count = len(tokens)

    if index < count and tokens[index] == "TAF":
        lines.append("TAF — Terminal Aerodrome Forecast")
        index += 1
    while index < count and tokens[index] in ("AMD", "COR"):
        lines.append(_MODIFIERS.get(tokens[index], tokens[index]))
        index += 1
    if index < count:
        lines.append(f"Station: {tokens[index]}")
        index += 1
    if index < count and (issue := _TIME_RE.match(tokens[index])):
        lines.append(f"Issued: day {int(issue[1])} at {issue[2]}:{issue[3]} UTC")
        index += 1
    if index < count and (valid := _VALIDITY_RE.match(tokens[index])):
        lines.append(
            f"Valid: from day {int(valid[1])} {_hour(valid[2])} UTC "
            f"to day {int(valid[3])} {_hour(valid[4])} UTC"
        )
        index += 1

    while index < count:
        token = tokens[index]
        fm = _FM_RE.match(token)
        if fm:
            lines.append(f"From day {int(fm[1])} at {fm[2]}:{fm[3]} UTC:")
            index += 1
            continue
        prob = _PROB_RE.match(token)
        if prob:
            label = f"Probability {int(prob[1])}%"
            index += 1
            if index < count and tokens[index] == "TEMPO":
                label += " (temporary)"
                index += 1
            index = _consume_range(tokens, index, lines, label)
            continue
        if token == "BECMG":
            index = _consume_range(tokens, index + 1, lines, "Becoming")
            continue
        if token in ("TEMPO", "INTER"):
            index = _consume_range(tokens, index + 1, lines, "Temporarily")
            continue
        text, consumed = _decode_metar_token(token, tokens, index)
        lines.append(text)
        index += consumed
    return lines
