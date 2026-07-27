"""FastAPI dependency wiring — constructor injection, no DI framework (§14).

``get_db_session`` yields one session per request (FastAPI caches it, so every
service in a request shares it) and commits on clean exit. The weather HTTP
client and the LLM service are process-wide singletons created in ``lifespan``
and read from ``app.state`` — never rebuilt per request (§2.9).
"""

from collections.abc import AsyncIterator

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.infrastructure.db.base import async_session_factory
from app.infrastructure.db.repositories.cache_repository import CacheRepository
from app.infrastructure.db.repositories.favorites_repository import (
    FavoritesRepository,
)
from app.infrastructure.db.repositories.user_repository import UserRepository
from app.infrastructure.external.interfaces import WeatherClient
from app.infrastructure.external.weather_client import AviationWeatherGovClient
from app.services.airport_service import AirportService
from app.services.favorites_service import FavoritesService
from app.services.llm_service import LLMSummaryService
from app.services.taf_service import TafService
from app.services.user_service import UserService
from app.services.weather_service import WeatherService


async def get_db_session() -> AsyncIterator[AsyncSession]:
    async with async_session_factory() as session:
        yield session
        await session.commit()


def get_weather_client(request: Request) -> WeatherClient:
    return AviationWeatherGovClient(
        settings.weather_api_base_url, request.app.state.http_client
    )


def get_llm_service(request: Request) -> LLMSummaryService:
    return request.app.state.llm_service


def get_weather_service(
    session: AsyncSession = Depends(get_db_session),
    weather_client: WeatherClient = Depends(get_weather_client),
    llm_service: LLMSummaryService = Depends(get_llm_service),
) -> WeatherService:
    return WeatherService(weather_client, llm_service, CacheRepository(session))


def get_taf_service(
    weather_client: WeatherClient = Depends(get_weather_client),
) -> TafService:
    return TafService(weather_client)


def get_airport_service(
    weather_client: WeatherClient = Depends(get_weather_client),
) -> AirportService:
    return AirportService(weather_client)


def get_user_service(
    session: AsyncSession = Depends(get_db_session),
) -> UserService:
    return UserService(UserRepository(session))


def get_favorites_service(
    session: AsyncSession = Depends(get_db_session),
) -> FavoritesService:
    return FavoritesService(FavoritesRepository(session))
