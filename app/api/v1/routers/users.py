"""User/favorites endpoints (§8).

telegram_id → user_id is resolved via ``UserService.get_or_create`` (which also
ensures the user exists, robust to a client that skipped POST /v1/users). No
resource-ownership check on ``telegram_id`` — a known, accepted limitation (§2.11).
"""

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import get_favorites_service, get_user_service
from app.api.v1.schemas.common import ErrorResponse
from app.api.v1.schemas.users import (
    AddFavoriteRequest,
    CreateUserRequest,
    FavoriteResponse,
)
from app.services.favorites_service import FavoritesService
from app.services.user_service import UserService
from app.utils.icao import normalize_icao, validate_icao

router = APIRouter(prefix="/users", tags=["users"])


@router.post("")
async def create_user(
    body: CreateUserRequest,
    service: UserService = Depends(get_user_service),
) -> dict[str, str]:
    await service.get_or_create(body.telegram_id, body.username, body.first_name)
    return {"status": "ok"}


@router.get("/{telegram_id}/favorites", response_model=list[FavoriteResponse])
async def list_favorites(
    telegram_id: int,
    users: UserService = Depends(get_user_service),
    favorites: FavoritesService = Depends(get_favorites_service),
) -> list[FavoriteResponse]:
    user = await users.get_or_create(telegram_id)
    rows = await favorites.list_for_user(user.id)
    return [FavoriteResponse.from_orm_model(row) for row in rows]


@router.post(
    "/{telegram_id}/favorites",
    response_model=FavoriteResponse,
    responses={status.HTTP_400_BAD_REQUEST: {"model": ErrorResponse}},
)
async def add_favorite(
    telegram_id: int,
    body: AddFavoriteRequest,
    users: UserService = Depends(get_user_service),
    favorites: FavoritesService = Depends(get_favorites_service),
) -> FavoriteResponse:
    code = normalize_icao(body.icao)
    if not validate_icao(code):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail=f"Invalid ICAO code: {body.icao}"
        )
    user = await users.get_or_create(telegram_id)
    favorite = await favorites.add(user.id, code)
    return FavoriteResponse.from_orm_model(favorite)


@router.delete("/{telegram_id}/favorites/{icao}")
async def remove_favorite(
    telegram_id: int,
    icao: str,
    users: UserService = Depends(get_user_service),
    favorites: FavoritesService = Depends(get_favorites_service),
) -> dict[str, str]:
    user = await users.get_or_create(telegram_id)
    await favorites.remove(user.id, normalize_icao(icao))
    return {"status": "removed"}
