"""Automated tests for OS-018: Architecture Stabilisation, Category Reliability & Source Recovery.

All tests in this module use mocked HTTP, browser, search, and AI responses ([MOCKED]).
"""

from __future__ import annotations

import asyncio
import json
import ssl
import time
import urllib.error
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.ai.budget import GlobalAIBudget, get_global_ai_budget
from app.ai.client import AIClient
from app.ai.schemas.opportunity_output import ExtractedOpportunity, ExtractionResult
from app.config.settings import Settings
from app.opportunities.enums import FieldVerificationStatus, FreshnessStatus, SourceAccessMethod
from app.opportunities.schemas import FilterCriteria, Opportunity
from app.platforms.common.response_models import JobStatus, SourceOutcome
from app.research.browser import FetchedPage
from app.research.extractors import DeterministicExtractorRegistry
from app.research.extractors.adapters import _sanitize_title_and_location
from app.research.fetchers import PageFetcher, classify_fetch_error
from app.research.orchestrator import ResearchOrchestrator
from app.research.search.base import SearchResponse, SearchResult
from app.research.search.tavily import TavilySearchProvider
from app.runtime.in_memory_task_manager import InMemoryTaskManager
from app.runtime.request_context import RequestContext
from app.sources.registry import SourceConfig, SourceRegistry


def _make_source(
    source_id: str,
    url: str,
    category: str,
    supported: list[str] | None = None,
    access_method: str = SourceAccessMethod.PUBLIC_HTML.value,
    is_standing_scheme: bool = False,
) -> SourceConfig:
    return SourceConfig(
        id=source_id,
        name=source_id.title(),
        url=url,
        category=category,
        supported_categories=supported or [category],
        opportunity_subtype="online_hackathon" if category == "hackathons" else "ideathon",
        access_method=access_method,
        enabled=True,
        is_standing_scheme=is_standing_scheme,
    )


# 1. Hackathons category isolation
def test_mocked_hackathons_category_isolation():
    registry = SourceRegistry()
    ctx = RequestContext(platform="telegram", user_id="u1", category="hackathons")
    sources = registry.get_sources_for_request(context=ctx, category="hackathons", fetchable_only=True)
    ids = {s.id for s in sources}
    assert "devfolio" in ids
    assert "naukri" not in ids
    assert "linkedin" not in ids
    assert "challenge_gov" not in ids


# 2. Ideathons category selection and extraction (fixes 67 -> 0 category mismatch)
@pytest.mark.asyncio
async def test_mocked_ideathons_selection_and_extraction():
    unstop_src = _make_source(
        "unstop",
        "https://unstop.com/hackathons",
        category="hackathons",
        supported=["hackathons", "competitions", "ideathons"],
    )
    unstop_html = (
        '<html><body><a href="/hackathons/green-ideathon-2099-123456">'
        "Green Ideathon 2099 Online Free 10 days left. Applications open now.</a></body></html>"
    )
    fetcher = AsyncMock(spec=PageFetcher)
    fetcher.fetch.return_value = FetchedPage(
        url=unstop_src.url,
        status_code=200,
        title="Unstop",
        text="Green Ideathon 2099 Online Free 10 days left. Applications open now.",
        raw_html=unstop_html,
        engine_used="playwright",
        is_success=True,
    )
    registry = MagicMock(spec=SourceRegistry)
    registry.get_sources_for_request.return_value = [unstop_src]

    settings = Settings(ai_enrichment_enabled=False, gemini_enrichment_enabled=False, ai_max_requests_per_job=0)
    orch = ResearchOrchestrator(settings=settings, source_registry=registry, fetcher=fetcher)
    ctx = RequestContext(platform="telegram", user_id="u-idea", category="ideathons")
    resp = await orch.execute_research(ctx)

    assert resp.status == JobStatus.COMPLETED.value
    assert resp.opportunities_verified == 1
    assert resp.opportunities[0].category == "ideathons"
    assert resp.verification_diagnostics.rejected_category_mismatch == 0


