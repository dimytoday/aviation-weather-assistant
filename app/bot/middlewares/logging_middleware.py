"""Binds telegram_id into structlog contextvars for the duration of an update.

Handlers may additionally bind ``icao`` (see the weather flow); the ``finally``
clears ALL contextvars so nothing — telegram_id or a handler-bound icao — leaks
into the next update (§2.7).
"""

from collections.abc import Awaitable, Callable
from typing import Any

import structlog
from aiogram import BaseMiddleware
from aiogram.types import TelegramObject


class LoggingMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        structlog.contextvars.bind_contextvars(
            telegram_id=user.id if user is not None else None
        )
        try:
            return await handler(event, data)
        finally:
            structlog.contextvars.clear_contextvars()
