"""External-dependency contracts (ports).

Every call that leaves the process — the weather source and the LLM — goes
through one of these ``Protocol`` classes (cross-cutting principle #3). Services
depend on the Protocol, never on a concrete client, so tests swap in a ``Fake``
that implements the same shape (§10) without touching the network.

Method names here match the §10 Fakes exactly.
"""

from typing import Protocol

from app.domain.entities import Airport, DecodedMetar


class WeatherSourceUnavailable(Exception):
    """The weather source itself is unreachable (timeout, 5xx, network error).

    Distinct from "station not reporting" (an empty ``200`` → the client
    returns ``None``): this means the source is down, and ``WeatherService``
    may fall back to stale cache (§2.12). Raised by the weather client so both
    the client and the services that catch it share one exception type.
    """


class WeatherClient(Protocol):
    """Fetches raw METAR/TAF text from an aviation weather source."""

    async def fetch_raw_metar(self, icao: str) -> str | None:
        """Raw METAR text, or ``None`` if the station is not reporting."""
        ...

    async def fetch_raw_taf(self, icao: str) -> str | None:
        """Raw TAF text, or ``None`` if the station is not reporting."""
        ...

    async def fetch_airport(self, icao: str) -> Airport | None:
        """Static airport metadata, or ``None`` (best-effort — never raises)."""
        ...


class LLMClient(Protocol):
    """Turns a decoded METAR into a plain-language summary."""

    async def summarize(self, metar: DecodedMetar) -> str:
        """Plain-English summary of ``metar`` (raises on failure)."""
        ...
