"""Integration tests for research pipeline reliability, provider resilience, and error classification."""

from __future__ import annotations

import asyncio
import urllib.error
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.ai.circuit_breaker import AICircuitBreaker
from app.ai.client import AIClient
from app.ai.model_config import GemmaModelConfig
from app.ai.providers.google_gemma import GemmaProviderError, GoogleGemmaProvider
from app.ai.schemas.opportunity_output import ExtractedOpportunity, ExtractionResult
from app.config.settings import Settings
from app.opportunities.enums import FreshnessStatus
from app.opportunities.schemas import Opportunity
from app.platforms.common.response_models import ResearchResponse
from app.research.browser import FetchedPage
from app.research.browser.playwright_client import PlaywrightClient, check_browser_readiness
from app.research.fetchers import PageFetcher
from app.research.orchestrator import ResearchOrchestrator
from app.runtime.request_context import RequestContext
from app.sources.registry import SourceConfig, SourceRegistry


# ==============================================================================
# R1: PLAYWRIGHT RUNTIME READINESS & DIAGNOSTICS
# ==============================================================================

def test_playwright_readiness_diagnostic_verified():
    """Verify that check_browser_readiness reports ready when chromium executable exists."""
    is_ready, msg = check_browser_readiness()
    # On this Windows host, chromium binary is either verified or missing with actionable message
    assert isinstance(is_ready, bool)
    assert isinstance(msg, str)
    if not is_ready:
        assert "playwright install chromium" in msg


def test_playwright_readiness_diagnostic_missing_browser():
    """Simulate missing chromium binary and verify actionable setup instructions."""
    with patch("playwright.sync_api.sync_playwright") as mock_pw:
        mock_instance = MagicMock()
        mock_pw.return_value.__enter__.return_value = mock_instance
        mock_instance.chromium.executable_path = "C:\\fake\\path\\chrome.exe"
        with patch("os.path.exists", return_value=False):
            is_ready, msg = check_browser_readiness()
            assert is_ready is False
            assert "playwright install chromium" in msg


@pytest.mark.asyncio
@pytest.mark.mock_browser_process
async def test_playwright_fetch_page_missing_executable_error_code():
    """Verify that PlaywrightClient classifies missing chromium binary as PLAYWRIGHT_BROWSER_NOT_INSTALLED."""
    # Controlled launch-failure fixture models an already-established boundary
    # so the executable diagnostic remains reachable. Real capability is always
    # false and is covered independently; no browser process starts here.
    with patch("app.research.browser.playwright_client.async_playwright") as mock_pw, patch(
        "app.research.browser.playwright_client.has_enforced_browser_isolation", return_value=True
    ):
        mock_p = MagicMock()
        mock_p.stop = AsyncMock()
        mock_pw.return_value.__aenter__.return_value = mock_p
        mock_p.chromium.launch = AsyncMock(
            side_effect=Exception("Executable doesn't exist at C:\\Users\\... Please run: playwright install")
        )
        settings = Settings(playwright_fallback_enabled=True)
        client = PlaywrightClient(settings=settings)
        res = await client.fetch_page("https://93.184.216.34")
        assert res.is_success is False
        assert res.engine_used == "playwright"
        assert res.error_code == "PLAYWRIGHT_BROWSER_NOT_INSTALLED"
        await client.close()


# ==============================================================================
# R2: SOURCE FETCHING & ERROR CLASSIFICATION
# ==============================================================================

def test_http_lightweight_403_forbidden_classification():
    """Verify that HTTP 403 Forbidden (Cloudflare/WAF) is cleanly classified without unhandled exception."""
    fetcher = PageFetcher(Settings())
    http_error = urllib.error.HTTPError(
        url="https://devpost.com/hackathons",
        code=403,
        msg="Forbidden",
        hdrs={},
        fp=None,
    )
    mock_opener = MagicMock()
    mock_opener.open.side_effect = http_error
    with patch("urllib.request.build_opener", return_value=mock_opener):
        page = fetcher._fetch_http_lightweight("https://devpost.com/hackathons")
        assert page.is_success is False
        assert page.status_code == 403
        assert page.error_code == "HTTP_403_FORBIDDEN"


