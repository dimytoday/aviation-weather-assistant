"""Unit tests for the utils layer: ICAO, UTC time, MarkdownV2 escaping."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from app.utils.icao import normalize_icao, validate_icao
from app.utils.telegram_text import (
    TELEGRAM_MESSAGE_LIMIT,
    escape_code_span,
    escape_markdown_v2,
    truncate_for_telegram,
)
from app.utils.time import ensure_utc, format_utc, utcnow

# ─────────────────────────────── ICAO ──────────────────────────────────────


@pytest.mark.parametrize("icao", ["KJFK", "EGLL", "UUEE", "ZBAA", "BIKF"])
def test_validate_icao_accepts_four_uppercase_letters(icao: str) -> None:
    assert validate_icao(icao) is True


@pytest.mark.parametrize(
    "value",
    [
        "",  # empty
        "KJF",  # too short
        "KJFKX",  # too long
        "KJF1",  # digit
        "kjfk",  # lower-case (validate does NOT normalize)
        "K JF",  # space
        " KJFK",  # not trimmed
        "K-FK",  # hyphen
    ],
)
def test_validate_icao_rejects_bad_input(value: str) -> None:
    assert validate_icao(value) is False


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (" kjfk ", "KJFK"),
        ("egll", "EGLL"),
        ("\tUuEe\n", "UUEE"),
        ("KJFK", "KJFK"),
    ],
)
def test_normalize_icao(raw: str, expected: str) -> None:
    assert normalize_icao(raw) == expected


def test_normalize_then_validate_roundtrip() -> None:
    assert validate_icao(normalize_icao("  eGLl ")) is True
    # normalization cannot rescue a structurally invalid code
    assert validate_icao(normalize_icao("  eGL ")) is False


# ─────────────────────────────── time ──────────────────────────────────────


def test_utcnow_is_aware_and_utc() -> None:
    now = utcnow()
    assert now.tzinfo is not None
    assert now.utcoffset() == timedelta(0)


def test_ensure_utc_attaches_utc_to_naive() -> None:
    naive = datetime(2026, 7, 25, 12, 30, 0)
    result = ensure_utc(naive)
    assert result.tzinfo is UTC
    assert (result.hour, result.minute) == (12, 30)  # value unchanged


def test_ensure_utc_converts_aware_to_utc() -> None:
    tz_plus_5 = timezone(timedelta(hours=5))
    aware = datetime(2026, 7, 25, 17, 30, 0, tzinfo=tz_plus_5)
    result = ensure_utc(aware)
    assert result.utcoffset() == timedelta(0)
    assert (result.hour, result.minute) == (12, 30)  # 17:30 +05:00 → 12:30 UTC


def test_format_utc_drops_seconds() -> None:
    dt = datetime(2026, 7, 25, 12, 34, 56, tzinfo=UTC)
    assert format_utc(dt) == "2026-07-25 12:34 UTC"


def test_format_utc_converts_before_formatting() -> None:
    tz_minus_3 = timezone(timedelta(hours=-3))
    dt = datetime(2026, 7, 25, 9, 34, 0, tzinfo=tz_minus_3)
    assert format_utc(dt) == "2026-07-25 12:34 UTC"  # 09:34 -03:00 → 12:34 UTC


def test_format_utc_accepts_naive() -> None:
    assert format_utc(datetime(2026, 1, 1, 0, 0, 0)) == "2026-01-01 00:00 UTC"


# ──────────────────────────── telegram_text ────────────────────────────────

_ALL_SPECIALS = r"_*[]()~`>#+-=|{}.!"


def test_escape_markdown_v2_escapes_every_special() -> None:
    expected = "".join(f"\\{ch}" for ch in _ALL_SPECIALS)
    assert escape_markdown_v2(_ALL_SPECIALS) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("KJFK", "KJFK"),  # nothing to escape
        ("VFR", "VFR"),
        ("25/10", "25/10"),  # slash is not special
        ("270° at 15 kt", "270° at 15 kt"),  # degree sign is not special
        ("KJFK (VFR)!", "KJFK \\(VFR\\)\\!"),
        ("a.b-c", "a\\.b\\-c"),
    ],
)
def test_escape_markdown_v2_leaves_ordinary_text(raw: str, expected: str) -> None:
    assert escape_markdown_v2(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("plain metar", "plain metar"),  # nothing special in a code span
        ("a`b", "a\\`b"),  # backtick escaped
        ("a\\b", "a\\\\b"),  # backslash escaped
        ("a\\`b", "a\\\\\\`b"),  # backslash FIRST, then backtick
    ],
)
def test_escape_code_span(raw: str, expected: str) -> None:
    assert escape_code_span(raw) == expected


def test_truncate_under_limit_is_unchanged() -> None:
    text = "short message"
    assert truncate_for_telegram(text) == text


def test_truncate_over_limit_ends_with_ellipsis_at_exact_limit() -> None:
    text = "x" * (TELEGRAM_MESSAGE_LIMIT + 500)
    result = truncate_for_telegram(text)
    assert len(result) == TELEGRAM_MESSAGE_LIMIT
    assert result.endswith("…")
    assert result[:-1] == "x" * (TELEGRAM_MESSAGE_LIMIT - 1)


def test_truncate_respects_custom_limit() -> None:
    assert truncate_for_telegram("abcdef", limit=4) == "abc…"


def test_truncate_at_exact_limit_is_unchanged() -> None:
    text = "y" * TELEGRAM_MESSAGE_LIMIT
    assert truncate_for_telegram(text) == text
