"""Integration tests for deterministic extraction, Gemma 503 resilience, and pipeline delivery (OS-014)."""

from __future__ import annotations

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.ai.circuit_breaker import AICircuitBreaker
from app.ai.client import AIClient
from app.ai.providers.google_gemma import GemmaProviderError
from app.config.settings import Settings
from app.platforms.telegram.formatters.response_formatter import format_research_response
from app.research.browser import FetchedPage
from app.research.orchestrator import ResearchOrchestrator
from app.runtime.request_context import RequestContext
from app.sources.registry import SourceConfig, SourceRegistry


def _make_test_settings(**overrides) -> Settings:
    defaults = dict(
        telegram_bot_token="123456:TESTTOKEN",
        gemini_api_key="AIzaSyFakeTestKeyForUnitTestingOnly123",
        ai_enabled=True,
        ai_max_retries=0,
        ai_request_timeout_seconds=5,
        research_max_concurrent_sources=3,
        research_request_timeout_seconds=10,
        bot_access_mode="public",
    )
    defaults.update(overrides)
    return Settings(**defaults)


@pytest.mark.asyncio
async def test_gemma_503_deterministic_extraction_succeeds_and_formats_telegram():
    """When Gemma returns 503 UNAVAILABLE, deterministic extraction still delivers verified opportunities."""
    settings = _make_test_settings()

    devfolio_payload = {
        "props": {
            "pageProps": {
                "dehydratedState": {
                    "queries": [
                        {
                            "state": {
                                "data": {
                                    "open_hackathons": [
                                        {
                                            "slug": "open-ai-hack-2099",
                                            "name": "Open AI Hack 2099",
                                            "starts_at": "2099-06-01T09:00:00+00:00",
                                            "is_online": True,
                                            "timezone": "Asia/Calcutta",
                                            "settings": {
                                                "reg_starts_at": "2026-01-01T00:00:00+00:00",
                                                "reg_ends_at": "2099-05-25T18:29:00+00:00",
                                            },
                                        }
                                    ],
                                    "past_hackathons": [
                                        {
                                            "slug": "expired-hack-2023",
                                            "name": "Expired Hack 2023",
                                            "is_online": True,
                                            "settings": {"reg_ends_at": "2023-05-01T00:00:00+00:00"},
                                        }
                                    ],
                                }
                            }
                        }
                    ]
                }
            }
        }
    }
    devfolio_html = f'<script id="__NEXT_DATA__">{json.dumps(devfolio_payload)}</script>'

    hack2skill_html = """
    <div class="card">
      <div>Build with Gemini</div>
      <div>FREE | VIRTUAL</div>
      <div>Registration Ends on Thu Dec 03 2099</div>
      <a href="/event/buildwithgemini">Register Now</a>
    </div>
    <div class="card">
      <div>Old Closed Event</div>
      <div>FREE | VIRTUAL</div>
      <div>Registration Ends on Mon Nov 30 2020</div>
      <a href="/event/oldclosed">Registration closed</a>
    </div>
    """

    src_devfolio = SourceConfig(
        id="devfolio",
        name="Devfolio Hackathons",
        category="hackathons",
        url="https://devfolio.co/hackathons",
        geographic_coverage="Global",
    )
    src_h2s = SourceConfig(
        id="hack2skill",
        name="Hack2Skill",
        category="hackathons",
        url="https://hack2skill.com/",
        geographic_coverage="India",
    )

    registry = MagicMock(spec=SourceRegistry)
    registry.get_sources_for_request.return_value = [src_devfolio, src_h2s]

    async def _fake_fetch(url: str) -> FetchedPage:
        if "devfolio" in url:
            return FetchedPage(
                url=url,
                text="Devfolio hackathon Open AI Hack 2099",
                raw_html=devfolio_html,
                is_success=True,
            )
        return FetchedPage(
            url=url,
            text="Hack2Skill hackathon Build with Gemini Register Now",
            raw_html=hack2skill_html,
            is_success=True,
        )

    fetcher = MagicMock()
    fetcher.fetch = AsyncMock(side_effect=_fake_fetch)

    provider = MagicMock()
    provider.extract_opportunities = AsyncMock(
        side_effect=GemmaProviderError("503 UNAVAILABLE: This model is currently experiencing high demand.")
    )
    ai_client = AIClient(settings=settings, provider=provider, circuit_breaker=AICircuitBreaker())

    orchestrator = ResearchOrchestrator(
        settings=settings,
        source_registry=registry,
        fetcher=fetcher,
        ai_client=ai_client,
    )

    ctx = RequestContext(user_id=101, category="hackathons")
    response = await orchestrator.execute_research(ctx)

    assert response.is_success
    titles = [o.title for o in response.opportunities]
    assert "Open AI Hack 2099" in titles
    assert "Build with Gemini" in titles
    # Expired/closed must be filtered out
    assert "Expired Hack 2023" not in titles
    assert "Old Closed Event" not in titles
    # Diagnostic warning about AI enrichment unavailability must be present
    assert any("ai enrichment unavailable" in w.lower() for w in response.warnings)

    tg_text = format_research_response(response)
    assert "Open AI Hack 2099" in tg_text
    assert "https://open-ai-hack-2099.devfolio.co/" in tg_text


