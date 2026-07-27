"""Unit tests for structlog configuration (§2.7, §14 Phase 5)."""

import json
import logging

import pytest
import structlog

from app.config import settings
from app.logging import _build_renderer, configure_logging


@pytest.fixture(autouse=True)
def _clean_contextvars():
    structlog.contextvars.clear_contextvars()
    yield
    structlog.contextvars.clear_contextvars()


# ── renderer selection (dev = colored console, prod = JSON) ──────────────────


def test_development_uses_colored_console_renderer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "environment", "development")
    renderer = _build_renderer()
    assert isinstance(renderer, structlog.dev.ConsoleRenderer)
    # colors=True → the rendered line carries ANSI escape codes
    line = renderer(None, "info", {"event": "hi", "level": "info"})
    assert "\x1b[" in line


def test_production_uses_json_renderer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "environment", "production")
    assert isinstance(_build_renderer(), structlog.processors.JSONRenderer)


# ── end-to-end through the configured handler ────────────────────────────────


def test_production_emits_json_with_merged_contextvars(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "log_level", "INFO")
    configure_logging()

    structlog.contextvars.bind_contextvars(icao="KJFK", telegram_id=42)
    structlog.get_logger("test").info("weather fetched", category="VFR")

    line = capsys.readouterr().out.strip().splitlines()[-1]
    data = json.loads(line)
    assert data["event"] == "weather fetched"
    assert data["category"] == "VFR"
    assert data["icao"] == "KJFK"  # merged from contextvars
    assert data["telegram_id"] == 42
    assert data["level"] == "info"


def test_development_emits_human_readable_not_json(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "environment", "development")
    monkeypatch.setattr(settings, "log_level", "INFO")
    configure_logging()

    structlog.get_logger("test").info("weather fetched")

    out = capsys.readouterr().out
    assert "weather fetched" in out
    with pytest.raises(json.JSONDecodeError):
        json.loads(out.strip().splitlines()[-1])


def test_stdlib_logger_is_bridged_through_same_pipeline(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "log_level", "INFO")
    configure_logging()

    logging.getLogger("uvicorn.error").warning("plain stdlib line")

    line = capsys.readouterr().out.strip().splitlines()[-1]
    data = json.loads(line)  # stdlib log rendered as JSON too
    assert data["event"] == "plain stdlib line"
    assert data["level"] == "warning"
    assert data["logger"] == "uvicorn.error"


def test_log_level_filters_below_threshold(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "log_level", "WARNING")
    configure_logging()

    log = structlog.get_logger("test")
    log.info("suppressed info")
    log.warning("shown warning")

    out = capsys.readouterr().out
    assert "suppressed info" not in out
    assert "shown warning" in out


def test_configure_is_idempotent_single_handler(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "environment", "production")
    configure_logging()
    configure_logging()
    assert len(logging.getLogger().handlers) == 1
