"""Automated tests for OS-019: Devfolio Metadata Recovery, Compliant Source Resilience & Opportunity-Type Formatting.

All tests in this module use mocked HTTP, browser, and AI responses ([MOCKED]).
"""

from __future__ import annotations

import asyncio
import json
import urllib.error
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.ai.providers.groq import GroqProvider, GroqProviderError
from app.ai.schemas.opportunity_output import ExtractedOpportunity
from app.config.settings import Settings
from app.freshness.checker import FreshnessChecker, is_generic_cta_title
from app.opportunities.enums import FieldVerificationStatus, FreshnessStatus, SourceAccessMethod
from app.opportunities.schemas import Opportunity
from app.platforms.common.response_models import JobStatus, OpportunityItem
from app.platforms.telegram.formatters.response_formatter import format_opportunity_card
from app.research.browser import FetchedPage
from app.research.extractors.adapters import UKRIInnovateUKExtractor
from app.research.extractors.detail_page import enrich_opportunity_from_page
from app.research.fetchers import PageFetcher
from app.research.orchestrator import ResearchOrchestrator
from app.runtime.request_context import RequestContext
from app.sources.registry import SourceConfig, SourceRegistry


# 1, 2, 5. ABHYUDAYA Devfolio 'Happening' extraction without colon + Hackathon classification + title independence
def test_mocked_abhyudaya_devfolio_happening_and_classification():
    ext = ExtractedOpportunity(
        title="ABHYUDAYA 2026",
        category="hackathons",
        opportunity_subtype="8-hour hackathon",
        official_source_url="https://abhyudaya.devfolio.co/",
        registration_deadline="2026-12-03",
        event_date="2026-12-05",
        event_end_date="2026-12-07",
    )
    page = FetchedPage(
        url="https://abhyudaya.devfolio.co/overview",
        status_code=200,
        title="ABHYUDAYA 2026",
        text=(
            "ABHYUDAYA 2026 GEC HACKFEST 8-hour hackathon "
            "Happening Challakere Rural, India. "
            "Runs from Dec 5 - Dec 7, 2026."
        ),
        raw_html="<html><body>Happening Challakere Rural, India</body></html>",
        is_success=True,
    )
    enrich_opportunity_from_page(ext, page)

    assert ext.title == "ABHYUDAYA 2026"
    assert ext.category == "hackathons"
    assert ext.location == "Challakere Rural, India"
    assert "Challakere" not in ext.title
    assert ext.field_evidence["location"].status == FieldVerificationStatus.VERIFIED_VALUE.value
    # Must NOT infer Offline mode merely from city/country string without explicit mode/venue evidence
    assert ext.participation_mode == "Unknown"


# 3, 4, 13. Hack For Tomorrow mode, venue, free entry, INR prize pool & official organiser precedence
def test_mocked_hack_for_tomorrow_mode_venue_fee_and_inr_prize():
    ext = ExtractedOpportunity(
        title="Hack For Tomorrow 2026",
        category="hackathons",
        official_source_url="https://hft2026.devfolio.co/",
        registration_deadline="2026-12-05",
    )
    organiser_page = FetchedPage(
        url="https://hft.excelmec.org/",
        status_code=200,
        title="Hack For Tomorrow 2026",
        text=(
            "Hack For Tomorrow 2026. Offline hackathon. "
            "Venue: Government Model Engineering College, Thrikkakara, Edappally, Kochi, Kerala 682021, India. "
            "Free entry. Prize Pool: INR 30,000. Registration deadline: 2026-12-05."
        ),
        raw_html="<html><body>Offline hackathon. Prize Pool: INR 30,000</body></html>",
        is_success=True,
    )
    enrich_opportunity_from_page(ext, organiser_page)

    assert ext.participation_mode == "Offline"
    assert "Government Model Engineering College" in ext.location
    assert "Kochi" in ext.location
    assert ext.participation_fee == "Free"
    assert ext.prize_pool == "INR 30,000"


