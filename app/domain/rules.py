"""Flight-category business rules (FAA ceiling/visibility thresholds).

The classification is the core safety-relevant rule of the project, so it is a
plain deterministic function in ``domain/`` — no LLM, no I/O, unit-tested in
isolation.

FAA/NWS category boundaries (the worse of ceiling and visibility governs):

    Category  Ceiling (ft AGL)      Visibility (statute miles)
    VFR       > 3000          and   > 5
    MVFR      1000 – 3000       or  3 – 5
    IFR       500 – < 1000      or  1 – < 3
    LIFR      < 500             or  < 1

Boundary values belong to the *lower* (more restrictive) category — exactly
3000 ft or 5 sm is MVFR, exactly 1000 ft is MVFR, exactly 500 ft / 1 sm is IFR.
A missing ceiling (``None``) means unlimited → VFR on the ceiling axis.
"""

from app.domain.enums import FlightCategory

# Higher rank = more restrictive. Used to pick the worse of the two axes.
_SEVERITY: dict[FlightCategory, int] = {
    FlightCategory.VFR: 0,
    FlightCategory.MVFR: 1,
    FlightCategory.IFR: 2,
    FlightCategory.LIFR: 3,
}

_CATEGORY_EMOJI: dict[FlightCategory, str] = {
    FlightCategory.VFR: "🟢",
    FlightCategory.MVFR: "🔵",
    FlightCategory.IFR: "🔴",
    FlightCategory.LIFR: "🟣",
}


def _ceiling_category(ceiling_ft: int | None) -> FlightCategory:
    """Category implied by the ceiling axis alone (``None`` = unlimited)."""
    if ceiling_ft is None:
        return FlightCategory.VFR
    if ceiling_ft < 500:
        return FlightCategory.LIFR
    if ceiling_ft < 1000:
        return FlightCategory.IFR
    if ceiling_ft <= 3000:
        return FlightCategory.MVFR
    return FlightCategory.VFR


def _visibility_category(visibility_sm: float) -> FlightCategory:
    """Category implied by the visibility axis alone."""
    if visibility_sm < 1:
        return FlightCategory.LIFR
    if visibility_sm < 3:
        return FlightCategory.IFR
    if visibility_sm <= 5:
        return FlightCategory.MVFR
    return FlightCategory.VFR


def classify_flight_category(
    ceiling_ft: int | None, visibility_sm: float
) -> FlightCategory:
    """Classify conditions as VFR/MVFR/IFR/LIFR — worst parameter wins."""
    ceiling_cat = _ceiling_category(ceiling_ft)
    visibility_cat = _visibility_category(visibility_sm)
    return max(ceiling_cat, visibility_cat, key=_SEVERITY.__getitem__)


def category_emoji(category: FlightCategory) -> str:
    """Aviation-standard colour dot for a category (§9): 🟢/🔵/🔴/🟣."""
    return _CATEGORY_EMOJI[category]
