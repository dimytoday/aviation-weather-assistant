"""Unit tests for the deterministic METAR parser (§14 Phase 3, ≥6 reports)."""

from datetime import UTC, datetime

import pytest

from app.domain.enums import FlightCategory
from app.infrastructure.external.metar_parser import MetarParseError, parse_metar

# Fixed reference so day-of-month 25 resolves deterministically.
NOW = datetime(2026, 7, 25, 13, 0, tzinfo=UTC)


def test_basic_vfr_us() -> None:
    metar = parse_metar(
        "METAR KJFK 251200Z 27010KT 10SM FEW250 SCT300 24/17 A3000", now=NOW
    )
    assert metar.icao == "KJFK"
    assert metar.wind_direction == 270
    assert metar.wind_speed_kt == 10
    assert metar.wind_gust_kt is None
    assert metar.visibility_sm == 10.0
    assert metar.visibility_meters is None  # reported in SM, not metres
    assert metar.ceiling_ft is None  # FEW/SCT are not a ceiling
    assert metar.flight_category is FlightCategory.VFR
    assert metar.temperature_c == 24
    assert metar.dewpoint_c == 17
    assert metar.altimeter_inhg == pytest.approx(30.00)  # A3000
    assert metar.altimeter_hpa is None
    assert metar.weather is None  # no present-weather group
    assert metar.observed_at == datetime(2026, 7, 25, 12, 0, tzinfo=UTC)


def test_ifr_bad_ceiling_good_visibility_europe_meters() -> None:
    metar = parse_metar("METAR EGLL 251220Z 24008KT 9999 BKN007 15/13 Q1012", now=NOW)
    assert metar.wind_direction == 240
    assert metar.wind_speed_kt == 8
    assert metar.visibility_sm == 10.0  # 9999 m → unlimited (for classification)
    assert metar.visibility_meters == 9999  # reported unit preserved
    assert metar.ceiling_ft == 700  # BKN007
    assert metar.flight_category is FlightCategory.IFR  # ceiling governs
    # Q1012 is reported in hPa → kept as hPa, not converted to inHg
    assert metar.altimeter_hpa == 1012
    assert metar.altimeter_inhg is None


def test_lifr_negative_temp_ms_wind_russia() -> None:
    metar = parse_metar(
        "METAR UUEE 251230Z 08006MPS 0800 -SN OVC003 M03/M05 Q1008", now=NOW
    )
    assert metar.wind_direction == 80
    assert metar.wind_speed_kt == 12  # 6 m/s → 12 kt
    assert metar.visibility_sm == pytest.approx(0.5, abs=0.05)  # 800 m
    assert metar.visibility_meters == 800  # reported in metres
    assert metar.ceiling_ft == 300  # OVC003
    assert metar.temperature_c == -3
    assert metar.dewpoint_c == -5
    assert metar.altimeter_hpa == 1008  # Q1008
    assert metar.weather == "light snow"  # -SN
    assert metar.flight_category is FlightCategory.LIFR


def test_fog_fractional_visibility_and_vertical_visibility() -> None:
    metar = parse_metar(
        "METAR KMEM 251251Z 09003KT 1/2SM FG VV003 20/19 A2995", now=NOW
    )
    assert metar.wind_direction == 90
    assert metar.wind_speed_kt == 3
    assert metar.visibility_sm == 0.5
    assert metar.ceiling_ft == 300  # VV003 counts as ceiling
    assert metar.flight_category is FlightCategory.LIFR


def test_weather_phenomena_thunderstorm() -> None:
    metar = parse_metar(
        "METAR KMIA 251305Z 09015G25KT 1/2SM +TSRA OVC008 27/24 A2996", now=NOW
    )
    # the safety-relevant case: the summary/message must surface the storm
    assert metar.weather == "heavy thunderstorm rain"
    assert metar.flight_category is FlightCategory.LIFR


