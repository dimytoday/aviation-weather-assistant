"""Unit tests for LLMSummaryService fallback behaviour (§2.5, §14 Phase 6)."""

from datetime import UTC, datetime

from app.domain.entities import DecodedMetar
from app.domain.enums import FlightCategory, SummarySource
from app.services.llm_service import LLMSummaryService
from tests.conftest import FakeLLMClient

SAMPLE = DecodedMetar(
    icao="KJFK",
    wind_direction=270,
    wind_speed_kt=10,
    visibility_sm=10.0,
    ceiling_ft=None,
    flight_category=FlightCategory.VFR,
    observed_at=datetime(2026, 7, 25, 12, 0, tzinfo=UTC),
    raw_text="METAR KJFK 251200Z 27010KT 10SM FEW250 24/17 A3000",
    temperature_c=24,
    dewpoint_c=17,
    altimeter_inhg=30.0,
)


async def test_happy_path_uses_llm() -> None:
    service = LLMSummaryService(
        FakeLLMClient(response="Clear and calm."), timeout_seconds=5
    )
    summary, source = await service.summarize(SAMPLE)
    assert summary == "Clear and calm."
    assert source is SummarySource.LLM


async def test_fallback_to_template_on_failure() -> None:
    service = LLMSummaryService(FakeLLMClient(should_fail=True), timeout_seconds=5)
    summary, source = await service.summarize(SAMPLE)
    assert source is SummarySource.TEMPLATE
    assert "Wind 270° at 10 kt" in summary
    assert "visibility 10 sm" in summary
    assert "ceiling unlimited" in summary
    assert "Category: VFR." in summary
    assert "plain-language summary unavailable" in summary


async def test_fallback_to_template_on_timeout() -> None:
    # Client stalls 1s but the timeout is 10ms → wait_for raises → template.
    service = LLMSummaryService(FakeLLMClient(delay_seconds=1.0), timeout_seconds=0.01)
    summary, source = await service.summarize(SAMPLE)
    assert source is SummarySource.TEMPLATE
    assert "Category: VFR." in summary


async def test_template_uses_reported_units_for_metric_station() -> None:
    metric = DecodedMetar(
        icao="USSS",
        wind_direction=None,
        wind_speed_kt=2,
        visibility_sm=10.0,
        ceiling_ft=None,
        flight_category=FlightCategory.VFR,
        observed_at=datetime(2026, 7, 25, 12, 30, tzinfo=UTC),
        raw_text="METAR USSS 251230Z VRB01MPS 9999 SCT033CB 32/18 Q1016",
        temperature_c=32,
        dewpoint_c=18,
        visibility_meters=9999,
        altimeter_hpa=1016,
    )
    service = LLMSummaryService(FakeLLMClient(should_fail=True), timeout_seconds=5)
    summary, source = await service.summarize(metric)
    assert source is SummarySource.TEMPLATE
    assert "visibility 10+ km" in summary
    assert " sm" not in summary  # not statute miles


async def test_summarize_never_raises_returns_str_and_source() -> None:
    service = LLMSummaryService(FakeLLMClient(should_fail=True), timeout_seconds=5)
    result = await service.summarize(SAMPLE)
    assert isinstance(result[0], str)
    assert isinstance(result[1], SummarySource)
