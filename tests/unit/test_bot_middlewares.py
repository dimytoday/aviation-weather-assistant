"""Unit tests for bot middlewares (§2.7 contextvars)."""

from types import SimpleNamespace

import structlog

from app.bot.middlewares.logging_middleware import LoggingMiddleware


async def test_logging_middleware_binds_telegram_id_and_clears_after() -> None:
    structlog.contextvars.clear_contextvars()
    middleware = LoggingMiddleware()
    seen: dict = {}

    async def handler(event, data) -> None:
        # a real handler may additionally bind icao (the weather flow)
        structlog.contextvars.bind_contextvars(icao="KJFK")
        seen.update(structlog.contextvars.get_contextvars())

    await middleware(
        handler, SimpleNamespace(), {"event_from_user": SimpleNamespace(id=42)}
    )

    # bound during the update
    assert seen["telegram_id"] == 42
    assert seen["icao"] == "KJFK"
    # cleared afterwards — nothing (telegram_id or icao) leaks to the next update
    assert structlog.contextvars.get_contextvars() == {}
