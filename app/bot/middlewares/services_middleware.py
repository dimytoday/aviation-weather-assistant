"""Provides per-update services to handlers (bot-side DI).

The HTTP client, weather client, and LLM service are process-wide singletons
(one connection pool, one Gemini client) created lazily on first update so the
mere import of this module opens nothing — §2.9. Per update, a fresh DB session
and the repository-backed services are put into ``data`` for aiogram to inject
into handlers by parameter name; the session is committed after the handler.
"""

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

from app.config import settings
from app.infrastructure.db.base import async_session_factory
from app.infrastructure.db.repositories.cache_repository import CacheRepository
from app.infrastructure.db.repositories.favorites_repository import (
    FavoritesRepository,
)
from app.infrastructure.db.repositories.user_repository import UserRepository
from app.infrastructure.external.llm_client import GeminiLLMClient
from app.infrastructure.external.weather_client import (
    AviationWeatherGovClient,
    build_http_client,
)
from app.services.airport_service import AirportService
from app.services.favorites_service import FavoritesService
from app.services.llm_service import LLMSummaryService
from app.services.taf_service import TafService
from app.services.user_service import UserService
from app.services.weather_service import WeatherService

_http_client = None
_weather_client: AviationWeatherGovClient | None = None
_llm_service: LLMSummaryService | None = None


def _shared() -> tuple[AviationWeatherGovClient, LLMSummaryService]:
    global _http_client, _weather_client, _llm_service
    if _weather_client is None or _llm_service is None:
        _http_client = build_http_client()
        _weather_client = AviationWeatherGovClient(
            settings.weather_api_base_url, _http_client
        )
        _llm_service = LLMSummaryService(
            GeminiLLMClient(
                settings.llm_api_key.get_secret_value(), settings.llm_model
            ),
            settings.llm_timeout_seconds,
        )
    return _weather_client, _llm_service


async def close_shared_clients() -> None:
    """Close the shared HTTP client (bot shutdown / on_cleanup)."""
    global _http_client, _weather_client, _llm_service
    if _http_client is not None:
        await _http_client.aclose()
    _http_client = None
    _weather_client = None
    _llm_service = None


class ServicesMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        weather_client, llm_service = _shared()
        async with async_session_factory() as session:
            data["weather_service"] = WeatherService(
                weather_client, llm_service, CacheRepository(session)
            )
            data["taf_service"] = TafService(weather_client)
            data["airport_service"] = AirportService(weather_client)
            data["user_service"] = UserService(UserRepository(session))
            data["favorites_service"] = FavoritesService(FavoritesRepository(session))
            data["llm_service"] = llm_service
            result = await handler(event, data)
            await session.commit()
            return result
