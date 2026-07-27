"""Unit tests for the deterministic TAF parser (§14 Phase 3)."""

from datetime import UTC, datetime

import pytest

from app.domain.enums import FlightCategory
from app.infrastructure.external.taf_parser import TafParseError, parse_taf

NOW = datetime(2026, 7, 25, 13, 0, tzinfo=UTC)


def test_multiple_fm_periods_in_sequence() -> None:
    taf = parse_taf(
        "TAF KJFK 251130Z 2512/2618 24010KT P6SM FEW050 "
        "FM251600 28012KT 6SM BKN020 "
        "FM252200 30008KT P6SM SCT040",
        now=NOW,
    )
    assert taf.icao == "KJFK"
    assert taf.issued_at == datetime(2026, 7, 25, 11, 30, tzinfo=UTC)
    assert taf.valid_from == datetime(2026, 7, 25, 12, 0, tzinfo=UTC)
    assert taf.valid_to == datetime(2026, 7, 26, 18, 0, tzinfo=UTC)
    assert len(taf.periods) == 3

    base, fm1, fm2 = taf.periods

    assert base.change_indicator is None
    assert base.flight_category is FlightCategory.VFR
    assert base.valid_from == datetime(2026, 7, 25, 12, 0, tzinfo=UTC)
    assert base.valid_to == datetime(2026, 7, 25, 16, 0, tzinfo=UTC)
    assert base.wind_direction == 240 and base.wind_speed_kt == 10

    assert fm1.change_indicator == "FM"
    assert fm1.flight_category is FlightCategory.MVFR  # BKN020 ceiling
    assert fm1.valid_from == datetime(2026, 7, 25, 16, 0, tzinfo=UTC)
    assert fm1.valid_to == datetime(2026, 7, 25, 22, 0, tzinfo=UTC)
    assert fm1.ceiling_ft == 2000

    assert fm2.change_indicator == "FM"
    assert fm2.flight_category is FlightCategory.VFR
    assert fm2.valid_from == datetime(2026, 7, 25, 22, 0, tzinfo=UTC)
    assert fm2.valid_to == datetime(2026, 7, 26, 18, 0, tzinfo=UTC)
    assert fm2.wind_direction == 300


def test_hour_24_is_midnight_next_day() -> None:
    reference = datetime(2026, 7, 6, 12, 0, tzinfo=UTC)
    taf = parse_taf("TAF KDEN 052330Z 0600/0624 27010KT 10SM SCT050", now=reference)
    # 0624 → 24:00 of day 06 → 00:00 of day 07
    assert taf.valid_to == datetime(2026, 7, 7, 0, 0, tzinfo=UTC)
    assert taf.periods[-1].valid_to == datetime(2026, 7, 7, 0, 0, tzinfo=UTC)


def test_becmg_carries_wind_forward_when_only_visibility_changes() -> None:
    taf = parse_taf(
        "TAF KSEA 251130Z 2512/2618 20012KT 9999 BKN020 BECMG 2514/2516 4SM BR OVC008",
        now=NOW,
    )
    assert len(taf.periods) == 2
    base, becmg = taf.periods

    assert base.wind_direction == 200 and base.wind_speed_kt == 12
    assert base.flight_category is FlightCategory.MVFR  # BKN020

    assert becmg.change_indicator == "BECMG"
    # wind was NOT restated in the BECMG group → carried forward
    assert becmg.wind_direction == 200
    assert becmg.wind_speed_kt == 12
    assert becmg.visibility_sm == 4.0
    assert becmg.ceiling_ft == 800  # OVC008
    assert becmg.flight_category is FlightCategory.IFR  # ceiling 800 governs
    assert becmg.valid_from == datetime(2026, 7, 25, 14, 0, tzinfo=UTC)
    assert becmg.valid_to == datetime(2026, 7, 26, 18, 0, tzinfo=UTC)


def test_tempo_overlay_does_not_truncate_lasting_period_or_mutate_baseline() -> None:
    taf = parse_taf(
        "TAF KORD 251130Z 2512/2618 25015G25KT P6SM BKN035 "
        "TEMPO 2514/2518 2SM TSRA BKN015 "
        "FM252000 28008KT P6SM SCT040",
        now=NOW,
    )
    assert len(taf.periods) == 3
    base, tempo, fm = taf.periods

    # The FM starts at 20:00, so the base lasts until 20:00 despite the TEMPO
    # sitting inside it (overlays never truncate a lasting period).
    assert base.change_indicator is None
    assert base.valid_to == datetime(2026, 7, 25, 20, 0, tzinfo=UTC)
    assert base.flight_category is FlightCategory.VFR

    assert tempo.change_indicator == "TEMPO"
    assert tempo.valid_from == datetime(2026, 7, 25, 14, 0, tzinfo=UTC)
    assert tempo.valid_to == datetime(2026, 7, 25, 18, 0, tzinfo=UTC)
    assert tempo.wind_direction == 250  # inherited from baseline
    assert tempo.wind_gust_kt == 25
    assert tempo.flight_category is FlightCategory.IFR  # 2SM visibility

    # The TEMPO did not change the baseline: the FM's SCT040 lifts the ceiling.
    assert fm.change_indicator == "FM"
    assert fm.wind_direction == 280
    assert fm.wind_speed_kt == 8
    assert fm.ceiling_ft is None
    assert fm.flight_category is FlightCategory.VFR


def test_prob_tempo_combined_indicator() -> None:
    taf = parse_taf(
        "TAF KJFK 251130Z 2512/2618 24010KT P6SM SCT040 "
        "PROB30 TEMPO 2515/2518 1SM FG VV002",
        now=NOW,
    )
    assert len(taf.periods) == 2
    prob = taf.periods[1]
    assert prob.change_indicator == "PROB30 TEMPO"
    assert prob.flight_category is FlightCategory.LIFR  # 1SM / VV002
    assert prob.ceiling_ft == 200


def test_missing_validity_raises() -> None:
    with pytest.raises(TafParseError):
        parse_taf("TAF KJFK 251130Z 24010KT P6SM", now=NOW)


def test_no_station_raises() -> None:
    with pytest.raises(TafParseError):
        parse_taf("TAF", now=NOW)
