"""User/favorites API schemas (§8)."""

from pydantic import BaseModel

from app.infrastructure.db.models import FavoriteAirport
from app.utils.time import format_utc


class CreateUserRequest(BaseModel):
    telegram_id: int
    username: str | None = None
    first_name: str | None = None


class AddFavoriteRequest(BaseModel):
    icao: str


class FavoriteResponse(BaseModel):
    icao: str
    created_at: str

    @classmethod
    def from_orm_model(cls, favorite: FavoriteAirport) -> "FavoriteResponse":
        return cls(
            icao=favorite.icao,
            created_at=format_utc(favorite.created_at),
        )