def test_http_lightweight_429_too_many_requests_classification():
    """Verify that HTTP 429 Too Many Requests is cleanly classified."""
    fetcher = PageFetcher(Settings())
    http_error = urllib.error.HTTPError(
        url="https://unstop.com/hackathons",
        code=429,
        msg="Too Many Requests",
        hdrs={},
        fp=None,
    )
    mock_opener = MagicMock()
    mock_opener.open.side_effect = http_error
    with patch("urllib.request.build_opener", return_value=mock_opener):
        page = fetcher._fetch_http_lightweight("https://unstop.com/hackathons")
        assert page.is_success is False
        assert page.status_code == 429
        assert page.error_code == "HTTP_429_TOO_MANY_REQUESTS"


def test_http_lightweight_500_server_error_classification():
    """Verify that HTTP 500 Internal Server Error is cleanly classified."""
    fetcher = PageFetcher(Settings())
    http_error = urllib.error.HTTPError(
        url="https://startupindia.gov.in/search",
        code=500,
        msg="Internal Server Error",
        hdrs={},
        fp=None,
    )
    mock_opener = MagicMock()
    mock_opener.open.side_effect = http_error
    with patch("urllib.request.build_opener", return_value=mock_opener):
        page = fetcher._fetch_http_lightweight("https://startupindia.gov.in/search")
        assert page.is_success is False
        assert page.status_code == 500
        assert page.error_code == "HTTP_500_SERVER_ERROR"


# ==============================================================================
# R3: GEMMA 4 QUOTA, CIRCUIT BREAKER & BACKOFF
# ==============================================================================

@pytest.mark.asyncio
async def test_gemma_provider_input_token_budgeting():
    """Verify that source text exceeding max_input_chars is truncated to protect the 16k TPM limit."""
    huge_text = "Hackathon opportunity content. " * 1000  # ~31,000 characters
    mock_response = MagicMock()
    mock_response.text = '{"opportunities": [], "reasoning_summary": "Clean input test"}'

    captured_prompt = []

    def mock_generate_content(model, contents, config):
        captured_prompt.append(contents)
        return mock_response

    mock_client = MagicMock()
    mock_client.models.generate_content = mock_generate_content

    settings = Settings(gemini_api_key="test-key", ai_max_input_chars=5000)
    provider = GoogleGemmaProvider(settings=settings, client=mock_client)

    result = await provider.extract_opportunities(huge_text, source_url="https://example.com")
    assert result.reasoning_summary == "Clean input test"
    assert len(captured_prompt) == 1
    # Check that the prompt contains the truncation notice and is within budget
    assert "[... Content truncated to preserve token budget ...]" in captured_prompt[0]
    assert len(captured_prompt[0]) < 8000  # Far below the 31k original text


@pytest.mark.asyncio
async def test_gemma_503_exponential_backoff_and_recovery():
    """Verify that 503 Unavailable triggers backoff retry and succeeds if service recovers."""
    attempts = 0

    def mock_generate_content(model, contents, config):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise Exception("503 UNAVAILABLE: The model is overloaded. Please try again later.")
        mock_resp = MagicMock()
        mock_resp.text = '{"opportunities": [], "reasoning_summary": "Recovered from 503"}'
        return mock_resp

    mock_client = MagicMock()
    mock_client.models.generate_content = mock_generate_content

    settings = Settings(gemini_api_key="test-key", ai_max_retries=2)
    provider = GoogleGemmaProvider(settings=settings, client=mock_client)

    with patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        res = await provider.extract_opportunities("Hackathon event details", "https://example.com")
        assert res.reasoning_summary == "Recovered from 503"
        assert attempts == 2
        mock_sleep.assert_called_once()