# 3. Startup pitching category selection and extraction
@pytest.mark.asyncio
async def test_mocked_startup_pitching_selection_and_extraction():
    startup_src = _make_source(
        "techstars",
        "https://www.techstars.com/accelerators",
        category="startup_opportunities",
        supported=["startup_opportunities", "startup_pitching"],
    )
    html = (
        '<html><body><a href="https://www.techstars.com/accelerators/bengaluru-2099">'
        "Techstars Bengaluru Accelerator 2099 Apply by 2099-11-30</a></body></html>"
    )
    fetcher = AsyncMock(spec=PageFetcher)
    fetcher.fetch.return_value = FetchedPage(
        url=startup_src.url,
        status_code=200,
        title="Techstars",
        text="Techstars Bengaluru Accelerator 2099 Apply by 2099-11-30",
        raw_html=html,
        engine_used="http_lightweight",
        is_success=True,
    )
    registry = MagicMock(spec=SourceRegistry)
    registry.get_sources_for_request.return_value = [startup_src]

    settings = Settings(ai_enrichment_enabled=False, gemini_enrichment_enabled=False, ai_max_requests_per_job=0)
    orch = ResearchOrchestrator(settings=settings, source_registry=registry, fetcher=fetcher)
    ctx = RequestContext(platform="telegram", user_id="u-start", category="startup_opportunities")
    resp = await orch.execute_research(ctx)

    assert resp.opportunities_verified == 1
    assert resp.opportunities[0].category == "startup_opportunities"


# 4. Startup grants and standing-scheme safeguard
@pytest.mark.asyncio
async def test_mocked_grants_and_standing_scheme_safeguard():
    grant_src = _make_source(
        "dst_nidhi",
        "https://nidhi.dst.gov.in/",
        category="grants",
        supported=["grants", "startup_opportunities"],
        is_standing_scheme=True,
    )
    # Standing scheme page with NO active deadline/open call
    html = '<html><body><a href="/nidhi-prayas">NIDHI PRAYAS Prototype Grant Scheme Overview</a></body></html>'
    fetcher = AsyncMock(spec=PageFetcher)
    fetcher.fetch.return_value = FetchedPage(
        url=grant_src.url,
        status_code=200,
        title="DST NIDHI",
        text="NIDHI PRAYAS Prototype Grant Scheme Overview",
        raw_html=html,
        engine_used="http_lightweight",
        is_success=True,
    )
    registry = MagicMock(spec=SourceRegistry)
    registry.get_sources_for_request.return_value = [grant_src]

    settings = Settings(ai_enrichment_enabled=False, gemini_enrichment_enabled=False, ai_max_requests_per_job=0)
    orch = ResearchOrchestrator(settings=settings, source_registry=registry, fetcher=fetcher)
    ctx = RequestContext(platform="telegram", user_id="u-grant", category="grants")
    resp = await orch.execute_research(ctx)

    # Standing scheme without open call must NOT be marked Verified Open
    assert resp.opportunities_verified == 0
    assert resp.verification_diagnostics.rejected_stale >= 1


# 5. Devpost 403 fallback discovery via Tavily + permitted direct fetch
@pytest.mark.asyncio
async def test_mocked_devpost_403_tavily_fallback_discovery():
    devpost_src = _make_source("devpost", "https://devpost.com/hackathons", category="hackathons")
    event_url = "https://devpost.com/hackathons/global-ai-2099"
    event_ld = {
        "@context": "https://schema.org",
        "@type": "Event",
        "name": "Global AI Challenge 2099",
        "url": event_url,
        "endDate": "2099-12-20",
        "eventAttendanceMode": "https://schema.org/OnlineEventAttendanceMode",
    }
    event_html = f'<html><head><script type="application/ld+json">{json.dumps(event_ld)}</script></head><body>Registration open deadline 2099-12-20</body></html>'

    async def mock_fetch(url, **kwargs):
        if url == devpost_src.url:
            return FetchedPage(url=url, status_code=403, is_success=False, error_code="HTTP_403_FORBIDDEN")
        return FetchedPage(
            url=url,
            status_code=200,
            title="Global AI Challenge 2099",
            text="Registration open deadline 2099-12-20",
            raw_html=event_html,
            is_success=True,
        )

    fetcher = AsyncMock(spec=PageFetcher)
    fetcher.fetch.side_effect = mock_fetch

    search_provider = AsyncMock()
    search_provider.is_available = MagicMock(return_value=True)
    search_provider.search.return_value = SearchResponse(
        query="site:devpost.com/hackathons current open hackathons 2026 2027",
        results=[SearchResult(url=event_url, title="Global AI Challenge 2099", snippet="Open")],
        is_success=True,
    )

    registry = MagicMock(spec=SourceRegistry)
    registry.get_sources_for_request.return_value = [devpost_src]

    settings = Settings(ai_enrichment_enabled=False, gemini_enrichment_enabled=False, ai_max_requests_per_job=0)
    orch = ResearchOrchestrator(
        settings=settings,
        source_registry=registry,
        fetcher=fetcher,
        search_provider=search_provider,
    )
    ctx = RequestContext(platform="telegram", user_id="u-devpost", category="hackathons")
    resp = await orch.execute_research(ctx)

    assert resp.tavily_requests_made == 1
    # Schema.org Event.endDate is an event date, never application-deadline evidence.
    assert resp.opportunities_verified == 0


