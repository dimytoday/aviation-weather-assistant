"""Favorites service — thin wrapper over the favorites repository.

Methods take ``user_id`` (the PK): the telegram_id → user_id resolution happens
in the router/handler layer via ``UserService`` (§14).
"""

from app.infrastructure.db.models import FavoriteAirport
from app.infrastructure.db.repositories.favorites_repository import (
    FavoritesRepository,
)


class FavoritesService:
    def __init__(self, favorites_repository: FavoritesRepository) -> None:
        self._favorites = favorites_repository

    async def list_for_user(self, user_id: int) -> list[FavoriteAirport]:
        return await self._favorites.list_for_user(user_id)

    async def add(self, user_id: int, icao: str) -> FavoriteAirport:
        return await self._favorites.add(user_id, icao)

    async def remove(self, user_id: int, icao: str) -> bool:
        return await self._favorites.remove(user_id, icao)
