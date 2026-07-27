"""Unit tests for the full METAR/TAF group-by-group decoder."""

from app.infrastructure.external.report_decoder import decode_metar, decode_taf


def _joined(raw: str, taf: bool = False) -> str:
    return "\n".join(decode_taf(raw) if taf else decode_metar(raw))


def test_decode_metar_ussss_every_group() -> None:
    text = _joined(
        "METAR USSS 260330Z VRB01MPS CAVOK 25/22 Q1019 "
        "R26L/CLRD60 R26R/CLRD60 NOSIG RMK QFE744/0992"
    )
    assert "METAR — routine scheduled report" in text
    assert "Station: USSS" in text
    assert "Observed: day 26" in text and "03:30 UTC" in text
    assert "Wind: variable direction at 2 kt" in text
    assert "CAVOK" in text
    assert "Temperature: 25°C, dewpoint: 22°C" in text
    assert "Altimeter (QNH): 1019 hPa" in text
    assert "runway 26L contamination cleared, braking coefficient 0.60" in text
    assert "runway 26R contamination cleared" in text
    assert "NOSIG" in text
    assert "QFE" in text and "744 mmHg (992 hPa)" in text


def test_decode_metar_thunderstorm_gust_and_cb() -> None:
    text = _joined("METAR KMIA 251305Z 09015G25KT 1/2SM +TSRA OVC008CB 27/24 A2996")
    assert "Wind: from 090° at 15 kt, gusting to 25 kt" in text
    assert "Visibility: 0.5 statute miles" in text
    assert "Weather: heavy thunderstorm rain" in text
    assert "Overcast at 800 ft (cumulonimbus)" in text
    assert "Altimeter (QNH): 29.96 inHg" in text


def test_decode_metar_rvr_wind_variation_and_slp() -> None:
    text = _joined(
        "METAR EGLL 251220Z 24008G18KT 210V270 R09/0600V1200U 3000 "
        "-RA BR 15/13 Q1012 RMK SLP102"
    )
    assert "Wind direction variable between 210° and 270°" in text
    assert "Runway 09 visual range: 600 m varying to 1200 m, increasing" in text
    assert "Visibility: 3000 m (3 km)" in text
    assert "Sea-level pressure: 1010.2 hPa" in text


def test_decode_metar_less_than_visibility() -> None:
    text = _joined("METAR KORD 251251Z 00000KT M1/4SM FZFG VV002 M02/M03 A3005")
    assert "Wind: calm" in text
    assert "Visibility: less than 0.25 statute miles" in text
    assert "Weather: freezing fog" in text
    assert "Vertical visibility: 200 ft" in text


def test_decode_metar_us_remark_codes() -> None:
    text = _joined(
        "METAR KMIA 260353Z 21004KT 10SM FEW037 29/24 A3007 RMK AO2 SLP182 T02890239 $"
    )
    assert "AO2 — automated station with a precipitation sensor" in text
    assert "Sea-level pressure: 1018.2 hPa" in text
    assert "Precise temperature 28.9°C, dewpoint 23.9°C" in text
    assert "$ — automated station needs maintenance" in text
    assert "Other remarks" not in text  # every RMK token was decoded


def test_decode_metar_negative_temp_remark_group() -> None:
    text = _joined("METAR KORD 260353Z 00000KT 10SM CLR M05/M08 A3010 RMK T10501083")
    assert "Precise temperature -5.0°C, dewpoint -8.3°C" in text


def test_decode_metar_unknown_group_shown_not_dropped() -> None:
    lines = decode_metar("METAR KJFK 251200Z 27010KT 10SM XYZQ 24/17 A3000")
    assert any("XYZQ" in line and "not decoded" in line for line in lines)


def test_decode_taf_periods_and_probability() -> None:
    text = _joined(
        "TAF KJFK 251120Z 2512/2618 24010KT P6SM FEW250 "
        "FM251500 13012KT SCT060 "
        "PROB30 TEMPO 2600/2604 6SM -SHRA BKN020",
        taf=True,
    )
    assert "TAF — Terminal Aerodrome Forecast" in text
    assert "Valid: from day 25 12:00 UTC to day 26 18:00 UTC" in text
    assert "Wind: from 240° at 10 kt" in text
    assert "Visibility: 6 statute miles or more" in text  # P6SM
    assert "From day 25 at 15:00 UTC:" in text
    assert (
        "Probability 30% (temporary) between day 26 00:00 and day 26 04:00 UTC:" in text
    )
    assert "Broken clouds at 2000 ft" in text


def test_decode_taf_hour_24() -> None:
    text = _joined("TAF KDEN 052330Z 0600/0624 27010KT 10SM SCT050", taf=True)
    assert "24:00 (midnight, end of day)" in text
