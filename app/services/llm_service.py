"""LLM summary service — wraps the LLM client with timeout and a safe fallback.

``summarize`` NEVER raises: it applies a short ``asyncio.wait_for`` timeout (no
retries — chat latency matters more) and, on any failure, returns a template
built from the parsed fields plus a note, tagged ``SummarySource.TEMPLATE``, and
logs a ``warning`` (the LLM-degradation metric, §2.5). The parser owns the
numbers; the LLM only rewrites them.
"""

import asyncio

import structlog

from app.domain.entities import DecodedMetar
from app.domain.enums import SummarySource
from app.infrastructure.external.interfaces import LLMClient
from app.utils.formatting import format_ceiling, format_visibility, format_wind

logger = structlog.get_logger(__name__)

_UNAVAILABLE_NOTE = "(plain-language summary unavailable — showing decoded data)"


class LLMSummaryService:
    def __init__(self, client: LLMClient, timeout_seconds: float) -> None:
        self._client = client
        self._timeout_seconds = timeout_seconds

    async def summarize(self, metar: DecodedMetar) -> tuple[str, SummarySource]:
        """Return ``(summary, source)``; never raises.

        Broad ``except Exception`` (not ``BaseException``) so ``CancelledError``
        still propagates, but timeouts and LLM errors fall back to the template.
        """
        try:
            summary = await asyncio.wait_for(
                self._client.summarize(metar), timeout=self._timeout_seconds
            )
            return summary, SummarySource.LLM
        except Exception:
            logger.warning("llm_summary_fallback", icao=metar.icao)
            return self._template(metar), SummarySource.TEMPLATE

    @staticmethod
    def _template(metar: DecodedMetar) -> str:
        wind = format_wind(
            metar.wind_direction, metar.wind_speed_kt, metar.wind_gust_kt
        )
        visibility = format_visibility(metar.visibility_sm, metar.visibility_meters)
        decoded = (
            f"Wind {wind}, "
            f"visibility {visibility}, "
            f"ceiling {format_ceiling(metar.ceiling_ft)}. "
            f"Category: {metar.flight_category.value}."
        )
        return f"{decoded} {_UNAVAILABLE_NOTE}"
