"""Unit tests for human-readable weather formatting helpers."""

import pytest

from app.utils.formatting import (
    country_flag,
    format_altimeter,
    format_ceiling,
    format_visibility,
    format_wind,
)


@pytest.mark.parametrize(
    ("direction", "speed", "gust", "expected"),
    [
        (270, 15, None, "270° at 15 kt"),
        (270, 15, 25, "270° at 15 kt, gusting 25 kt"),
        (5, 8, None, "005° at 8 kt"),  # zero-padded heading
        (None, 5, None, "variable at 5 kt"),
        (None, 0, None, "calm"),
    ],
)
def test_format_wind(
    direction: int | None, speed: int, gust: int | None, expected: str
) -> None:
    assert format_wind(direction, speed, gust) == expected


@pytest.mark.parametrize(
    ("visibility", "expected"),
    [
        (10.0, "10 sm"),
        (0.5, "0.5 sm"),
        (1.5, "1.5 sm"),
        (0.25, "0.25 sm"),
    ],
)
def test_format_visibility_statute_miles(visibility: float, expected: str) -> None:
    assert format_visibility(visibility) == expected


@pytest.mark.parametrize(
    ("meters", "expected"),
    [
        (9999, "10+ km"),  # ≥10 km
        (10000, "10+ km"),
        (2000, "2 km"),
        (3500, "3.5 km"),
        (1000, "1 km"),
        (800, "800 m"),
        (150, "150 m"),
    ],
)
def test_format_visibility_metres(meters: int, expected: str) -> None:
    # visibility_sm is ignored when metres were reported
    assert format_visibility(0.0, meters) == expected


@pytest.mark.parametrize(
    ("inhg", "hpa", "expected"),
    [
        (30.0, None, "30.00 inHg"),
        (29.92, None, "29.92 inHg"),
        (None, 1016, "1016 hPa"),
        (None, 1008, "1008 hPa"),
        (None, None, "N/A"),
    ],
)
def test_format_altimeter(inhg: float | None, hpa: int | None, expected: str) -> None:
    assert format_altimeter(inhg, hpa) == expected


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("RU", "🇷🇺"),
        ("US", "🇺🇸"),
        ("de", "🇩🇪"),  # lower-case normalized
        (None, ""),
        ("", ""),
        ("X", ""),  # too short
        ("RUS", ""),  # too long
        ("R1", ""),  # non-alpha
    ],
)
def test_country_flag(code: str | None, expected: str) -> None:
    assert country_flag(code) == expected


@pytest.mark.parametrize(
    ("ceiling", "expected"),
    [
        (None, "unlimited"),
        (2000, "2000 ft"),
        (200, "200 ft"),
    ],
)
def test_format_ceiling(ceiling: int | None, expected: str) -> None:
    assert format_ceiling(ceiling) == expected