@pytest.mark.asyncio
async def test_gemma_429_trips_in_memory_circuit_breaker():
    """Verify that HTTP 429 trips the circuit breaker and subsequent requests fast-fail."""
    breaker = AICircuitBreaker(default_cooldown_seconds=30.0)
    assert breaker.is_available() is True
    assert breaker.is_open() is False

    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = Exception(
        "429 RESOURCE_EXHAUSTED: Quota exceeded for Generate Content API input tokens per minute. Limit: 16000"
    )

    settings = Settings(gemini_api_key="test-key", ai_circuit_breaker_cooldown_seconds=30.0)
    with patch("app.ai.providers.google_gemma.get_circuit_breaker", return_value=breaker):
        provider = GoogleGemmaProvider(settings=settings, client=mock_client)

        with pytest.raises(GemmaProviderError, match="429"):
            await provider.extract_opportunities("Hackathon details", "https://example.com")

        # Circuit breaker must now be open
        assert breaker.is_open() is True
        assert breaker.remaining_cooldown() > 0

        # Next call must fast-fail immediately without calling client
        mock_client.models.generate_content.reset_mock()
        with pytest.raises(GemmaProviderError, match="circuit breaker open"):
            await provider.extract_opportunities("Hackathon details", "https://example.com")
        mock_client.models.generate_content.assert_not_called()


@pytest.mark.asyncio
async def test_ai_client_suppresses_requests_when_circuit_breaker_open():
    """Verify AIClient immediately fast-fails during circuit breaker cooldown without consuming quota."""
    breaker = AICircuitBreaker(default_cooldown_seconds=60.0)
    breaker.trip(cooldown_seconds=60.0, reason="Test Quota Limit")

    mock_provider = MagicMock()
    client = AIClient(settings=Settings(gemini_api_key="test-key"), provider=mock_provider, circuit_breaker=breaker)

    res = await client.extract_and_validate("Hackathon info", "https://example.com")
    assert res.opportunities == []
    assert "circuit breaker active" in res.reasoning_summary.lower()
    mock_provider.extract_opportunities.assert_not_called()


# ==============================================================================
# R4 & R5: PRE-FILTERING, PARTIAL RESULTS & TRANSPARENT WARNINGS
# ==============================================================================

@pytest.mark.asyncio
async def test_prefiltering_skips_ai_for_anti_bot_challenge_pages():
    """Verify that pages containing bot challenge text (e.g. Cloudflare) skip AI extraction."""
    challenge_page = FetchedPage(
        url="https://devpost.com/hackathons",
        status_code=200,
        title="Just a moment... Cloudflare",
        text="Attention Required! | Cloudflare. Please complete the security check to access devpost.com.",
        is_success=True,
    )

    mock_fetcher = MagicMock()
    mock_fetcher.fetch = AsyncMock(return_value=challenge_page)

    mock_ai = MagicMock()
    mock_ai.extract_and_validate = AsyncMock()

    orchestrator = ResearchOrchestrator(fetcher=mock_fetcher, ai_client=mock_ai)
    context = RequestContext(request_id="test-prefilter-challenge", category="hackathons")
    warnings: list[str] = []

    source = SourceConfig(id="devpost", name="Devpost Hackathons", category="hackathons", url="https://devpost.com/hackathons")
    opps = await orchestrator._research_single_source(source, context, warnings=warnings)

    assert opps == []
    mock_ai.extract_and_validate.assert_not_called()  # 100% token quota saved!
    assert any("anti-bot verification challenge" in w for w in warnings)


