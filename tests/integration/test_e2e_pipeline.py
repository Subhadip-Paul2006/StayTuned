"""End-to-end integration tests for Opportunity Scout research pipeline (OS-007)."""

from __future__ import annotations

import asyncio
from pathlib import Path
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.ai.client import AIClient
from app.ai.schemas.opportunity_output import ExtractedOpportunity, ExtractionResult
from app.config.settings import Settings
from app.opportunities.enums import FreshnessStatus
from app.platforms.common.request_context import RequestContext
from app.platforms.telegram.formatters.response_formatter import format_research_response
from app.research.browser import FetchedPage
from app.research.fetchers import PageFetcher
from app.research.orchestrator import ResearchOrchestrator
from app.services.research_service import ResearchService

FIXTURES_DIR = Path(__file__).resolve().parent.parent / "fixtures"


def load_fixture(filename: str) -> str:
    path = FIXTURES_DIR / filename
    return path.read_text(encoding="utf-8")


@pytest.fixture
def mock_open_page():
    content = load_fixture("hackathon_open.html")
    return FetchedPage(
        url="https://example.com/hackathon-open",
        status_code=200,
        title="Global AI Innovation Hackathon 2027",
        text=content,
        links=["https://example.com/register"],
        engine_used="mock",
        is_success=True,
    )


@pytest.fixture
def mock_closed_page():
    content = load_fixture("hackathon_closed.html")
    return FetchedPage(
        url="https://example.com/hackathon-closed",
        status_code=200,
        title="Spring Hack 2023",
        text=content,
        links=[],
        engine_used="mock",
        is_success=True,
    )


@pytest.mark.asyncio
async def test_e2e_successful_research_pipeline(mock_open_page):
    """Verify complete pipeline from RequestContext -> ResearchService -> Formatted Telegram output."""
    settings = Settings(
        app_env="test",
        gemini_api_key="test-key",
        telegram_bot_token="test-token",
        ai_enabled=True,
    )

    # Mock fetcher
    mock_page_fetcher = AsyncMock(spec=PageFetcher)
    mock_page_fetcher.fetch.return_value = mock_open_page

    # Mock AI client
    mock_ai = AsyncMock(spec=AIClient)
    mock_ai.extract_and_validate.return_value = ExtractionResult(
        opportunities=[
            ExtractedOpportunity(
                title="Global AI Innovation Hackathon 2027",
                category="hackathons",
                participation_mode="Online",
                participation_fee="Free",
                ppo_or_internship="Yes",
                eligibility="Open to all",
                location="Global",
                prize_pool="$50,000 USD",
                registration_deadline="2027-12-31",
                official_source_url="https://example.com/register",
                evidence_snippet="Global AI Innovation Hackathon 2027. Registration open! Apply today to participate.",
            )
        ],
        reasoning_summary="Valid open hackathon discovered.",
    )

    orchestrator = ResearchOrchestrator(
        settings=settings,
        fetcher=mock_page_fetcher,
        ai_client=mock_ai,
    )
    service = ResearchService(settings=settings, orchestrator=orchestrator)

    ctx = RequestContext(
        platform="telegram",
        user_id="user_123",
        chat_id="chat_456",
        category="hackathons",
    )

    response = await service.execute_research(ctx)

    assert response.is_success is True
    assert response.total_count == 1
    item = response.opportunities[0]
    assert item.title == "Global AI Innovation Hackathon 2027"
    assert item.is_verified_open is True
    assert item.registration_deadline == "2027-12-31"

    # Verify Telegram formatting
    formatted = format_research_response(response, page=1)
    assert "Global AI Innovation Hackathon 2027" in formatted
    assert "Verified Open" in formatted
    assert len(formatted) <= 4096


