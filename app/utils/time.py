"""UTC time helpers.

Everything the project stores or displays is UTC. ``ensure_utc`` exists
specifically because a naive datetime (e.g. one that round-tripped through a
``DateTime(timezone=True)`` column and lost its tzinfo) cannot be compared
against an aware one without raising ``TypeError`` — normalizing both through
``ensure_utc`` before any comparison avoids that (see the cache TTL check).
"""

from datetime import UTC, datetime


def utcnow() -> datetime:
    """Current time as a timezone-aware UTC datetime.

    Uses ``datetime.now(UTC)`` rather than the deprecated naive
    ``datetime.utcnow()``.
    """
    return datetime.now(UTC)


def ensure_utc(dt: datetime) -> datetime:
    """Return ``dt`` as an aware UTC datetime.

    Naive input is assumed to already be UTC and gets tzinfo attached; aware
    input is converted to UTC.
    """
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def format_utc(dt: datetime) -> str:
    """Format as ``"YYYY-MM-DD HH:MM UTC"`` (§8 ``observed_at``); drops seconds."""
    return ensure_utc(dt).strftime("%Y-%m-%d %H:%M UTC")
