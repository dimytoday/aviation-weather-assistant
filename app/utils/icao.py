"""ICAO airport-code helpers.

Two deliberately separate functions: ``normalize_icao`` coerces user input
(trim + upper-case) without judging it, ``validate_icao`` strictly checks an
already-normalized code. Callers normalize first, then validate — this keeps
"coerce" and "reject" independent decisions (e.g. the bot normalizes then
rejects with ``INVALID_ICAO``, §9; the API does the same before a 400, §14).
"""

import re

# ICAO location indicators for airports are exactly four A–Z letters.
_ICAO_RE = re.compile(r"[A-Z]{4}")


def normalize_icao(raw: str) -> str:
    """Trim surrounding whitespace and upper-case — lenient coercion only."""
    return raw.strip().upper()


def validate_icao(icao: str) -> bool:
    """Return whether ``icao`` is exactly four A–Z letters.

    Does NOT normalize — a lower-case or padded value returns ``False``, so the
    caller is responsible for ``normalize_icao`` first.
    """
    return _ICAO_RE.fullmatch(icao) is not None
