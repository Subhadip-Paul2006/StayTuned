"""Unit and integration tests for OS-020B Runtime Configuration, Provider Routing & Source Reliability."""

from __future__ import annotations

import inspect
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.ai.budget import GlobalAIBudget
from app.ai.circuit_breaker import AICircuitBreaker
from app.ai.manager import ProviderManager
from app.ai.providers.base import (
    ProviderEnrichmentResponse,
    ProviderError,
    ProviderErrorCategory,
    ProviderHealth,
    ProviderUsage,
)
from app.ai.providers.google_gemma import GemmaProviderError, GoogleGemmaProvider
from app.config.settings import ConfigurationError, Settings, load_settings_from_env
from app.runtime.request_context import RequestContext
from app.research.browser import FetchedPage
from app.research.browser.playwright_client import PlaywrightClient
from app.research.fetchers import PageFetcher, classify_fetch_error
from app.research.orchestrator import ResearchOrchestrator
from app.sources.registry import SourceRegistry


# 1. Gemini configured with 5s is rejected before provider execution
def test_gemini_5s_timeout_rejected_before_execution() -> None:
    with pytest.raises(ConfigurationError):
        Settings(gemini_request_timeout_seconds=5).validate()

    bad_settings = Settings(gemini_api_key="test-key", gemini_request_timeout_seconds=5)
    provider = GoogleGemmaProvider(settings=bad_settings)
    with pytest.raises(GemmaProviderError) as exc_info:
        provider._get_client()
    assert exc_info.value.category == ProviderErrorCategory.INVALID_REQUEST
    assert exc_info.value.status_code == 400


# 2. Gemini configured with 12s sends a valid 12000ms deadline to HttpOptions
def test_gemini_12s_timeout_sends_valid_http_options() -> None:
    settings = Settings(gemini_api_key="test-key", gemini_request_timeout_seconds=12)
    settings.validate()
    provider = GoogleGemmaProvider(settings=settings)

    captured = {}

    class _FakeHttpOptions:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    class _FakeRetryOptions:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class _FakeClient:
        def __init__(self, api_key, http_options):
            captured["api_key"] = api_key

    fake_types = MagicMock(HttpOptions=_FakeHttpOptions, HttpRetryOptions=_FakeRetryOptions)
    fake_genai = MagicMock(Client=_FakeClient)

    with patch.dict("sys.modules", {"google": MagicMock(genai=fake_genai), "google.genai": fake_genai, "google.genai.types": fake_types}):
        with patch("google.genai.types", fake_types, create=True):
            client = provider._get_client()
            assert client is not None
            assert captured["timeout"] == 12000


# 3. Insufficient remaining job time (<10s) skips Gemini and does not count as a provider request
@pytest.mark.asyncio
async def test_insufficient_remaining_time_skips_gemini_without_counting_request() -> None:
    settings = Settings(
        ai_enabled=True,
        ai_enrichment_enabled=True,
        ai_primary_provider="groq",
        ai_fallback_provider="gemini",
        ai_max_requests_per_job=5,
        ai_max_requests_per_process=10,
    )
    groq = MagicMock()
    groq.name = "groq"
    groq.is_configured.return_value = True
    groq.get_health.return_value = ProviderHealth(provider_name="groq", state="closed", available=True)
    groq.credential_manager = MagicMock(active_slot_number=1)
    groq.enrich_metadata = AsyncMock(
        side_effect=ProviderError("503 unavailable", provider="groq", category=ProviderErrorCategory.SERVER_5XX, status_code=503)
    )

    gemini = MagicMock()
    gemini.name = "gemini"
    gemini.is_configured.return_value = True
    gemini.get_health.return_value = ProviderHealth(provider_name="gemini", state="closed", available=True)
    gemini.credential_manager = MagicMock(active_slot_number=1)
    gemini.enrich_metadata = AsyncMock()

    budget = GlobalAIBudget()
    pm = ProviderManager(settings=settings, groq_provider=groq, gemini_provider=gemini, budget=budget)
    ctx = RequestContext(platform="telegram", user_id="u1", category="hackathons")

    res = await pm.enrich_metadata_sequentially(
        "source text",
        [{"title": "Test"}],
        ctx,
        remaining_deadline_seconds=7.5,
    )

    assert res.provider_used is None
    assert res.selection_reason == "AI_SKIPPED_INSUFFICIENT_DEADLINE"
    assert res.requests_made == 1  # Only Groq was called; Gemini was skipped
    gemini.enrich_metadata.assert_not_called()
    snap = budget.snapshot()
    assert snap["rejected_by_budget"] == 1
    assert snap["per_provider"]["gemini"]["attempted"] == 0


