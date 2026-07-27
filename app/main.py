"""FastAPI application entrypoint.

Uses ``lifespan`` (not the deprecated ``@app.on_event``): the shared weather
HTTP client and the LLM service are created once on startup and closed on
shutdown, with ``engine.dispose()``, all in one block (§2.8, §2.9).
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.health import router as health_router
from app.api.v1.router import router as v1_router
from app.config import settings
from app.infrastructure.db.base import engine
from app.infrastructure.external.llm_client import GeminiLLMClient
from app.infrastructure.external.weather_client import build_http_client
from app.logging import configure_logging
from app.services.llm_service import LLMSummaryService


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    app.state.http_client = build_http_client()
    app.state.llm_service = LLMSummaryService(
        GeminiLLMClient(settings.llm_api_key.get_secret_value(), settings.llm_model),
        settings.llm_timeout_seconds,
    )
    try:
        yield
    finally:
        await app.state.http_client.aclose()
        await engine.dispose()


app = FastAPI(
    title="Aviation Weather Assistant API",
    description=(
        "Decode METAR/TAF aviation weather into plain English and classify "
        "flight conditions as VFR, MVFR, IFR, or LIFR. "
        "For informational purposes only — not for actual flight planning."
    ),
    version="0.9.0",
    lifespan=lifespan,
    debug=settings.debug,
)
app.include_router(health_router)
app.include_router(v1_router)