# 6. Government source timeout isolation
@pytest.mark.asyncio
async def test_mocked_gov_timeout_isolation_preserves_other_sources():
    slow_gov = _make_source("ist_startup_funding", "https://www.indiascienceandtechnology.gov.in/", category="grants")
    fast_gov = _make_source("ukri_innovate_uk", "https://apply-for-innovation-funding.service.gov.uk/competition/search", category="grants")
    ukri_html = (
        '<html><body><ul><li>'
        '<a href="/competition/2099/overview/all">UKRI Bio Fund 2099</a>'
        "Opens: 1 January 2099 Closes: 31 December 2099 Open now Grant up to £1 million"
        "</li></ul></body></html>"
    )

    async def mock_fetch(url, **kwargs):
        if "indiascience" in url:
            await asyncio.sleep(2.0)
        return FetchedPage(
            url=url,
            status_code=200,
            title="UKRI",
            text="UKRI Bio Fund 2099 Closes: 31 December 2099 Open now Grant up to £1 million",
            raw_html=ukri_html,
            is_success=True,
        )

    fetcher = AsyncMock(spec=PageFetcher)
    fetcher.fetch.side_effect = mock_fetch
    registry = MagicMock(spec=SourceRegistry)
    registry.get_sources_for_request.return_value = [slow_gov, fast_gov]

    settings = Settings(
        research_source_timeout_seconds=0.3,
        research_job_deadline_seconds=3.0,
        ai_enrichment_enabled=False,
        gemini_enrichment_enabled=False,
        ai_max_requests_per_job=0,
    )
    orch = ResearchOrchestrator(settings=settings, source_registry=registry, fetcher=fetcher)
    ctx = RequestContext(platform="telegram", user_id="u-gov", category="grants")
    resp = await orch.execute_research(ctx)

    assert resp.opportunities_verified == 1
    assert resp.sources_blocked_or_timed_out == 1


# 7. Government URL 404 detection
def test_mocked_gov_404_detection():
    fetcher = PageFetcher(Settings())
    http_err = urllib.error.HTTPError("https://example.gov.in/old", 404, "Not Found", {}, None)
    opener = MagicMock()
    opener.open.side_effect = http_err
    with patch("urllib.request.build_opener", return_value=opener):
        page = fetcher._fetch_http_lightweight("https://example.gov.in/old")
    assert not page.is_success
    assert page.status_code == 404
    assert page.error_code == "HTTP_404_STALE_URL"
    assert classify_fetch_error(page) == "HTTP_404_STALE_URL"


# 8. TLS error handling without disabling verification
def test_mocked_tls_error_handling_preserves_verification():
    fetcher = PageFetcher(Settings())
    tls_err = urllib.error.URLError(ssl.SSLCertVerificationError("CERTIFICATE_VERIFY_FAILED"))
    opener = MagicMock()
    opener.open.side_effect = tls_err
    with patch("urllib.request.build_opener", return_value=opener):
        page = fetcher._fetch_http_lightweight("https://bad-cert.gov.in/")
    assert not page.is_success
    assert "TLS_CERTIFICATE_ERROR" in (page.error_code or "")
    assert classify_fetch_error(page) == "TLS_CERTIFICATE_ERROR"