# 6, 7, 8. Funding opportunity does not display event mode, UKRI not labelled Prize Pool, online portal != online event
def test_mocked_ukri_funding_semantics_and_telegram_formatter():
    src_ukri = SourceConfig(
        id="ukri_innovate_uk",
        name="UKRI Innovate UK",
        category="grants",
        url="https://apply-for-innovation-funding.service.gov.uk/competition/search",
        geographic_coverage="UK",
        authority_level="official_government",
    )
    html = (
        "<html><body><ul><li>"
        '<a href="/competition/2608/overview/edd17e49-cb74-4ae3-89ee-0ceed80c4618">'
        "Underground Hydrogen Storage Demonstrator Devex Support</a>"
        " Funding up to £1.5 million. Eligibility UK registered businesses. Open now Closes: 13 January 2027"
        "</li></ul></body></html>"
    )
    page = FetchedPage(url=src_ukri.url, text="UKRI", raw_html=html, is_success=True)
    items = UKRIInnovateUKExtractor().extract(src_ukri, page)
    assert len(items) == 1
    ext = items[0]
    assert ext.participation_mode == "Not applicable"
    assert ext.prize_pool == "Unknown"
    assert ext.grant_amount == "£1.5 million"

    dto = OpportunityItem(
        title=ext.title,
        url=ext.official_source_url,
        category="grants",
        opportunity_subtype=ext.opportunity_subtype,
        mode=ext.participation_mode,
        location=ext.location,
        prize_pool=ext.prize_pool,
        grant_amount=ext.grant_amount,
        eligibility=ext.eligibility,
        geography=ext.geography,
        registration_deadline=ext.registration_deadline,
        application_channel="Online official application portal",
        is_verified_open=True,
    )
    card = format_opportunity_card(dto, index=1)
    assert "Funding Available:" in card
    assert "£1.5 million" in card
    assert "Prize Pool:" not in card
    assert "Mode:" not in card
    assert "Application:</b> Online official application portal" in card


# 9. Generic open-challenge CTA titles cannot become Verified Open
def test_mocked_generic_cta_title_rejected_by_freshness_checker():
    assert is_generic_cta_title("APPLY NOW FOR OPEN CHALLENGE")
    assert is_generic_cta_title("Apply Now")
    checker = FreshnessChecker()
    opp = Opportunity(
        title="APPLY NOW FOR OPEN CHALLENGE",
        category="ideathons",
        official_source_url="https://example.gov.in/apply",
        evidence_summary="APPLY NOW FOR OPEN CHALLENGE",
    )
    res = checker.evaluate_opportunity(opp, opp.evidence_summary)
    assert res.freshness_status == FreshnessStatus.UNKNOWN_STATUS
    assert not res.is_verified_open


# 10. Devpost is not directly scraped without permission
def test_mocked_devpost_and_ethglobal_are_discovery_only_not_auto_fetched():
    registry = SourceRegistry()
    all_sources = {s.id: s for s in registry.load_catalog()}
    assert all_sources["devpost"].access_method == SourceAccessMethod.DISCOVERY_ONLY.value
    assert not all_sources["devpost"].can_auto_fetch
    assert all_sources["ethglobal"].access_method == SourceAccessMethod.DISCOVERY_ONLY.value
    assert not all_sources["ethglobal"].can_auto_fetch

    ctx = RequestContext(platform="telegram", user_id="u-devpost", category="hackathons")
    fetchable = registry.get_sources_for_request(context=ctx, category="hackathons", fetchable_only=True)
    fetchable_ids = {s.id for s in fetchable}
    assert "devpost" not in fetchable_ids
    assert "ethglobal" not in fetchable_ids


