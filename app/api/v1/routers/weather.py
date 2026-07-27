"""Weather endpoints (§8). ICAO is validated to 400 before any service call."""

from collections.abc import AsyncIterator

import structlog
from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import (
    get_airport_service,
    get_taf_service,
    get_weather_service,
)
from app.api.v1.schemas.common import ErrorResponse
from app.api.v1.schemas.weather import (
    CategoryResponse,
    TafResponse,
    WeatherResponse,
)
from app.infrastructure.external.interfaces import WeatherSourceUnavailable
from app.services.airport_service import AirportService
from app.services.taf_service import TafService
from app.services.weather_service import StationNotReporting, WeatherService
from app.utils.icao import normalize_icao, validate_icao


async def _bind_icao(icao: str) -> AsyncIterator[None]:
    """Bind the requested ICAO into structlog contextvars for the request (§2.7)."""
    structlog.contextvars.bind_contextvars(icao=normalize_icao(icao))
    try:
        yield
    finally:
        structlog.contextvars.unbind_contextvars("icao")


router = APIRouter(
    prefix="/weather", tags=["weather"], dependencies=[Depends(_bind_icao)]
)

_ERRORS = {
    status.HTTP_400_BAD_REQUEST: {"model": ErrorResponse},
    status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
    status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
}


def _validate_or_400(icao: str) -> str:
    normalized = normalize_icao(icao)
    if not validate_icao(normalized):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail=f"Invalid ICAO code: {icao}"
        )
    return normalized


def _not_reporting(icao: str) -> HTTPException:
    return HTTPException(
        status.HTTP_404_NOT_FOUND, detail=f"Station {icao} is not reporting"
    )


def _source_unavailable() -> HTTPException:
    return HTTPException(
        status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Weather source is temporarily unavailable",
    )


@router.get("/{icao}", response_model=WeatherResponse, responses=_ERRORS)
async def get_weather(
    icao: str,
    service: WeatherService = Depends(get_weather_service),
    airport_service: AirportService = Depends(get_airport_service),
) -> WeatherResponse:
    code = _validate_or_400(icao)
    try:
        briefing = await service.get_current(code)
    except StationNotReporting:
        raise _not_reporting(code) from None
    except WeatherSourceUnavailable:
        raise _source_unavailable() from None
    airport = await airport_service.get(code)
    return WeatherResponse.from_domain(briefing, airport)


@router.get("/{icao}/taf", response_model=TafResponse, responses=_ERRORS)
async def get_taf(
    icao: str,
    service: TafService = Depends(get_taf_service),
    airport_service: AirportService = Depends(get_airport_service),
) -> TafResponse:
    code = _validate_or_400(icao)
    try:
        taf = await service.get_taf(code)
    except StationNotReporting:
        raise _not_reporting(code) from None
    except WeatherSourceUnavailable:
        raise _source_unavailable() from None
    airport = await airport_service.get(code)
    return TafResponse.from_domain(taf, airport)


@router.get("/{icao}/category", response_model=CategoryResponse, responses=_ERRORS)
async def get_category(
    icao: str, service: WeatherService = Depends(get_weather_service)
) -> CategoryResponse:
    code = _validate_or_400(icao)
    try:
        briefing = await service.get_current(code)
    except StationNotReporting:
        raise _not_reporting(code) from None
    except WeatherSourceUnavailable:
        raise _source_unavailable() from None
    return CategoryResponse(
        icao=code,
        flight_category=briefing.metar.flight_category,
        is_stale=briefing.is_stale,
    )