# 4. HTTP 400 INVALID_ARGUMENT never causes retries or credential rotation
@pytest.mark.asyncio
async def test_http_400_never_retries_or_rotates_credentials() -> None:
    settings = Settings(
        ai_enabled=True,
        gemini_enrichment_enabled=True,
        gemini_api_keys=["gem-k1", "gem-k2"],
        gemini_request_timeout_seconds=12,
        ai_max_retries=2,
    )
    mock_client = MagicMock()
    mock_client.aio.models.generate_content = AsyncMock(side_effect=RuntimeError(
        "400 INVALID_ARGUMENT: Manually set deadline 5s is too short."
    ))
    provider = GoogleGemmaProvider(settings=settings, client=mock_client)
    provider._injected_client = False  # Exercise real 400/401 handling path

    with pytest.raises(GemmaProviderError) as exc_info:
        await provider.extract_opportunities("sample hackathon text", source_url="https://example.com")

    assert exc_info.value.category == ProviderErrorCategory.INVALID_REQUEST
    assert exc_info.value.status_code == 400
    assert mock_client.aio.models.generate_content.await_count == 1
    assert provider.credential_manager.active_slot == "slot_1"
    await provider.close()


# 5 & 6. Groq is selected first when configured; legacy AI_PROVIDER=google does not override AI_PRIMARY_PROVIDER
@pytest.mark.asyncio
async def test_groq_selected_first_and_legacy_ai_provider_does_not_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AI_PROVIDER", "google")
    monkeypatch.setenv("AI_PRIMARY_PROVIDER", "groq")
    monkeypatch.setenv("AI_FALLBACK_PROVIDER", "gemini")
    monkeypatch.setenv("AI_ENRICHMENT_ENABLED", "true")
    monkeypatch.setenv("GEMINI_REQUEST_TIMEOUT_SECONDS", "12")
    settings = load_settings_from_env()

    groq = MagicMock()
    groq.name = "groq"
    groq.is_configured.return_value = True
    groq.get_health.return_value = ProviderHealth(provider_name="groq", state="closed", available=True)
    groq.credential_manager = MagicMock(active_slot_number=1)
    groq.enrich_metadata = AsyncMock(
        return_value=ProviderEnrichmentResponse(
            provider="groq",
            items=[{"title": "Hack"}],
            usage=ProviderUsage(input_tokens=10, output_tokens=5, total_tokens=15, usage_available=True),
        )
    )

    gemini = MagicMock()
    gemini.name = "gemini"
    gemini.is_configured.return_value = True
    gemini.get_health.return_value = ProviderHealth(provider_name="gemini", state="closed", available=True)
    gemini.enrich_metadata = AsyncMock()

    pm = ProviderManager(settings=settings, groq_provider=groq, gemini_provider=gemini, budget=GlobalAIBudget())
    res = await pm.enrich_metadata_sequentially(
        "source",
        [{"title": "Hack"}],
        RequestContext(platform="telegram", user_id="u1", category="hackathons"),
        remaining_deadline_seconds=20.0,
    )

    assert res.provider_used == "groq"
    groq.enrich_metadata.assert_awaited_once()
    gemini.enrich_metadata.assert_not_called()