@pytest.mark.asyncio
async def test_prefiltering_skips_ai_when_no_opportunity_keywords():
    """Verify that pages with zero opportunity keywords skip AI extraction to save token quota."""
    empty_page = FetchedPage(
        url="https://example.com/about",
        status_code=200,
        title="About Us",
        text="Welcome to our corporate website. Privacy Policy, Terms of Service, Copyright 2026.",
        is_success=True,
    )

    mock_fetcher = MagicMock()
    mock_fetcher.fetch = AsyncMock(return_value=empty_page)

    mock_ai = MagicMock()
    mock_ai.extract_and_validate = AsyncMock()

    orchestrator = ResearchOrchestrator(fetcher=mock_fetcher, ai_client=mock_ai)
    context = RequestContext(request_id="test-prefilter-keywords", category="hackathons")
    warnings: list[str] = []

    source = SourceConfig(id="example", name="Example Site", category="hackathons", url="https://example.com/about")
    opps = await orchestrator._research_single_source(source, context, warnings=warnings)

    assert opps == []
    mock_ai.extract_and_validate.assert_not_called()
    assert any("No relevant opportunity keywords found" in w for w in warnings)


@pytest.mark.asyncio
async def test_partial_results_with_one_blocked_source():
    """Verify that when one source is 403 blocked and another succeeds, valid results are returned with transparent warnings."""
    blocked_page = FetchedPage(
        url="https://devpost.com/hackathons",
        status_code=403,
        is_success=False,
        error_code="HTTP_403_FORBIDDEN",
    )
    working_page = FetchedPage(
        url="https://mlh.io/seasons/2026/events",
        status_code=200,
        title="MLH Hackathons 2026",
        text="Applications open now. Join Global Hack Week hackathon competition. Registration deadline: December 31, 2026. Free entry.",
        is_success=True,
    )

    async def mock_fetch(url, **kwargs):
        if "devpost" in url:
            return blocked_page
        return working_page

    mock_fetcher = MagicMock()
    mock_fetcher.fetch = AsyncMock(side_effect=mock_fetch)

    mock_ai = MagicMock()
    mock_ai.extract_and_validate = AsyncMock(
        return_value=ExtractionResult(
            opportunities=[
                ExtractedOpportunity(
                    title="Global Hack Week 2026",
                    category="hackathons",
                    participation_mode="Online",
                    participation_fee="Free",
                    official_source_url="https://mlh.io/events/ghw-2026",
                    registration_deadline="December 31, 2026",
                    evidence_snippet="Global Hack Week 2026. Applications open now. Registration deadline: December 31, 2026.",
                )
            ],
            reasoning_summary="Valid extraction from MLH",
        )
    )

    # Setup registry with 2 sources
    mock_registry = MagicMock()
    mock_registry.get_sources_for_request.return_value = [
        SourceConfig(id="devpost", name="Devpost Hackathons", category="hackathons", url="https://devpost.com/hackathons"),
        SourceConfig(id="mlh", name="Major League Hacking (MLH)", category="hackathons", url="https://mlh.io/seasons/2026/events"),
    ]

    # This integration case asserts source isolation and partial-result behavior;
    # keep metadata enrichment out of the fixture so it cannot invoke providers.
    mock_enricher = MagicMock()
    mock_enricher.enrich_opportunities = AsyncMock(return_value=(0, 0))

    orchestrator = ResearchOrchestrator(
        source_registry=mock_registry,
        fetcher=mock_fetcher,
        ai_client=mock_ai,
        enricher=mock_enricher,
    )
    context = RequestContext(request_id="test-partial-results", category="hackathons")

    response = await orchestrator.execute_research(context)

    # 1. Pipeline succeeded partially
    assert response.is_success is True
    # 2. Working source returned genuine opportunity
    assert len(response.opportunities) == 1
    assert response.opportunities[0].title == "Global Hack Week 2026"
    assert response.opportunities[0].url == "https://mlh.io/events/ghw-2026"
    # 3. Transparent warning for the 403 blocked source is captured
    assert any("Devpost Hackathons: Temporarily blocked by website anti-bot protection (HTTP 403)" in w for w in response.warnings)
    # 4. Zero fabrication for the blocked source
    assert all(o.title != "Devpost" for o in response.opportunities)
