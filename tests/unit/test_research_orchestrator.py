"""Unit tests for ResearchOrchestrator and end-to-end research flow (OS-005, OS-006)."""

import pytest
from unittest.mock import AsyncMock
from app.ai.client import AIClient
from app.ai.schemas.opportunity_output import ExtractedOpportunity, ExtractionResult
from app.config.settings import Settings
from app.research.browser import FetchedPage
from app.research.fetchers import PageFetcher
from app.research.orchestrator import ResearchOrchestrator
from app.runtime.request_context import RequestContext


@pytest.mark.asyncio
async def test_orchestrator_pipeline_success():
    settings = Settings(gemini_api_key="mock_key", ai_enabled=True)

    # Mock fetcher
    mock_fetcher = AsyncMock(spec=PageFetcher)
    mock_fetcher.fetch.return_value = FetchedPage(
        url="https://devpost.com/hackathons",
        title="Devpost Hackathons",
        text="AI Challenge 2026! Register now to build models. Closes 2099-12-31.",
        is_success=True,
    )

    # Mock AI client
    mock_ai = AsyncMock(spec=AIClient)
    mock_ai.extract_and_validate.return_value = ExtractionResult(
        opportunities=[
            ExtractedOpportunity(
                title="AI Challenge 2026",
                category="hackathons",
                participation_mode="Online",
                registration_deadline="2099-12-31",
                official_source_url="https://devpost.com/hackathons/ai-2026",
                    evidence_snippet="AI Challenge 2026. Register now to build models.",
            )
        ]
    )

    orchestrator = ResearchOrchestrator(settings=settings, fetcher=mock_fetcher, ai_client=mock_ai)
    ctx = RequestContext(category="hackathons")

    response = await orchestrator.execute_research(ctx)
    assert response.is_success is True
    assert response.total_count == 1
    assert response.opportunities[0].title == "AI Challenge 2026"
    assert response.opportunities[0].is_verified_open is True


@pytest.mark.asyncio
async def test_orchestrator_source_failure_isolation():
    settings = Settings(gemini_api_key="mock_key", ai_enabled=True)

    # Mock fetcher returning failure
    mock_fetcher = AsyncMock(spec=PageFetcher)
    mock_fetcher.fetch.return_value = FetchedPage(
        url="https://failing-source.com",
        is_success=False,
        error_code="FETCH_TIMEOUT",
    )

    orchestrator = ResearchOrchestrator(settings=settings, fetcher=mock_fetcher)
    ctx = RequestContext(category="hackathons")

    response = await orchestrator.execute_research(ctx)
    assert response.is_success is True
    assert response.total_count == 0  # Cleanly returns 0 results without unhandled crash