# 7. Orchestrator routes non-injected enrichment through ProviderManager rather than bypassing it
@pytest.mark.asyncio
async def test_orchestrator_uses_provider_manager_not_legacy_ai_client() -> None:
    settings = Settings(ai_enabled=True, ai_enrichment_enabled=True, groq_enrichment_enabled=True)
    orch = ResearchOrchestrator(settings=settings)
    orch.ai.extract_and_validate = AsyncMock(side_effect=AssertionError("Legacy AIClient bypassed ProviderManager!"))
    orch.enricher.provider_manager.enrich_metadata_sequentially = AsyncMock(
        return_value=MagicMock(items=[], requests_made=1, selection_reason="primary_success", error_summary=None)
    )

    page = FetchedPage(
        url="https://example.com/hack",
        status_code=200,
        title="Hackathon 2026",
        text="Join Hackathon 2026 register open deadline 2026-12-30 " * 5,
        is_success=True,
        raw_html="<html><body>Hackathon 2026</body></html>",
    )
    orch.fetcher.fetch = AsyncMock(return_value=page)

    source = MagicMock(
        id="custom_test",
        name="Custom Test",
        url="https://example.com/hack",
        access_method="PUBLIC_HTML",
        parser_type="generic_html",
        category="hackathons",
        authority_level="official_organiser",
        is_standing_scheme=False,
    )
    ctx = RequestContext(platform="telegram", user_id="u1", category="hackathons")
    job_ai_state = {"requests_made": 0, "max_requests": 3, "max_process_requests": 6}

    await orch._research_single_source(
        source=source,
        context=ctx,
        source_timeout=15.0,
        job_ai_state=job_ai_state,
    )

    orch.enricher.provider_manager.enrich_metadata_sequentially.assert_awaited_once()
    orch.ai.extract_and_validate.assert_not_called()
    assert job_ai_state["requests_made"] == 1


# 8 & 9. MassChallenge HTTP/2 failure is NOT HTTP 200 and HTTP/1.1 fallback is bounded
@pytest.mark.asyncio
async def test_masschallenge_http2_failure_not_reported_as_200_and_bounded_http11_fallback() -> None:
    pw = MagicMock(spec=PlaywrightClient)
    pw.is_available.return_value = True
    pw.fetch_page = AsyncMock(
        return_value=FetchedPage(
            url="https://masschallenge.org/programs/",
            status_code=0,
            is_success=False,
            engine_used="playwright",
            error_code="HTTP2_PROTOCOL_ERROR",
        )
    )

    fetcher = PageFetcher(settings=Settings(), playwright_client=pw)
    fetcher.obscura = MagicMock(is_available=MagicMock(return_value=False))
    http_calls = 0

    def fake_http11(url: str, timeout: float = 12.0) -> FetchedPage:
        nonlocal http_calls
        http_calls += 1
        return FetchedPage(
            url=url,
            status_code=0,
            is_success=False,
            engine_used="http_lightweight",
            error_code="REMOTE_DISCONNECTED",
        )

    fetcher._async_http.fetch = AsyncMock(side_effect=fake_http11)  # type: ignore[method-assign]

    page = await fetcher.fetch("https://masschallenge.org/programs/", access_method="JAVASCRIPT_RENDERED")
    assert page.is_success is False
    assert page.status_code == 0
    assert classify_fetch_error(page) == "HTTP2_PROTOCOL_ERROR"
    assert pw.fetch_page.await_count == 1
    assert http_calls == 1


# 10. Startup World Cup 404 does not trigger browser fallback and registry uses verified URL
@pytest.mark.asyncio
async def test_startup_world_cup_404_no_browser_fallback_and_registry_url() -> None:
    reg = SourceRegistry()
    swc = reg.get_source_by_id("startup_world_cup")
    assert swc is not None
    assert swc.url == "https://www.startupworldcup.io/"

    pw = MagicMock(spec=PlaywrightClient)
    pw.is_available.return_value = True
    pw.fetch_page = AsyncMock()
    fetcher = PageFetcher(settings=Settings(), playwright_client=pw)
    fetcher._async_http.fetch = AsyncMock(  # type: ignore[method-assign]
        return_value=FetchedPage(
            url="https://www.startupworldcup.io/apply",
            status_code=404,
            is_success=False,
            engine_used="http_lightweight",
            error_code="HTTP_404_STALE_URL",
        )
    )

    res = await fetcher.fetch("https://www.startupworldcup.io/apply", access_method="PUBLIC_HTML")
    assert res.status_code == 404
    assert classify_fetch_error(res) == "HTTP_404_STALE_URL"
    pw.fetch_page.assert_not_called()


