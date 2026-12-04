"""OS-017 Mocked Integration Tests: ResearchOrchestrator -> MetadataEnricher -> Formatter."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.ai.circuit_breaker import AICircuitBreaker
from app.ai.providers.groq import (
    GroqBrowserDiscoveryResult,
    GroqEnrichedField,
    GroqEnrichedOpportunity,
    GroqEnrichmentBatch,
    GroqProvider,
    GroqProviderError,
)
from app.config.settings import Settings
from app.opportunities.enums import FieldVerificationStatus
from app.platforms.common.response_models import JobStatus
from app.platforms.telegram.formatters.response_formatter import format_opportunity_card
from app.research.browser import FetchedPage
from app.research.enrichment import MetadataEnricher
from app.research.extractors import DeterministicExtractorRegistry
from app.research.orchestrator import ResearchOrchestrator
from app.runtime.request_context import RequestContext
from app.sources.registry import SourceConfig, SourceRegistry


def _make_settings(**overrides) -> Settings:
    defaults = dict(
        app_env="test",
        ai_enabled=False,
        gemini_api_key=None,
        groq_api_key=None,
        groq_browser_search_enabled=True,
        groq_max_browser_search_calls_per_job=2,
        groq_max_enrichment_items_per_job=5,
        research_source_timeout_seconds=5.0,
        research_job_deadline_seconds=15.0,
        research_max_concurrent_sources=2,
        playwright_fallback_enabled=False,
    )
    defaults.update(overrides)
    return Settings(**defaults)


def _devfolio_listing_html() -> str:
    payload = {
        "props": {
            "pageProps": {
                "dehydratedState": {
                    "queries": [
                        {
                            "state": {
                                "data": {
                                    "open_hackathons": [
                                        {
                                            "name": "ABHYUDAYA 2026",
                                            "slug": "abhyudaya",
                                            "is_online": False,
                                            "starts_at": "2099-12-10T09:00:00+05:30",
                                            "settings": {"reg_ends_at": "2099-12-08T18:00:00+05:30"},
                                        }
                                    ]
                                }
                            }
                        }
                    ]
                }
            }
        }
    }
    return f'<html><body><script id="__NEXT_DATA__" type="application/json">{json.dumps(payload)}</script></body></html>'


def _abhyudaya_detail_html() -> str:
    payload = {
        "props": {
            "pageProps": {
                "hackathon": {
                    "name": "ABHYUDAYA 2026",
                    "slug": "abhyudaya",
                    "is_online": False,
                    "city": "Challakere Rural",
                    "country": "India",
                    "starts_at": "2099-12-10T09:00:00+05:30",
                    "settings": {"reg_ends_at": "2099-12-08T18:00:00+05:30"},
                    "faqs": [
                        {"question": "Registration costs?", "answer": "Nada. Free entry for all."},
                    ],
                }
            }
        }
    }
    return f'<html><body><script id="__NEXT_DATA__" type="application/json">{json.dumps(payload)}</script></body></html>'


@pytest.mark.asyncio
async def test_orchestrator_detail_page_enrichment_and_formatter_e2e_mocked():
    """[MOCKED] Listing page -> detail page deterministic enrichment -> Telegram card formatting."""
    settings = _make_settings()
    src = SourceConfig(
        id="devfolio",
        name="Devfolio",
        category="hackathons",
        url="https://devfolio.co/hackathons",
        access_method="PUBLIC_HTML",
    )
    registry = MagicMock(spec=SourceRegistry)
    registry.get_sources_for_request.return_value = [src]

    async def fake_fetch(url, **kwargs):
        if "abhyudaya.devfolio.co" in url:
            return FetchedPage(
                url="https://abhyudaya.devfolio.co/overview",
                text="ABHYUDAYA 2026. Happening: Challakere Rural, India. Registration costs? Nada.",
                raw_html=_abhyudaya_detail_html(),
                is_success=True,
                status_code=200,
            )
        return FetchedPage(
            url="https://devfolio.co/hackathons",
            text="ABHYUDAYA 2026 hackathon register",
            raw_html=_devfolio_listing_html(),
            is_success=True,
            status_code=200,
        )

    fetcher = MagicMock()
    fetcher.fetch = AsyncMock(side_effect=fake_fetch)

    enricher = MetadataEnricher(settings=settings, fetcher=fetcher)
    orchestrator = ResearchOrchestrator(
        settings=settings,
        source_registry=registry,
        fetcher=fetcher,
        deterministic_extractor=DeterministicExtractorRegistry(),
        enricher=enricher,
    )

    ctx = RequestContext(user_id=42, chat_id=42, category="hackathons")
    resp = await orchestrator.execute_research(ctx)

    assert resp.status == JobStatus.COMPLETED.value
    assert len(resp.opportunities) == 1
    opp = resp.opportunities[0]
    assert opp.title == "ABHYUDAYA 2026"
    assert opp.location == "Challakere Rural, India"
    assert opp.mode == "Offline"
    assert opp.participation_fee == "Free"
    assert opp.prize_pool == "Unknown"
    assert opp.field_evidence["prize_pool"].status == FieldVerificationStatus.NOT_DISCLOSED.value
    assert resp.groq_browser_search_calls_made == 0

    rendered = format_opportunity_card(opp, index=1)
    assert "Challakere Rural, India" in rendered
    assert "Not disclosed" in rendered
    assert "PPO/Internship" not in rendered


@pytest.mark.asyncio
async def test_orchestrator_groq_enrichment_and_fallback_mocked():
    """[MOCKED] Groq enriches missing prize_pool when detail page lacks it, and strips hallucinations."""
    settings = _make_settings(groq_api_key="gsk_test")
    src = SourceConfig(
        id="devfolio",
        name="Devfolio",
        category="hackathons",
        url="https://devfolio.co/hackathons",
        access_method="PUBLIC_HTML",
    )
    registry = MagicMock(spec=SourceRegistry)
    registry.get_sources_for_request.return_value = [src]

    detail_fetches = 0
    async def fake_fetch(url, **kwargs):
        nonlocal detail_fetches
        if "abhyudaya.devfolio.co" in url:
            detail_fetches += 1
            return FetchedPage(
                url="https://abhyudaya.devfolio.co/overview",
                text=("ABHYUDAYA 2026. Happening: Challakere Rural, India. Free entry." +
                      (" ABHYUDAYA 2026. Total Prize Pool: INR 75,000." if detail_fetches > 1 else "")),
                raw_html=_abhyudaya_detail_html(),
                is_success=True,
                status_code=200,
            )
        return FetchedPage(
            url="https://devfolio.co/hackathons",
            text="ABHYUDAYA 2026 hackathon register",
            raw_html=_devfolio_listing_html(),
            is_success=True,
            status_code=200,
        )

    fetcher = MagicMock()
    fetcher.fetch = AsyncMock(side_effect=fake_fetch)

    mock_groq = MagicMock(spec=GroqProvider)
    mock_groq.is_configured.return_value = True
    mock_groq.circuit_breaker = AICircuitBreaker()
    mock_groq.browser_search = AsyncMock(
        return_value=GroqBrowserDiscoveryResult(
            content="ABHYUDAYA 2026. Total Prize Pool: INR 75,000.",
            accessed_urls=["https://abhyudaya.devfolio.co/overview"],
            search_snippets_only=False,
        )
    )
    mock_groq.extract_structured_metadata = AsyncMock(
        return_value=GroqEnrichmentBatch(
            items=[
                GroqEnrichedOpportunity(
                    title="ABHYUDAYA 2026",
                    official_source_url="https://abhyudaya.devfolio.co/",
                    prize_pool=GroqEnrichedField(
                        value="INR 75,000",
                        source_url="https://abhyudaya.devfolio.co/overview",
                        evidence_excerpt="ABHYUDAYA 2026. Total Prize Pool: INR 75,000",
                    ),
                    eligibility=GroqEnrichedField(
                        value="PhD students only",
                        source_url="https://abhyudaya.devfolio.co/overview",
                        evidence_excerpt="hallucinated",
                    ),
                )
            ]
        )
    )

    enricher = MetadataEnricher(settings=settings, fetcher=fetcher, groq_provider=mock_groq)
    orchestrator = ResearchOrchestrator(
        settings=settings,
        source_registry=registry,
        fetcher=fetcher,
        deterministic_extractor=DeterministicExtractorRegistry(),
        enricher=enricher,
    )

    ctx = RequestContext(user_id=43, chat_id=43, category="hackathons")
    from app.runtime.metrics import Metrics, metrics_scope
    metrics = Metrics(True)
    with metrics_scope(metrics):
        resp = await orchestrator.execute_research(ctx)
    assert "research.deterministic" not in metrics.snapshot()

    assert resp.status == JobStatus.COMPLETED.value
    assert resp.groq_browser_search_calls_made == 1
    assert resp.groq_extraction_calls_made == 1
    assert len(resp.opportunities) == 1
    assert resp.opportunities[0].prize_pool == "INR 75,000"


@pytest.mark.asyncio
async def test_orchestrator_preserves_results_when_groq_errors_mocked():
    """[MOCKED] GroqProviderError during enrichment does not fail the job or drop opportunities."""
    settings = _make_settings(groq_api_key="gsk_test")
    src = SourceConfig(
        id="devfolio",
        name="Devfolio",
        category="hackathons",
        url="https://devfolio.co/hackathons",
        access_method="PUBLIC_HTML",
    )
    registry = MagicMock(spec=SourceRegistry)
    registry.get_sources_for_request.return_value = [src]

    async def fake_fetch(url, **kwargs):
        if "abhyudaya.devfolio.co" in url:
            return FetchedPage(
                url="https://abhyudaya.devfolio.co/overview",
                text="ABHYUDAYA 2026. Happening: Challakere Rural, India. Free entry.",
                raw_html=_abhyudaya_detail_html(),
                is_success=True,
                status_code=200,
            )
        return FetchedPage(
            url="https://devfolio.co/hackathons",
            text="ABHYUDAYA 2026 hackathon register",
            raw_html=_devfolio_listing_html(),
            is_success=True,
            status_code=200,
        )

    fetcher = MagicMock()
    fetcher.fetch = AsyncMock(side_effect=fake_fetch)

    mock_groq = MagicMock(spec=GroqProvider)
    mock_groq.is_configured.return_value = True
    mock_groq.circuit_breaker = AICircuitBreaker()
    mock_groq.browser_search = AsyncMock(side_effect=GroqProviderError("Groq 503"))

    enricher = MetadataEnricher(settings=settings, fetcher=fetcher, groq_provider=mock_groq)
    orchestrator = ResearchOrchestrator(
        settings=settings,
        source_registry=registry,
        fetcher=fetcher,
        deterministic_extractor=DeterministicExtractorRegistry(),
        enricher=enricher,
    )

    ctx = RequestContext(user_id=44, chat_id=44, category="hackathons")
    resp = await orchestrator.execute_research(ctx)

    assert resp.status == JobStatus.COMPLETED.value
    assert len(resp.opportunities) == 1
    assert resp.opportunities[0].location == "Challakere Rural, India"
