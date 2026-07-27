"""Unit tests for bot message texts — MarkdownV2 correctness (§9, §2.10)."""

from datetime import UTC, datetime

from app.bot.texts import (
    DISCLAIMER_SHORT,
    HELP,
    STALE_DATA_WARNING,
    WELCOME,
    added_to_favorites,
    invalid_icao,
    metar_message,
    removed_from_favorites,
    station_not_reporting,
    taf_message,
)
from app.domain.entities import (
    Airport,
    DecodedMetar,
    DecodedTaf,
    TafPeriod,
    WeatherBriefing,
)
from app.domain.enums import FlightCategory, SummarySource

_MDV2_SPECIALS = set(r"_*[]()~>#+-=|{}.!")


def assert_valid_markdown_v2(text: str) -> None:
    """Every special char outside a code span must be backslash-escaped, and
    code spans must be balanced — otherwise Telegram rejects the message."""
    i = 0
    in_code = False
    while i < len(text):
        ch = text[i]
        if ch == "\\":
            i += 2  # an escaped pair — skip both
            continue
        if ch == "`":
            in_code = not in_code
            i += 1
            continue
        if not in_code and ch in _MDV2_SPECIALS:
            context = text[max(0, i - 25) : i + 5]
            raise AssertionError(f"unescaped {ch!r} at {i}: …{context}…")
        i += 1
    assert not in_code, "unbalanced code span"


def _briefing(is_stale: bool = False) -> WeatherBriefing:
    metar = DecodedMetar(
        icao="UUEE",
        wind_direction=80,
        wind_speed_kt=12,
        visibility_sm=0.5,
        ceiling_ft=300,
        flight_category=FlightCategory.LIFR,
        observed_at=datetime(2026, 7, 25, 12, 30, tzinfo=UTC),
        raw_text="METAR UUEE 251230Z 08006MPS 0800 OVC003 M03/M05 Q1008",
        temperature_c=-3,
        dewpoint_c=-5,
        altimeter_inhg=29.77,
    )
    return WeatherBriefing(
        metar=metar,
        summary="Low IFR: fog, 800 m visibility (period).",
        summary_source=SummarySource.LLM,
        is_stale=is_stale,
    )


def _taf() -> DecodedTaf:
    base = datetime(2026, 7, 25, 12, 0, tzinfo=UTC)
    period = TafPeriod(
        valid_from=base,
        valid_to=datetime(2026, 7, 25, 18, 0, tzinfo=UTC),
        flight_category=FlightCategory.MVFR,
        change_indicator="FM",
    )
    return DecodedTaf(
        icao="KJFK",
        issued_at=base,
        valid_from=base,
        valid_to=datetime(2026, 7, 26, 18, 0, tzinfo=UTC),
        periods=(period,),
        raw_text="TAF KJFK 251130Z 2512/2618 24010KT P6SM SCT040 (1.5)",
    )


# ── static messages are valid MarkdownV2 ─────────────────────────────────────


def test_static_messages_are_valid_markdown_v2() -> None:
    for text in (WELCOME, HELP, DISCLAIMER_SHORT, STALE_DATA_WARNING):
        assert_valid_markdown_v2(text)


def test_welcome_escapes_specials() -> None:
    # "(e.g. KJFK)" and the trailing "." must be escaped
    assert "\\(e\\.g\\." in WELCOME
    assert WELCOME.endswith("planning\\.")


def test_help_escapes_angle_bracket() -> None:
    # ">" is a MarkdownV2 special (from "<ICAO>")
    assert "\\>" in HELP


# ── parameterized notices ────────────────────────────────────────────────────


def test_invalid_icao_escapes_user_input() -> None:
    text = invalid_icao("K.J*K")  # nasty specials in user input
    assert_valid_markdown_v2(text)


def test_station_not_reporting_valid() -> None:
    assert_valid_markdown_v2(station_not_reporting("KJFK"))


def test_favorite_confirmations_valid_and_contain_icao() -> None:
    added = added_to_favorites("KJFK")
    removed = removed_from_favorites("KLAX")
    assert_valid_markdown_v2(added)
    assert_valid_markdown_v2(removed)
    assert "KJFK" in added
    assert "KLAX" in removed


# ── METAR / TAF messages ─────────────────────────────────────────────────────


def test_metar_message_is_valid_markdown_v2() -> None:
    assert_valid_markdown_v2(metar_message(_briefing()))