# 11. Slow government portals do not block the complete job
@pytest.mark.asyncio
async def test_slow_government_portal_timeout_does_not_launch_playwright() -> None:
    reg = SourceRegistry()
    ist = reg.get_source_by_id("ist_startup_funding")
    assert ist is not None
    assert ist.health_status == "degraded"
    assert ist.health_status == "degraded"

    pw = MagicMock(spec=PlaywrightClient)
    pw.is_available.return_value = True
    pw.fetch_page = AsyncMock()
    fetcher = PageFetcher(settings=Settings(), playwright_client=pw)
    fetcher._async_http.fetch = AsyncMock(  # type: ignore[method-assign]
        return_value=FetchedPage(
            url="https://www.indiascienceandtechnology.gov.in/funding-opportunities-startups",
            status_code=0,
            is_success=False,
            engine_used="http_lightweight",
            error_code="NETWORK_TIMEOUT: timed out",
        )
    )

    res = await fetcher.fetch(
        "https://www.indiascienceandtechnology.gov.in/funding-opportunities-startups",
        access_method="PUBLIC_HTML",
    )
    assert res.is_success is False
    assert classify_fetch_error(res) == "NETWORK_TIMEOUT"
    pw.fetch_page.assert_not_called()


# 12. TLS validation remains enabled (never verify=False or ssl=False)
def test_tls_validation_remains_enabled() -> None:
    code_lines = [
        line for line in inspect.getsource(PageFetcher).splitlines()
        if not line.strip().startswith("#")
    ]
    src = "\n".join(code_lines)
    assert "verify=False" not in src
    assert "ssl=False" not in src
    assert "CERT_NONE" not in src


# 13. AI request telemetry counts actual Groq and Gemini calls and excludes skipped requests
@pytest.mark.asyncio
async def test_ai_request_telemetry_counts_groq_and_gemini_excludes_skipped() -> None:
    settings = Settings(
        ai_enabled=True,
        ai_enrichment_enabled=True,
        ai_primary_provider="groq",
        ai_fallback_provider="gemini",
        ai_max_requests_per_job=5,
        ai_max_requests_per_process=10,
    )
    groq = MagicMock()
    groq.name = "groq"
    groq.is_configured.return_value = True
    groq.get_health.return_value = ProviderHealth(provider_name="groq", state="closed", available=True)
    groq.credential_manager = MagicMock(active_slot_number=1)
    groq.enrich_metadata = AsyncMock(
        side_effect=ProviderError("503", provider="groq", category=ProviderErrorCategory.SERVER_5XX, status_code=503)
    )

    gemini = MagicMock()
    gemini.name = "gemini"
    gemini.is_configured.return_value = True
    gemini.get_health.return_value = ProviderHealth(provider_name="gemini", state="closed", available=True)
    gemini.credential_manager = MagicMock(active_slot_number=1)
    gemini.enrich_metadata = AsyncMock(
        return_value=ProviderEnrichmentResponse(
            provider="gemini",
            items=[{"title": "Hack"}],
            usage=ProviderUsage(input_tokens=50, output_tokens=20, total_tokens=70, usage_available=True),
        )
    )

    budget = GlobalAIBudget()
    pm = ProviderManager(settings=settings, groq_provider=groq, gemini_provider=gemini, budget=budget)
    res = await pm.enrich_metadata_sequentially(
        "source",
        [{"title": "Hack"}],
        RequestContext(platform="telegram", user_id="u1", category="hackathons"),
        remaining_deadline_seconds=15.0,
    )

    assert res.requests_made == 2
    snap = budget.snapshot()
    assert snap["per_provider"]["groq"]["attempted"] == 1
    assert snap["per_provider"]["gemini"]["attempted"] == 1
    assert snap["per_provider"]["gemini"]["successful"] == 1
