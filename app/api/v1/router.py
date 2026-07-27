"""Aggregates the v1 routers under the /v1 prefix."""

from fastapi import APIRouter

from app.api.v1.routers.users import router as users_router
from app.api.v1.routers.weather import router as weather_router

router = APIRouter(prefix="/v1")
router.include_router(weather_router)
router.include_router(users_router)