def test_metar_message_contents() -> None:
    text = metar_message(_briefing())
    assert "🛫 UUEE — 🟣 LIFR" in text  # header, em-dash is safe, unescaped
    assert "📋 Full decode:" in text
    assert "Wind: from 080° at 12 kt" in text  # 6 m/s → 12 kt, decoded
    assert "Overcast at 300 ft" in text  # OVC003
    assert "Temperature: \\-3°C, dewpoint: \\-5°C" in text  # negative temps escaped
    assert "Altimeter \\(QNH\\): 1008 hPa" in text  # Q1008, parens escaped
    assert "`METAR UUEE 251230Z 08006MPS 0800 OVC003 M03/M05 Q1008`" in text
    assert text.rstrip().endswith(DISCLAIMER_SHORT)
    assert STALE_DATA_WARNING not in text  # not stale


def test_metar_message_includes_stale_warning_when_stale() -> None:
    text = metar_message(_briefing(is_stale=True))
    assert STALE_DATA_WARNING in text


def test_metar_message_shows_weather_when_present() -> None:
    metar = DecodedMetar(
        icao="KMIA",
        wind_direction=90,
        wind_speed_kt=15,
        visibility_sm=0.5,
        ceiling_ft=800,
        flight_category=FlightCategory.LIFR,
        observed_at=datetime(2026, 7, 25, 13, 5, tzinfo=UTC),
        raw_text="METAR KMIA 251305Z 09015G25KT 1/2SM +TSRA OVC008 27/24 A2996",
        wind_gust_kt=25,
        temperature_c=27,
        dewpoint_c=24,
        altimeter_inhg=29.96,
        weather="heavy thunderstorm rain",
    )
    briefing = WeatherBriefing(
        metar=metar, summary="Thunderstorm.", summary_source=SummarySource.LLM
    )
    text = metar_message(briefing)
    assert_valid_markdown_v2(text)
    assert "Weather: heavy thunderstorm rain" in text


def test_metar_message_omits_weather_line_when_absent() -> None:
    assert "Weather:" not in metar_message(_briefing())  # fixture has no weather


def test_metar_message_header_with_airport() -> None:
    airport = Airport(icao="UUEE", name="Koltsovo Airport", iata="SVX", country="RU")
    text = metar_message(_briefing(), airport)
    assert_valid_markdown_v2(text)
    assert "Koltsovo Airport" in text  # name
    assert "\\(UUEE · SVX\\)" in text  # ICAO · IATA, parens escaped
    assert "🇷🇺" in text  # country flag


def test_metar_message_header_without_airport_uses_icao() -> None:
    assert "🛫 UUEE — 🟣 LIFR" in metar_message(_briefing())  # airport=None


def test_metar_message_metric_station_shows_hpa_and_metres() -> None:
    metar = DecodedMetar(
        icao="USSS",
        wind_direction=None,
        wind_speed_kt=2,
        visibility_sm=10.0,
        ceiling_ft=None,
        flight_category=FlightCategory.VFR,
        observed_at=datetime(2026, 7, 25, 12, 30, tzinfo=UTC),
        raw_text="METAR USSS 251230Z VRB01MPS 9999 SCT033CB 32/18 Q1016",
        temperature_c=32,
        dewpoint_c=18,
        visibility_meters=9999,  # reported in metres
        altimeter_hpa=1016,  # reported as Q1016
    )
    briefing = WeatherBriefing(
        metar=metar, summary="Clear.", summary_source=SummarySource.LLM
    )
    text = metar_message(briefing)
    assert_valid_markdown_v2(text)
    assert "Visibility: 10 km or more" in text  # decoded from 9999
    assert "Altimeter \\(QNH\\): 1016 hPa" in text  # Q1016 → hPa (parens escaped)
    assert "inHg" not in text  # no inHg for a Q-reporting station
    assert "statute miles" not in text  # no statute miles for a metric station


def test_taf_message_is_valid_markdown_v2() -> None:
    assert_valid_markdown_v2(taf_message(_taf()))


def test_taf_message_contents() -> None:
    text = taf_message(_taf())
    assert "📅 KJFK — Forecast \\(TAF\\)" in text  # parens escaped
    assert "FM: " in text  # period label
    assert "🔵 MVFR" in text
    assert "Raw TAF: `" in text