def test_weather_phenomena_vicinity_and_multiple_groups() -> None:
    metar = parse_metar(
        "METAR EGLL 251220Z 24008KT 3000 -RA BR VCSH BKN007 15/13 Q1012", now=NOW
    )
    assert metar.weather == "light rain, mist, showers in the vicinity"
    # non-weather tokens are untouched
    assert metar.ceiling_ft == 700  # BKN007
    assert metar.visibility_meters == 3000


def test_freezing_fog() -> None:
    metar = parse_metar(
        "METAR KORD 251251Z 00000KT 1/4SM FZFG VV002 M02/M03 A3005", now=NOW
    )
    assert metar.weather == "freezing fog"


def test_cavok() -> None:
    metar = parse_metar("METAR LFPG 251230Z 22015KT CAVOK 18/10 Q1015", now=NOW)
    assert metar.wind_direction == 220
    assert metar.wind_speed_kt == 15
    assert metar.visibility_sm == 10.0  # normalized for classification
    assert metar.visibility_meters == 9999  # CAVOK is metric (≥10 km)
    assert metar.ceiling_ft is None
    assert metar.altimeter_hpa == 1015  # Q1015
    assert metar.flight_category is FlightCategory.VFR


def test_calm_wind() -> None:
    metar = parse_metar("METAR KDEN 251253Z 00000KT 10SM CLR 25/05 A3010", now=NOW)
    assert metar.wind_direction is None  # calm
    assert metar.wind_speed_kt == 0
    assert metar.ceiling_ft is None
    assert metar.flight_category is FlightCategory.VFR


def test_gusts() -> None:
    metar = parse_metar(
        "METAR KBOS 251254Z 27018G28KT 10SM FEW040 22/12 A2998", now=NOW
    )
    assert metar.wind_speed_kt == 18
    assert metar.wind_gust_kt == 28


def test_mixed_fraction_visibility() -> None:
    metar = parse_metar(
        "METAR KSFO 251256Z 30012KT 1 1/2SM BR BKN006 16/14 A2990", now=NOW
    )
    assert metar.visibility_sm == 1.5
    assert metar.ceiling_ft == 600
    assert metar.flight_category is FlightCategory.IFR  # vis 1.5 & ceiling 600


def test_speci_prefix_station_is_second_token() -> None:
    metar = parse_metar(
        "SPECI KMIA 251305Z 12008KT 1/4SM FG VV002 24/24 A2999", now=NOW
    )
    assert metar.icao == "KMIA"
    assert metar.visibility_sm == 0.25
    assert metar.ceiling_ft == 200
    assert metar.flight_category is FlightCategory.LIFR


def test_trend_group_does_not_corrupt_current_ceiling() -> None:
    # BECMG's OVC005 is a FORECAST ceiling and must be ignored — current sky is
    # SCT250 (no ceiling), so the observation stays VFR.
    metar = parse_metar(
        "METAR KXYZ 251200Z 27010KT 10SM SCT250 24/17 A3000 BECMG FM1300 OVC005",
        now=NOW,
    )
    assert metar.ceiling_ft is None
    assert metar.flight_category is FlightCategory.VFR


def test_remark_section_is_ignored() -> None:
    metar = parse_metar(
        "METAR KABC 251200Z 27010KT 10SM SCT250 24/17 A3000 RMK AO2 SLP123", now=NOW
    )
    assert metar.ceiling_ft is None
    assert metar.flight_category is FlightCategory.VFR


def test_raw_text_preserved() -> None:
    raw = "METAR KJFK 251200Z 27010KT 10SM FEW250 24/17 A3000"
    assert parse_metar(raw, now=NOW).raw_text == raw


def test_empty_string_raises() -> None:
    with pytest.raises(MetarParseError):
        parse_metar("", now=NOW)


def test_no_visibility_raises() -> None:
    with pytest.raises(MetarParseError):
        parse_metar("METAR KJFK 251200Z 27010KT FEW250 24/17 A3000", now=NOW)
