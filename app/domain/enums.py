"""Domain enumerations.

Kept as ``StrEnum`` so members compare equal to their string value — this lets
the same objects flow straight into SQLAlchemy ``Enum`` columns (persisted by
``.value``) and into API/bot text without a manual conversion step.
"""

from enum import StrEnum


class FlightCategory(StrEnum):
    """FAA flight-condition category, worst (ceiling/visibility) parameter wins.

    Values are UPPERCASE because they render verbatim in bot/API text
    (e.g. ``"VFR"``), unlike the lowercase DB-label enums.
    """

    VFR = "VFR"
    MVFR = "MVFR"
    IFR = "IFR"
    LIFR = "LIFR"


class SummarySource(StrEnum):
    """Where the plain-language METAR summary came from.

    ``TEMPLATE`` is the LLM-degradation fallback (see §2.5). Values are the
    lowercase labels stored in ``airport_cache.summary_source``.
    """

    LLM = "llm"
    TEMPLATE = "template"
