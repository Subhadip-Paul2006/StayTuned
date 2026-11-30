"""Unit tests for AIClient and GemmaProvider with mock transports (OS-003)."""

import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock
from app.ai.client import AIClient
from app.ai.providers.google_gemma import GoogleGemmaProvider
from app.ai.schemas.opportunity_output import ExtractedOpportunity, ExtractionResult
from app.config.settings import Settings


@pytest.mark.asyncio
async def test_ai_client_when_key_is_missing():
    settings = Settings(gemini_api_key=None, ai_enabled=True)
    client = AIClient(settings=settings)

    result = await client.extract_and_validate("some source text", "https://example.com")
    assert len(result.opportunities) == 0
    assert "GEMINI_API_KEY not configured" in result.reasoning_summary


@pytest.mark.asyncio
async def test_ai_client_successful_extraction():
    settings = Settings(gemini_api_key="mock_key", ai_enabled=True)

    mock_provider = AsyncMock()
    mock_provider.extract_opportunities.return_value = ExtractionResult(
        opportunities=[
            ExtractedOpportunity(
                title="HackSprint 2026",
                category="hackathons",
                prize_pool="$10000",
                registration_deadline="2026-11-20",
            )
        ],
        reasoning_summary="Found 1 hackathon",
    )

    client = AIClient(settings=settings, provider=mock_provider)
    source = "HackSprint 2026 offers $10000 in prizes. Deadline: 2026-11-20"

    result = await client.extract_and_validate(source, "https://hacksprint.com")
    assert len(result.opportunities) == 1
    assert result.opportunities[0].title == "HackSprint 2026"
    assert result.opportunities[0].prize_pool == "$10000"


@pytest.mark.asyncio
async def test_ai_client_retries_on_timeout():
    settings = Settings(gemini_api_key="mock_key", ai_request_timeout_seconds=1, ai_max_retries=1)

    mock_provider = AsyncMock()
    # First attempt hangs, second returns result
    call_count = 0

    async def flaky_extract(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            await asyncio.sleep(2.0)  # Trigger TimeoutError
        return ExtractionResult(opportunities=[ExtractedOpportunity(title="Resilient Hack")])

    mock_provider.extract_opportunities.side_effect = flaky_extract

    client = AIClient(settings=settings, provider=mock_provider)
    result = await client.extract_and_validate("Resilient Hack event", "https://example.com")

    assert call_count == 2
    assert len(result.opportunities) == 1
    assert result.opportunities[0].title == "Resilient Hack"
