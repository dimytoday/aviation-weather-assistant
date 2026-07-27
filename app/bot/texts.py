r"""Bot message texts and builders — all MarkdownV2-safe (§9, §2.10).

MarkdownV2 requires every special character to be escaped or Telegram rejects
the whole message (400). Two patterns are used here:

- Plain messages with no intended formatting (WELCOME, HELP, error notices) are
  written in plain English and escaped whole via ``escape_markdown_v2`` — safe
  because there is no markup to preserve.
- ``metar_message``/``taf_message`` are assembled piece by piece: each dynamic
  value is escaped, the raw report goes inside a code span via
  ``escape_code_span``, and the static labels contain no specials. ICAO codes
  are NOT escaped — guaranteed ``[A-Z]{4}`` and safe (§2.10).
"""

from app.domain.entities import Airport, DecodedTaf, WeatherBriefing
from app.domain.rules import category_emoji
from app.infrastructure.external.report_decoder import decode_metar, decode_taf
from app.utils.formatting import country_flag
from app.utils.telegram_text import (
    escape_code_span,
    escape_markdown_v2,
    truncate_for_telegram,
)
from app.utils.time import format_utc

_e = escape_markdown_v2

# Longest a raw report is allowed to be inside a code span (keeps the whole
# message well under Telegram's 4096 limit; real reports are far shorter).
_RAW_LIMIT = 1500

# ── Static messages (escaped whole) ──────────────────────────────────────────

WELCOME = _e(
    "Welcome to Aviation Weather Assistant ✈️\n\n"
    "I translate raw METAR/TAF reports into plain English and tell you\n"
    "whether conditions are VFR, MVFR, IFR, or LIFR.\n\n"
    "Send an airport ICAO code (e.g. KJFK) to get started, "
    "or use the menu below.\n\n"
    "⚠️ For informational purposes only — not for actual flight planning."
)

HELP = _e(
    "Here's what I can do:\n\n"
    "/weather <ICAO> — current conditions and flight category\n"
    "/taf <ICAO> — forecast\n"
    "/favorites — your saved airports\n\n"
    "Example: /weather KJFK"
)

DISCLAIMER_SHORT = _e("⚠️ Informational only — not for flight planning.")
STALE_DATA_WARNING = _e(
    "⚠️ Showing last known data — weather source is temporarily unavailable."
)
WEATHER_SOURCE_UNAVAILABLE = _e(
    "⚠️ The weather source is temporarily unavailable. Please try again shortly."
)
FAVORITES_EMPTY = _e(
    "You have no saved airports yet. Add one from a weather result, "
    "or tap ➕ Add airport."
)
FAVORITES_TITLE = _e("⭐ Your saved airports:")
PROMPT_PICK_ICAO = _e("Which airport? Pick one below or enter a code manually.")
PROMPT_ENTER_ICAO = _e("Send me a 4-letter ICAO code (e.g. KJFK).")


# ── Parameterized notices (built plain, then escaped whole) ──────────────────


def invalid_icao(raw_code: str) -> str:
    return _e(
        f"❌ '{raw_code}' is not a valid ICAO code. Try a 4-letter code like KJFK."
    )


def station_not_reporting(icao: str) -> str:
    return _e(f"🔇 {icao} is not reporting weather right now.")


def added_to_favorites(icao: str) -> str:
    return _e(f"⭐ {icao} added to your favorites.")


def removed_from_favorites(icao: str) -> str:
    return _e(f"🗑 {icao} removed from your favorites.")


# ── METAR / TAF result messages (assembled piece by piece) ───────────────────


def _airport_header(icao: str, airport: Airport | None) -> str:
    """ "Name (ICAO · IATA) 🇨🇨" when known, else just the ICAO code."""
    if airport is None:
        return icao
    codes = airport.icao
    if airport.iata:
        codes += f" · {airport.iata}"
    header = f"{airport.name} ({codes})"
    flag = country_flag(airport.country)
    return f"{header} {flag}" if flag else header


def metar_message(briefing: WeatherBriefing, airport: Airport | None = None) -> str:
    m = briefing.metar
    emoji = category_emoji(m.flight_category)
    header = _e(_airport_header(m.icao, airport))
    lines = [
        f"🛫 {header} — {emoji} {m.flight_category.value}",
        "",
        _e(briefing.summary),
        "",
        _e("📋 Full decode:"),
    ]
    lines.extend(_e(line) for line in decode_metar(m.raw_text))
    if briefing.is_stale:
        lines.append("")
        lines.append(STALE_DATA_WARNING)
    lines.append("")
    raw = escape_code_span(truncate_for_telegram(m.raw_text, limit=_RAW_LIMIT))
    lines.append(f"Raw METAR: `{raw}`")
    lines.append("")
    lines.append(DISCLAIMER_SHORT)
    return "\n".join(lines)


def taf_message(taf: DecodedTaf, airport: Airport | None = None) -> str:
    lines = [
        f"📅 {_e(_airport_header(taf.icao, airport))} — {_e('Forecast (TAF)')}",
        "",
        _e("Flight category by period:"),
    ]
    for period in taf.periods:
        label = period.change_indicator or "Base"
        emoji = category_emoji(period.flight_category)
        lines.append(
            f"{_e(label)}: {_e(format_utc(period.valid_from))} → "
            f"{_e(format_utc(period.valid_to))} — "
            f"{emoji} {period.flight_category.value}"
        )
    lines.append("")
    lines.append(_e("📋 Full decode:"))
    lines.extend(_e(line) for line in decode_taf(taf.raw_text))
    lines.append("")
    raw = escape_code_span(truncate_for_telegram(taf.raw_text, limit=_RAW_LIMIT))
    lines.append(f"Raw TAF: `{raw}`")
    lines.append("")
    lines.append(DISCLAIMER_SHORT)
    return "\n".join(lines)