@pytest.mark.asyncio
async def test_circuit_breaker_open_still_delivers_deterministic_ukri_grants():
    """When AI circuit breaker is open, UKRI deterministic grant extraction still succeeds."""
    settings = _make_test_settings()
    cb = AICircuitBreaker()
    cb.trip(cooldown_seconds=120.0, reason="429 RESOURCE_EXHAUSTED")

    ukri_html = """
    <ul>
      <li>
        <a href="/competition/2627/overview/abc-123">Engineering Biology Fund</a>
        Apply for up to £6 million. Eligibility UK businesses.
        Open now Opened: 1 December 2026 Closes: 3 February 2099
      </li>
      <li>
        <a href="/competition/2000/overview/old-999">Closed Grant</a>
        Closed Opened: 1 January 2024 Closes: 1 February 2024
      </li>
    </ul>
    """
    src_ukri = SourceConfig(
        id="ukri_innovate_uk",
        name="UKRI Innovate UK",
        category="grants",
        url="https://apply-for-innovation-funding.service.gov.uk/competition/search",
        geographic_coverage="UK",
        authority_level="official_government",
    )
    registry = MagicMock(spec=SourceRegistry)
    registry.get_sources_for_request.return_value = [src_ukri]

    fetcher = MagicMock()
    fetcher.fetch = AsyncMock(
        return_value=FetchedPage(
            url=src_ukri.url,
            text="UKRI Innovate UK grant competition Open now 2099",
            raw_html=ukri_html,
            is_success=True,
        )
    )

    provider = MagicMock()
    provider.extract_opportunities = AsyncMock()
    ai_client = AIClient(settings=settings, provider=provider, circuit_breaker=cb)

    orchestrator = ResearchOrchestrator(
        settings=settings,
        source_registry=registry,
        fetcher=fetcher,
        ai_client=ai_client,
    )

    ctx = RequestContext(user_id=202, category="grants")
    response = await orchestrator.execute_research(ctx)

    # Provider must NOT be called while circuit breaker is open
    provider.extract_opportunities.assert_not_called()
    assert len(response.opportunities) == 1
    assert response.opportunities[0].title == "Engineering Biology Fund"
    assert response.opportunities[0].category == "grants"
    assert response.opportunities[0].url == (
        "https://apply-for-innovation-funding.service.gov.uk/competition/2627/overview/abc-123"
    )
    assert any("circuit breaker" in w.lower() for w in response.warnings)


@pytest.mark.asyncio
async def test_official_url_precedence_and_multi_user_category_isolation():
    """Duplicate listings prefer higher-authority official URLs, and concurrent users remain isolated."""
    settings = _make_test_settings(ai_enabled=False)

    # Same event listed on an aggregator (JSON-LD) and on HackIndia (official_organiser)
    agg_html = """
    <script type="application/ld+json">
    {
      "@context": "https://schema.org",
      "@type": "Event",
      "name": "AgentVerse 26",
      "url": "https://aggregator.example.com/agentverse",
      "startDate": "2099-10-30",
      "offers": {"price": "0", "validThrough": "2099-12-05"}
    }
    </script>
    """
    hackindia_html = """
    <a href="/2099/agentverse-26">Live now · ends Dec 5 AgentVerse 26 Virtual · Oct 30 – Dec 5, 2099 · Applications open · Registration deadline: Dec 5, 2099</a>
    <p>Applications open. Registration deadline: Dec 5, 2099.</p>
    """
    ukri_html = """
    <ul><li>
      <a href="/competition/2627/overview/grant-1">UK Quantum Grant</a>
      Open now Opened: 1 December 2026 Closes: 3 February 2099
    </li></ul>
    """

    src_agg = SourceConfig(
        id="agg_source",
        name="Aggregator",
        category="hackathons",
        url="https://aggregator.example.com/",
        authority_level="aggregator",
    )
    src_hi = SourceConfig(
        id="hackindia",
        name="HackIndia",
        category="hackathons",
        url="https://hackindia.org/",
        authority_level="official_organiser",
    )
    src_ukri = SourceConfig(
        id="ukri_innovate_uk",
        name="UKRI",
        category="grants",
        url="https://apply-for-innovation-funding.service.gov.uk/competition/search",
        authority_level="official_government",
    )

    def _get_sources(context, category=None, fetchable_only=True):
        if category == "grants":
            return [src_ukri]
        return [src_agg, src_hi]

    registry = MagicMock(spec=SourceRegistry)
    registry.get_sources_for_request.side_effect = _get_sources

    async def _fake_fetch(url: str) -> FetchedPage:
        if "aggregator" in url:
            return FetchedPage(url=url, text="hackathon AgentVerse 26 2099", raw_html=agg_html)
        if "hackindia" in url:
            return FetchedPage(url=url, text="hackathon AgentVerse 26 2099", raw_html=hackindia_html)
        return FetchedPage(url=url, text="grant UK Quantum Grant 2099", raw_html=ukri_html)

    fetcher = MagicMock()
    fetcher.fetch = AsyncMock(side_effect=_fake_fetch)

    orchestrator = ResearchOrchestrator(
        settings=settings,
        source_registry=registry,
        fetcher=fetcher,
    )

    ctx_user1 = RequestContext(user_id=1001, category="hackathons")
    ctx_user2 = RequestContext(user_id=2002, category="grants")

    res1, res2 = await asyncio.gather(
        orchestrator.execute_research(ctx_user1),
        orchestrator.execute_research(ctx_user2),
    )

    assert len(res1.opportunities) == 1
    assert res1.opportunities[0].title == "AgentVerse 26"
    assert res1.opportunities[0].url == "https://hackindia.org/2099/agentverse-26"

    assert len(res2.opportunities) == 1
    assert res2.opportunities[0].title == "UK Quantum Grant"
    assert res2.opportunities[0].category == "grants"
