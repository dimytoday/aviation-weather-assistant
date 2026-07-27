"""Favorite-airport persistence. Repositories never commit."""

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db.models import FavoriteAirport


class FavoritesRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_for_user(self, user_id: int) -> list[FavoriteAirport]:
        result = await self._session.execute(
            select(FavoriteAirport)
            .where(FavoriteAirport.user_id == user_id)
            # id is a tiebreaker so same-timestamp inserts order deterministically
            .order_by(FavoriteAirport.created_at, FavoriteAirport.id)
        )
        return list(result.scalars().all())

    async def add(self, user_id: int, icao: str) -> FavoriteAirport:
        """Add ``icao`` to the user's favorites; idempotent (returns the
        existing row if already present)."""
        result = await self._session.execute(
            select(FavoriteAirport).where(
                FavoriteAirport.user_id == user_id,
                FavoriteAirport.icao == icao,
            )
        )
        existing = result.scalar_one_or_none()
        if existing is not None:
            return existing
        favorite = FavoriteAirport(user_id=user_id, icao=icao)
        self._session.add(favorite)
        await self._session.flush()
        return favorite

    async def remove(self, user_id: int, icao: str) -> bool:
        """Remove ``icao`` from the user's favorites; ``True`` if a row went."""
        result = await self._session.execute(
            delete(FavoriteAirport).where(
                FavoriteAirport.user_id == user_id,
                FavoriteAirport.icao == icao,
            )
        )
        return result.rowcount > 0