@pytest.mark.asyncio
async def test_e2e_closed_opportunity_filtered_out(mock_closed_page):
    """Verify that an expired event with past deadline is correctly identified as not open."""
    settings = Settings(app_env="test", gemini_api_key="test-key")

    mock_page_fetcher = AsyncMock(spec=PageFetcher)
    mock_page_fetcher.fetch.return_value = mock_closed_page

    mock_ai = AsyncMock(spec=AIClient)
    mock_ai.extract_and_validate.return_value = ExtractionResult(
        opportunities=[
            ExtractedOpportunity(
                title="Spring Hack 2023",
                category="hackathons",
                registration_deadline="2023-04-01",
                evidence_snippet="Registration closed. This event concluded on 2023-04-15.",
            )
        ],
        reasoning_summary="Closed event.",
    )

    orchestrator = ResearchOrchestrator(settings=settings, fetcher=mock_page_fetcher, ai_client=mock_ai)
    service = ResearchService(settings=settings, orchestrator=orchestrator)

    # With verified_only=True (default), closed event must be excluded
    ctx = RequestContext(platform="telegram", user_id="u1", chat_id="c1", category="hackathons")
    response = await service.execute_research(ctx)

    assert response.is_success is True
    assert response.total_count == 0


@pytest.mark.asyncio
async def test_e2e_source_failure_isolation(mock_open_page):
    """Verify that if one source fails, other sources continue and succeed."""
    settings = Settings(app_env="test", gemini_api_key="test-key")

    mock_page_fetcher = AsyncMock(spec=PageFetcher)

    async def side_effect(url: str):
        if "bad-source" in url:
            return FetchedPage(url=url, is_success=False, error_code="HTTP_500")
        return mock_open_page

    mock_page_fetcher.fetch.side_effect = side_effect

    mock_ai = AsyncMock(spec=AIClient)
    mock_ai.extract_and_validate.return_value = ExtractionResult(
        opportunities=[
            ExtractedOpportunity(
                title="Global AI Innovation Hackathon 2027",
                category="hackathons",
                registration_deadline="2027-12-31",
                evidence_snippet="Global AI Innovation Hackathon 2027. Registration open! Apply today.",
            )
        ]
    )

    orchestrator = ResearchOrchestrator(settings=settings, fetcher=mock_page_fetcher, ai_client=mock_ai)
    service = ResearchService(settings=settings, orchestrator=orchestrator)

    ctx = RequestContext(
        platform="telegram",
        user_id="u1",
        chat_id="c1",
        custom_urls=["https://example.com/bad-source", "https://example.com/good-source"],
    )
    response = await service.execute_research(ctx)

    assert response.is_success is True
    assert response.total_count == 1
    assert response.opportunities[0].title == "Global AI Innovation Hackathon 2027"


@pytest.mark.asyncio
async def test_e2e_custom_url_ssrf_rejection():
    """Verify that private, localhost, or metadata service URLs are rejected by SSRF guard."""
    settings = Settings(app_env="test")
    fetcher = PageFetcher(settings=settings)

    unsafe_urls = [
        "http://localhost:8000/api",
        "http://127.0.0.1/admin",
        "http://169.254.169.254/latest/meta-data/",
        "file:///etc/passwd",
        "ftp://example.com/file",
    ]

    for url in unsafe_urls:
        result = await fetcher.fetch(url)
        assert result.is_success is False
        assert result.error_code == "UNSAFE_URL_REJECTED"


@pytest.mark.asyncio
async def test_e2e_concurrent_multi_user_isolation(mock_open_page):
    """Verify concurrent requests by different users execute in isolated contexts."""
    settings = Settings(app_env="test", gemini_api_key="test-key")

    mock_page_fetcher = AsyncMock(spec=PageFetcher)
    mock_page_fetcher.fetch.return_value = mock_open_page

    mock_ai = AsyncMock(spec=AIClient)
    mock_ai.extract_and_validate.return_value = ExtractionResult(
        opportunities=[
            ExtractedOpportunity(
                title="Global AI Innovation Hackathon 2027",
                category="hackathons",
                registration_deadline="2027-12-31",
                evidence_snippet="Registration open! Apply today.",
            )
        ]
    )

    orchestrator = ResearchOrchestrator(settings=settings, fetcher=mock_page_fetcher, ai_client=mock_ai)
    service = ResearchService(settings=settings, orchestrator=orchestrator)

    ctx1 = RequestContext(platform="telegram", user_id="user_A", chat_id="chat_A", category="hackathons")
    ctx2 = RequestContext(platform="telegram", user_id="user_B", chat_id="chat_B", category="startup_pitching")

    res1, res2 = await asyncio.gather(
        service.execute_research(ctx1),
        service.execute_research(ctx2),
    )

    assert res1.request_id != res2.request_id
    assert res1.category == "hackathons"
    assert res2.category == "startup_pitching"
