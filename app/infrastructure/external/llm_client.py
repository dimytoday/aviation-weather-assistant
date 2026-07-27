"""Google Gemini LLM client (``google-genai``).

Turns an already-decoded METAR into a plain-language summary. The parser owns
the numbers; the LLM only rewrites them (§2.5), so the system instruction is
emphatic that it must not invent or alter any value.

This layer has NO timeout or retry — that belongs to ``LLMSummaryService``
(Phase 6), which wraps ``summarize`` in ``asyncio.wait_for`` and falls back to
a template. Here, every SDK/transport/malformed-response failure is normalised
to :class:`LLMClientError` so the service above only catches one type.
"""

from google import genai
from google.genai import types

from app.domain.entities import DecodedMetar
from app.utils.formatting import (
    format_altimeter,
    format_ceiling,
    format_visibility,
    format_wind,
)

_SYSTEM_INSTRUCTION = (
    "You are an aviation weather assistant. Rewrite the decoded METAR values "
    "below into a short, plain-English summary (2-3 sentences) a pilot can "
    "read at a glance. Use ONLY the values provided — never invent, round, or "
    "change any wind, visibility, ceiling, temperature, or category figure, "
    "and do not add information that is not present."
)


class LLMClientError(Exception):
    """Raised when the LLM call fails or returns an unusable response."""


class GeminiLLMClient:
    """Adapts Google Gemini to the :class:`LLMClient` protocol."""

    def __init__(self, api_key: str, model: str) -> None:
        self._client = genai.Client(api_key=api_key)
        self._model = model

    async def summarize(self, metar: DecodedMetar) -> str:
        prompt = _build_prompt(metar)
        try:
            response = await self._client.aio.models.generate_content(
                model=self._model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=_SYSTEM_INSTRUCTION
                ),
            )
            text = (response.text or "").strip()
        except Exception as exc:  # SDK errors, transport errors, bad payloads
            raise LLMClientError(str(exc)) from exc
        if not text:
            raise LLMClientError("empty LLM response")
        return text


def _build_prompt(metar: DecodedMetar) -> str:
    """Assemble the user prompt as a list of lines, then join.

    Built line by line (never a multi-line f-string with an inline ternary,
    which silently binds a literal to the wrong branch) so a conditional line
    is an unambiguous separate append.
    """
    wind = format_wind(metar.wind_direction, metar.wind_speed_kt, metar.wind_gust_kt)
    visibility = format_visibility(metar.visibility_sm, metar.visibility_meters)
    lines = [
        f"ICAO: {metar.icao}",
        f"Flight category: {metar.flight_category.value}",
        f"Wind: {wind}",
        f"Visibility: {visibility}",
        f"Ceiling: {format_ceiling(metar.ceiling_ft)}",
    ]
    if metar.weather:
        lines.append(f"Weather: {metar.weather}")
    if metar.temperature_c is not None and metar.dewpoint_c is not None:
        lines.append(
            f"Temperature/Dewpoint: {metar.temperature_c}°C / {metar.dewpoint_c}°C"
        )
    if metar.altimeter_inhg is not None or metar.altimeter_hpa is not None:
        altimeter = format_altimeter(metar.altimeter_inhg, metar.altimeter_hpa)
        lines.append(f"Altimeter: {altimeter}")
    return "\n".join(lines)