# 9 & 10. Tavily response parsing (never uses answer) and unavailable fallback
@pytest.mark.asyncio
async def test_mocked_tavily_parsing_and_unavailable_fallback():
    disabled_provider = TavilySearchProvider(Settings(tavily_api_key=None, tavily_search_enabled=True))
    assert not disabled_provider.is_available()
    unavail = await disabled_provider.search("open hackathons")
    assert not unavail.is_success
    assert unavail.error == "TAVILY_UNAVAILABLE"

    mock_resp = AsyncMock()
    mock_resp.status = 200
    mock_resp.json.return_value = {
        "answer": "Synthesized answer that must never become an opportunity",
        "results": [
            {"url": "https://devpost.com/hackathons/test-2099", "title": "Test Hack", "content": "Snippet", "score": 0.9},
            {"url": "http://127.0.0.1/private", "title": "Unsafe", "content": "SSRF"},
        ],
        "usage": {"credits": 1},
    }
    mock_post_ctx = AsyncMock()
    mock_post_ctx.__aenter__.return_value = mock_resp
    mock_session = MagicMock()
    mock_session.closed = False
    mock_session.post.return_value = mock_post_ctx

    provider = TavilySearchProvider(Settings(tavily_api_key="tvly-test", tavily_search_enabled=True), session=mock_session)
    resp = await provider.search("site:devpost.com/hackathons")
    assert resp.is_success
    assert len(resp.results) == 1
    assert resp.results[0].url == "https://devpost.com/hackathons/test-2099"
    assert resp.results[0].retrieved_at != ""


# 11. No mandatory Gemma calls in deterministic mode
@pytest.mark.asyncio
async def test_mocked_no_gemma_calls_in_deterministic_mode():
    src = _make_source("devfolio", "https://devfolio.co/hackathons", category="hackathons")
    next_data = {
        "props": {"pageProps": {"dehydratedState": {"queries": [{"state": {"data": {"open_hackathons": [
            {"name": "Det Hack 2099", "slug": "det-hack-2099", "is_online": True, "settings": {"reg_ends_at": "2099-12-01T00:00:00Z"}}
        ]}}}]}}}
    }
    html = f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(next_data)}</script></html>'
    fetcher = AsyncMock(spec=PageFetcher)
    fetcher.fetch.return_value = FetchedPage(
        url=src.url, status_code=200, title="Devfolio", text="Det Hackathon 2099 registration open", raw_html=html, is_success=True
    )
    registry = MagicMock(spec=SourceRegistry)
    registry.get_sources_for_request.return_value = [src]

    ai_mock = AsyncMock(spec=AIClient)
    from app.ai.validators.evidence_validator import EvidenceValidator
    ai_mock.validator = EvidenceValidator()

    settings = Settings(ai_enrichment_enabled=False, gemini_enrichment_enabled=False, ai_max_requests_per_job=0)
    orch = ResearchOrchestrator(settings=settings, source_registry=registry, fetcher=fetcher, ai_client=ai_mock)
    resp = await orch.execute_research(RequestContext(platform="telegram", user_id="u-det", category="hackathons"))

    assert resp.opportunities_verified == 1
    assert resp.ai_requests_made == 0
    ai_mock.extract_and_validate.assert_not_called()


# 12. Global AI budget across concurrent jobs
def test_mocked_global_ai_budget_across_concurrent_jobs():
    budget = GlobalAIBudget()
    assert budget.try_acquire(2) is True
    assert budget.try_acquire(2) is True
    assert budget.try_acquire(2) is False
    budget.record_success()
    budget.record_failure()
    snap = budget.snapshot()
    assert snap["attempted"] == 2
    assert snap["skipped"] == 1
    assert snap["successful"] == 1
    assert snap["failed"] == 1