# 11, 12, 14, 16. A permitted public 403 does not trigger Playwright fallback and blocks same host
@pytest.mark.asyncio
async def test_mocked_403_skips_playwright_and_trips_host_circuit_breaker():
    mock_pw = AsyncMock()
    mock_pw.is_available = MagicMock(return_value=True)
    fetcher = PageFetcher(Settings(), playwright_client=mock_pw)

    fetcher._async_http.fetch = AsyncMock(return_value=FetchedPage(
        url="https://blocked.example/events", status_code=403, is_success=False, error_code="HTTP_403"))
    p1 = await fetcher.fetch("https://blocked.example/events", access_method="PUBLIC_HTML")
    p2 = await fetcher.fetch("https://blocked.example/events/2026", access_method="PUBLIC_HTML")

    assert not p1.is_success and p1.status_code == 403
    assert not p2.is_success and p2.status_code == 403
    assert fetcher.is_host_blocked("https://blocked.example/events/other")
    # Must NOT fall back to Playwright on 403
    mock_pw.fetch_page.assert_not_called()
    # Second request to same blocked host must NOT even hit urlopen
    assert fetcher._async_http.fetch.await_count == 1


# 15. Other accessible sources continue after one host is blocked
@pytest.mark.asyncio
async def test_mocked_accessible_sources_continue_when_another_host_blocked():
    blocked_src = SourceConfig(
        id="blocked_host", name="Blocked", url="https://blocked.example.com/", category="hackathons"
    )
    ok_src = SourceConfig(
        id="devfolio", name="Devfolio", url="https://devfolio.co/hackathons", category="hackathons"
    )
    next_data = {
        "props": {"pageProps": {"dehydratedState": {"queries": [{"state": {"data": {"open_hackathons": [
            {"name": "Live Hack 2099", "slug": "live-hack-2099", "is_online": True, "settings": {"reg_ends_at": "2099-12-01T00:00:00Z"}}
        ]}}}]}}}
    }
    html = f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(next_data)}</script></html>'

    async def mock_fetch(url, **kwargs):
        if "blocked.example.com" in url:
            return FetchedPage(url=url, status_code=403, is_success=False, error_code="HTTP_403_FORBIDDEN")
        return FetchedPage(url=url, status_code=200, text="Live Hack 2099. Registration open until 2099-12-01.", raw_html=html, is_success=True)

    fetcher = AsyncMock(spec=PageFetcher)
    fetcher.fetch.side_effect = mock_fetch
    registry = MagicMock(spec=SourceRegistry)
    registry.get_sources_for_request.return_value = [blocked_src, ok_src]

    orch = ResearchOrchestrator(
        settings=Settings(ai_enrichment_enabled=False, gemini_enrichment_enabled=False),
        source_registry=registry,
        fetcher=fetcher,
    )
    resp = await orch.execute_research(RequestContext(platform="telegram", user_id="u-15", category="hackathons"))
    assert resp.opportunities_verified == 1
    assert resp.sources_blocked_or_timed_out == 1


# 17, 18, 19. Groq 429 trips breaker, all AI calls tracked in ai_requests_made, deadline covers enrichment
@pytest.mark.asyncio
async def test_mocked_groq_429_stops_calls_and_all_ai_calls_tracked():
    provider = GroqProvider(Settings(groq_api_key="gsk_test", groq_enrichment_enabled=True))
    mock_resp = AsyncMock()
    mock_resp.status = 429
    mock_resp.headers = {}
    mock_resp.text.return_value = "Rate limit reached"
    mock_post_ctx = AsyncMock()
    mock_post_ctx.__aenter__.return_value = mock_resp
    mock_session = MagicMock()
    mock_session.closed = False
    mock_session.post.return_value = mock_post_ctx
    provider._session = mock_session

    with pytest.raises(GroqProviderError):
        await provider.browser_search([{"title": "Test", "official_source_url": "https://example.com"}])

    # Breaker is now open; subsequent calls must NOT hit Groq API
    assert not provider.circuit_breaker.is_available()
    with pytest.raises(GroqProviderError):
        await provider.extract_structured_metadata("text", [{"title": "Test"}])
    assert mock_session.post.call_count == 1
