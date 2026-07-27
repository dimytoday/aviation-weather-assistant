"""Unit tests for the FAA flight-category classification rules (§14 Phase 1)."""

import pytest

from app.domain.enums import FlightCategory
from app.domain.rules import category_emoji, classify_flight_category

VFR = FlightCategory.VFR
MVFR = FlightCategory.MVFR
IFR = FlightCategory.IFR
LIFR = FlightCategory.LIFR


# ── Ceiling governs (visibility kept clearly VFR at 10 sm) ───────────────────
@pytest.mark.parametrize(
    ("ceiling_ft", "expected"),
    [
        (None, VFR),  # unlimited ceiling
        (5000, VFR),
        (3001, VFR),  # just above the VFR/MVFR boundary
        (3000, MVFR),  # boundary → lower category
        (2000, MVFR),
        (1000, MVFR),  # boundary → lower category
        (999, IFR),  # just below 1000
        (700, IFR),
        (500, IFR),  # boundary → lower category
        (499, LIFR),  # just below 500
        (100, LIFR),
        (0, LIFR),
    ],
)
def test_ceiling_governs(ceiling_ft: int | None, expected: FlightCategory) -> None:
    assert classify_flight_category(ceiling_ft, visibility_sm=10.0) == expected


# ── Visibility governs (ceiling kept clearly VFR / unlimited) ────────────────
@pytest.mark.parametrize(
    ("visibility_sm", "expected"),
    [
        (10.0, VFR),
        (6.0, VFR),
        (5.1, VFR),  # just above the VFR/MVFR boundary
        (5.0, MVFR),  # boundary → lower category
        (4.0, MVFR),
        (3.0, MVFR),  # boundary → lower category
        (2.99, IFR),  # just below 3
        (2.0, IFR),
        (1.0, IFR),  # boundary → lower category
        (0.99, LIFR),  # just below 1
        (0.5, LIFR),
        (0.0, LIFR),
    ],
)
def test_visibility_governs(visibility_sm: float, expected: FlightCategory) -> None:
    assert classify_flight_category(ceiling_ft=None, visibility_sm=visibility_sm) == (
        expected
    )


# ── Worst parameter wins when the two axes disagree ──────────────────────────
@pytest.mark.parametrize(
    ("ceiling_ft", "visibility_sm", "expected"),
    [
        (5000, 0.5, LIFR),  # great ceiling, LIFR visibility → LIFR
        (200, 10.0, LIFR),  # LIFR ceiling, great visibility → LIFR
        (2000, 2.0, IFR),  # MVFR ceiling, IFR visibility → IFR
        (700, 4.0, IFR),  # IFR ceiling, MVFR visibility → IFR
        (2000, 4.0, MVFR),  # both MVFR
        (5000, 10.0, VFR),  # both VFR
        (900, 0.5, LIFR),  # IFR ceiling, LIFR visibility → LIFR
        (3000, 10.0, MVFR),  # MVFR ceiling caps an otherwise-VFR visibility
    ],
)
def test_worst_parameter_wins(
    ceiling_ft: int | None, visibility_sm: float, expected: FlightCategory
) -> None:
    assert classify_flight_category(ceiling_ft, visibility_sm) == expected


# ── Emoji mapping (§9 aviation-standard colours) ─────────────────────────────
@pytest.mark.parametrize(
    ("category", "emoji"),
    [
        (VFR, "🟢"),
        (MVFR, "🔵"),
        (IFR, "🔴"),
        (LIFR, "🟣"),
    ],
)
def test_category_emoji(category: FlightCategory, emoji: str) -> None:
    assert category_emoji(category) == emoji