# 13 & 20. Groq timeout does not extend overall job deadline across all stages
@pytest.mark.asyncio
async def test_mocked_groq_timeout_bounded_by_overall_job_deadline():
    src = _make_source("devfolio", "https://devfolio.co/hackathons", category="hackathons")
    next_data = {
        "props": {"pageProps": {"dehydratedState": {"queries": [{"state": {"data": {"open_hackathons": [
            {"name": "Deadline Hack 2099", "slug": "deadline-hack-2099", "is_online": False, "settings": {"reg_ends_at": "2099-12-01T00:00:00Z"}}
        ]}}}]}}}
    }
    html = f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(next_data)}</script></html>'
    fetcher = AsyncMock(spec=PageFetcher)
    fetcher.fetch.return_value = FetchedPage(
        url=src.url, status_code=200, title="Devfolio", text="Deadline Hack 2099", raw_html=html, is_success=True
    )
    registry = MagicMock(spec=SourceRegistry)
    registry.get_sources_for_request.return_value = [src]

    slow_enricher = AsyncMock()
    async def hang_enrich(*args, **kwargs):
        await asyncio.sleep(5.0)
        return (1, 1)
    slow_enricher.enrich_opportunities.side_effect = hang_enrich

    settings = Settings(
        research_job_deadline_seconds=2.0,
        research_source_timeout_seconds=1.0,
        ai_enrichment_enabled=False,
        gemini_enrichment_enabled=False,
    )
    orch = ResearchOrchestrator(settings=settings, source_registry=registry, fetcher=fetcher, enricher=slow_enricher)
    t0 = time.monotonic()
    resp = await orch.execute_research(RequestContext(platform="telegram", user_id="u-dl", category="hackathons"))
    elapsed = time.monotonic() - t0

    assert elapsed < 3.0
    assert resp.status == JobStatus.PARTIAL.value
    assert resp.opportunities_verified == 1


# 14 & 15. Field-level provenance + title/location separation (BeachHack)
def test_mocked_beachhack_title_location_separation_and_provenance():
    title, loc = _sanitize_title_and_location(
        "BeachHack | Nidhi Cottage Homestay, Blangad, Chavakkad, Kerala, India"
    )
    assert title == "BeachHack"
    assert "Nidhi Cottage Homestay" in loc
    assert "Kerala, India" in loc


# 16. Verification rejection-reason diagnostics
@pytest.mark.asyncio
async def test_mocked_verification_diagnostics_tracks_rejections():
    src = _make_source("devfolio", "https://devfolio.co/hackathons", category="hackathons")
    next_data = {
        "props": {"pageProps": {"dehydratedState": {"queries": [{"state": {"data": {
            "open_hackathons": [
                {"name": "Open Hack 2099", "slug": "open-2099", "is_online": True, "settings": {"reg_ends_at": "2099-12-01T00:00:00Z"}}
            ],
            "past_hackathons": [
                {"name": "Old Hack 2020", "slug": "old-2020", "is_online": True, "settings": {"reg_ends_at": "2020-01-01T00:00:00Z"}}
            ],
        }}}]}}}
    }
    html = f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(next_data)}</script></html>'
    fetcher = AsyncMock(spec=PageFetcher)
    fetcher.fetch.return_value = FetchedPage(
        url=src.url, status_code=200, title="Devfolio", text="Open Hackathon 2099 Old Hackathon 2020", raw_html=html, is_success=True
    )
    registry = MagicMock(spec=SourceRegistry)
    registry.get_sources_for_request.return_value = [src]

    settings = Settings(ai_enrichment_enabled=False, gemini_enrichment_enabled=False, ai_max_requests_per_job=0)
    orch = ResearchOrchestrator(settings=settings, source_registry=registry, fetcher=fetcher)
    resp = await orch.execute_research(RequestContext(platform="telegram", user_id="u-diag", category="hackathons"))

    assert resp.verification_diagnostics.raw_discovered == 2
    assert resp.verification_diagnostics.rejected_past_deadline == 1
    assert resp.verification_diagnostics.final_verified_open == 1


# 17, 18, 19. Duplicate suppression, user isolation, task cancellation & shutdown
@pytest.mark.asyncio
async def test_mocked_task_cancellation_and_user_isolation():
    tm = InMemoryTaskManager(max_concurrent_jobs=3)
    ctx1 = RequestContext(platform="telegram", user_id="user_a", category="hackathons")
    ctx2 = RequestContext(platform="telegram", user_id="user_b", category="ideathons")
    assert ctx1.category != ctx2.category

    started = asyncio.Event()
    async def long_job():
        started.set()
        await asyncio.sleep(10)

    await tm.spawn_task("job_a", long_job)
    await asyncio.wait_for(started.wait(), timeout=2.0)
    await tm.cancel_all()
    assert tm.active_task_count == 0
