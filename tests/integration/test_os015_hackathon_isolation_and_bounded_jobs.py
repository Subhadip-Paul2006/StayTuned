"""Integration and unit tests for OS-015 Hackathon-Only Research Isolation & Bounded Job Completion."""

from __future__ import annotations

import asyncio
import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.ai.circuit_breaker import AICircuitBreaker
from app.ai.client import AIClient
from app.ai.providers.google_gemma import GemmaProviderError, GoogleGemmaProvider
from app.ai.schemas.opportunity_output import ExtractedOpportunity, ExtractionResult
from app.ai.validators.evidence_validator import EvidenceValidator
from app.config.settings import Settings
from app.opportunities.enums import SourceAccessMethod
from app.platforms.common.response_models import JobStatus, OpportunityItem, ResearchResponse
from app.platforms.telegram.handlers.research import (
    _EPHEMERAL_PAGE_CACHE,
    handle_trigger_research,
)
from app.research.browser import FetchedPage
from app.research.orchestrator import ResearchOrchestrator
from app.runtime.request_context import RequestContext
from app.sources.registry import CAREER_ONLY_SOURCE_IDS, SourceConfig, SourceRegistry


def _make_settings(**overrides) -> Settings:
    defaults = dict(
        telegram_bot_token="123456:TESTTOKEN",
        gemini_api_key="AIzaSyFakeTestKeyForUnitTestingOnly123",
        ai_enabled=True,
        ai_max_retries=2,
        ai_request_timeout_seconds=1,
        ai_max_requests_per_job=3,
        ai_circuit_breaker_503_threshold=2,
        ai_circuit_breaker_cooldown_seconds=30.0,
        research_max_concurrent_sources=3,
        research_request_timeout_seconds=5,
        research_source_timeout_seconds=2.0,
        research_job_deadline_seconds=5.0,
        bot_access_mode="public",
    )
    defaults.update(overrides)
    return Settings(**defaults)


def _devfolio_html(title: str = "Open AI Hack 2099", slug: str = "open-ai-hack-2099") -> str:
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
                                            "slug": slug,
                                            "name": title,
                                            "starts_at": "2099-06-01T09:00:00+00:00",
                                            "is_online": True,
                                            "timezone": "Asia/Calcutta",
                                            "settings": {
                                                "reg_starts_at": "2026-01-01T00:00:00+00:00",
                                                "reg_ends_at": "2099-05-25T18:29:00+00:00",
                                            },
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
    return f'<script id="__NEXT_DATA__">{json.dumps(payload)}</script>'


# 1. Hackathons selection fetches only hackathon sources.
@pytest.mark.asyncio
async def test_hackathons_selection_fetches_only_hackathon_sources():
    registry = SourceRegistry()
    hackathon_sources = registry.get_sources_for_request(category="hackathons", fetchable_only=True)
    assert len(hackathon_sources) > 0
    for src in hackathon_sources:
        assert "hackathons" in src.supported_categories or src.category == "hackathons"


# 2. Internship and grant sources are not fetched during Hackathons research.
@pytest.mark.asyncio
async def test_internship_and_grant_only_sources_excluded_from_hackathons():
    registry = SourceRegistry()
    all_sources = registry.load_all_sources()
    hackathon_sources = registry.get_sources_for_request(category="hackathons", fetchable_only=True)
    hackathon_ids = {s.id for s in hackathon_sources}

    for src in all_sources:
        if src.id.lower() in CAREER_ONLY_SOURCE_IDS or src.category == "internships_ppo":
            assert src.id not in hackathon_ids, f"Internship source {src.id} leaked into hackathons"
        if src.category == "grants" and "hackathons" not in src.supported_categories:
            assert src.id not in hackathon_ids, f"Grant-only source {src.id} leaked into hackathons"


# 3. Discovery-only, manual-only, disabled and sunset sources are excluded.
def test_discovery_manual_disabled_rejected_sunset_excluded():
    registry = SourceRegistry()
    hackathon_sources = registry.get_sources_for_request(category="hackathons", fetchable_only=True)
    for src in hackathon_sources:
        assert src.enabled is True
        assert src.auth_required is False
        assert src.access_method not in (
            SourceAccessMethod.DISCOVERY_ONLY.value,
            SourceAccessMethod.MANUAL_LINK_ONLY.value,
            SourceAccessMethod.DISABLED_NEEDS_REVIEW.value,
        )
        assert src.health_status.lower() not in ("disabled", "manual_only", "sunset", "rejected")
        assert "challenge.gov" not in src.url.lower()

    # Explicitly verify hackathonradar & hackathons_fun (DISCOVERY_ONLY) are excluded
    ids = {s.id for s in hackathon_sources}
    assert "hackathonradar" not in ids
    assert "hackathons_fun" not in ids


# 4. Deterministic adapters still work when Gemma returns 503.
@pytest.mark.asyncio
async def test_deterministic_adapters_succeed_when_gemma_returns_503():
    breaker = AICircuitBreaker(default_cooldown_seconds=30.0)
    mock_genai = MagicMock()
    mock_genai.models.generate_content.side_effect = Exception("503 UNAVAILABLE: model overloaded")

    settings = _make_settings(ai_max_retries=0)
    provider = GoogleGemmaProvider(settings=settings, client=mock_genai)
    ai_client = AIClient(settings=settings, provider=provider, circuit_breaker=breaker)

    src_devfolio = SourceConfig(
        id="devfolio",
        name="Devfolio Hackathons",
        category="hackathons",
        url="https://devfolio.co/hackathons",
        access_method=SourceAccessMethod.PUBLIC_HTML.value,
    )
    mock_registry = MagicMock()
    mock_registry.get_sources_for_request.return_value = [src_devfolio]

    mock_fetcher = MagicMock()
    mock_fetcher.fetch = AsyncMock(
        return_value=FetchedPage(
            url="https://devfolio.co/hackathons",
            status_code=200,
            title="Devfolio Hackathons",
            text="Open AI Hack 2099 hackathon registration open",
            raw_html=_devfolio_html(),
            is_success=True,
        )
    )

    orchestrator = ResearchOrchestrator(
        settings=settings,
        source_registry=mock_registry,
        fetcher=mock_fetcher,
        ai_client=ai_client,
    )
    with patch("app.ai.providers.google_gemma.get_circuit_breaker", return_value=breaker):
        resp = await orchestrator.execute_research(RequestContext(category="hackathons"))

    assert resp.status == JobStatus.COMPLETED.value
    assert resp.is_success is True
    assert resp.total_count == 1
    assert resp.opportunities[0].title == "Open AI Hack 2099"


# 5. Gemma timeouts do not block deterministic results.
@pytest.mark.asyncio
async def test_gemma_timeouts_do_not_block_deterministic_results():
    breaker = AICircuitBreaker(default_cooldown_seconds=30.0)
    mock_provider = MagicMock()

    async def slow_extract(*args, **kwargs):
        await asyncio.sleep(3.0)
        return ExtractionResult(opportunities=[])

    mock_provider.extract_opportunities = AsyncMock(side_effect=slow_extract)
    settings = _make_settings(ai_request_timeout_seconds=0.1, ai_max_retries=0, research_source_timeout_seconds=3.0)
    ai_client = AIClient(settings=settings, provider=mock_provider, circuit_breaker=breaker)

    src_devfolio = SourceConfig(
        id="devfolio",
        name="Devfolio Hackathons",
        category="hackathons",
        url="https://devfolio.co/hackathons",
    )
    mock_registry = MagicMock()
    mock_registry.get_sources_for_request.return_value = [src_devfolio]

    mock_fetcher = MagicMock()
    mock_fetcher.fetch = AsyncMock(
        return_value=FetchedPage(
            url="https://devfolio.co/hackathons",
            status_code=200,
            title="Devfolio",
            text="Open AI Hack 2099 hackathon",
            raw_html=_devfolio_html(),
            is_success=True,
        )
    )

    orchestrator = ResearchOrchestrator(
        settings=settings,
        source_registry=mock_registry,
        fetcher=mock_fetcher,
        ai_client=ai_client,
    )
    resp = await orchestrator.execute_research(RequestContext(category="hackathons"))

    assert resp.is_success is True
    assert resp.total_count == 1
    assert resp.opportunities[0].title == "Open AI Hack 2099"


# 6. Repeated 503 responses do not cause unbounded retries.
@pytest.mark.asyncio
async def test_repeated_503_does_not_cause_unbounded_retries_and_trips_breaker():
    breaker = AICircuitBreaker(default_cooldown_seconds=60.0)
    call_count = 0

    def always_503(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        raise Exception("503 UNAVAILABLE: overloaded")

    mock_genai = MagicMock()
    mock_genai.models.generate_content.side_effect = always_503

    settings = _make_settings(ai_max_retries=2, ai_circuit_breaker_503_threshold=2)
    provider = GoogleGemmaProvider(settings=settings, client=mock_genai)
    ai_client = AIClient(settings=settings, provider=provider, circuit_breaker=breaker)

    with patch("app.ai.providers.google_gemma.get_circuit_breaker", return_value=breaker), patch(
        "asyncio.sleep", new_callable=AsyncMock
    ):
        # Call 1: 1 initial + at most 1 provider retry = 2 calls, 1st transient failure recorded
        await ai_client.extract_and_validate("Hackathon text 1", "https://example.com/1")
        assert call_count == 2
        assert breaker.is_open() is False

        # Call 2: 2 more calls -> hits threshold=2 -> trips circuit breaker
        await ai_client.extract_and_validate("Hackathon text 2", "https://example.com/2")
        assert call_count == 4
        assert breaker.is_open() is True

        # Call 3: fast-fails without hitting provider
        res3 = await ai_client.extract_and_validate("Hackathon text 3", "https://example.com/3")
        assert call_count == 4
        assert "circuit breaker" in res3.reasoning_summary.lower()


# 7. A blocked source cannot hold the entire job indefinitely.
@pytest.mark.asyncio
async def test_blocked_source_cannot_hold_job_indefinitely():
    settings = _make_settings(
        ai_enabled=False,
        research_source_timeout_seconds=0.2,
        research_job_deadline_seconds=2.0,
    )
    src_fast = SourceConfig(
        id="devfolio", name="Devfolio", category="hackathons", url="https://devfolio.co/hackathons"
    )
    src_hanging = SourceConfig(
        id="hanging", name="Hanging Source", category="hackathons", url="https://hanging.example.com"
    )
    mock_registry = MagicMock()
    mock_registry.get_sources_for_request.return_value = [src_fast, src_hanging]

    async def fake_fetch(url: str) -> FetchedPage:
        if "hanging" in url:
            await asyncio.sleep(10.0)
        return FetchedPage(
            url=url,
            status_code=200,
            title="Devfolio",
            text="Open AI Hack 2099 hackathon",
            raw_html=_devfolio_html(),
            is_success=True,
        )

    mock_fetcher = MagicMock()
    mock_fetcher.fetch = AsyncMock(side_effect=fake_fetch)

    orchestrator = ResearchOrchestrator(
        settings=settings,
        source_registry=mock_registry,
        fetcher=mock_fetcher,
    )
    start = time.monotonic()
    resp = await orchestrator.execute_research(RequestContext(category="hackathons"))
    elapsed = time.monotonic() - start

    assert elapsed < 1.5
    assert resp.status == JobStatus.COMPLETED.value
    assert resp.total_count == 1
    assert any("timed out" in w.lower() for w in resp.warnings)


# 8. The overall deadline produces partial results or a clear failure.
@pytest.mark.asyncio
async def test_overall_deadline_produces_partial_results_or_clear_failure():
    settings = _make_settings(
        ai_enabled=False,
        research_source_timeout_seconds=5.0,
        research_job_deadline_seconds=0.25,
    )
    src_fast = SourceConfig(
        id="devfolio", name="Devfolio", category="hackathons", url="https://devfolio.co/hackathons"
    )
    src_slow = SourceConfig(
        id="slow", name="Slow Source", category="hackathons", url="https://slow.example.com"
    )
    mock_registry = MagicMock()
    mock_registry.get_sources_for_request.return_value = [src_fast, src_slow]

    async def fake_fetch(url: str) -> FetchedPage:
        if "slow" in url:
            await asyncio.sleep(5.0)
        return FetchedPage(
            url=url,
            status_code=200,
            title="Devfolio",
            text="Open AI Hack 2099 hackathon",
            raw_html=_devfolio_html(),
            is_success=True,
        )

    mock_fetcher = MagicMock()
    mock_fetcher.fetch = AsyncMock(side_effect=fake_fetch)

    orchestrator = ResearchOrchestrator(
        settings=settings, source_registry=mock_registry, fetcher=mock_fetcher
    )
    resp_partial = await orchestrator.execute_research(RequestContext(category="hackathons"))
    assert resp_partial.status == JobStatus.PARTIAL.value
    assert resp_partial.is_success is True
    assert resp_partial.total_count == 1

    # Now test when ALL sources miss the deadline -> FAILED with clear message
    mock_registry.get_sources_for_request.return_value = [src_slow]
    resp_failed = await orchestrator.execute_research(RequestContext(category="hackathons"))
    assert resp_failed.status == JobStatus.FAILED.value
    assert resp_failed.is_success is False
    assert resp_failed.error_message is not None
    assert "time limit" in resp_failed.error_message.lower()


# 9. Every job reaches exactly one terminal state.
@pytest.mark.asyncio
async def test_every_job_reaches_valid_terminal_state():
    valid_states = {s.value for s in JobStatus}
    settings = _make_settings(ai_enabled=False)

    # Cancelled context
    ctx_cancel = RequestContext(category="hackathons")
    ctx_cancel.cancel()
    mock_reg = MagicMock()
    mock_reg.get_sources_for_request.return_value = [
        SourceConfig(id="devfolio", name="Devfolio", category="hackathons", url="https://devfolio.co/hackathons")
    ]
    orch = ResearchOrchestrator(settings=settings, source_registry=mock_reg)
    resp_cancel = await orch.execute_research(ctx_cancel)
    assert resp_cancel.status == JobStatus.CANCELLED.value
    assert resp_cancel.status in valid_states

    # Unexpected exception in registry -> FAILED
    bad_reg = MagicMock()
    bad_reg.get_sources_for_request.side_effect = RuntimeError("Registry boom")
    orch_err = ResearchOrchestrator(settings=settings, source_registry=bad_reg)
    resp_err = await orch_err.execute_research(RequestContext(category="hackathons"))
    assert resp_err.status == JobStatus.FAILED.value
    assert resp_err.status in valid_states


# 10. Telegram progress is replaced with a final response.
@pytest.mark.asyncio
async def test_telegram_progress_replaced_with_final_response():
    _EPHEMERAL_PAGE_CACHE.clear()
    edited_texts: list[str] = []

    async def fake_edit_text(text: str, **kwargs):
        edited_texts.append(text)

    mock_cb = AsyncMock()
    mock_cb.data = "cat:hackathons"
    mock_cb.from_user = SimpleNamespace(id=5001)
    mock_cb.message = AsyncMock()
    mock_cb.message.chat = SimpleNamespace(id=5001)
    mock_cb.message.edit_text = AsyncMock(side_effect=fake_edit_text)

    mock_service = MagicMock()

    async def fake_exec(ctx, progress_callback=None):
        if progress_callback:
            await progress_callback("Fetching selected sources")
            await progress_callback("Preparing results")
        return ResearchResponse(
            request_id=ctx.request_id,
            category="hackathons",
            opportunities=[
                OpportunityItem(
                    title="Open AI Hack 2099",
                    url="https://devfolio.co/hackathons/open-ai-hack-2099",
                    category="hackathons",
                    is_verified_open=True,
                )
            ],
            status=JobStatus.COMPLETED.value,
        )

    mock_service.execute_research = fake_exec
    mock_limiter = AsyncMock()
    mock_limiter.is_allowed = AsyncMock(return_value=True)
    runtime = SimpleNamespace(research_service=mock_service, rate_limiter=mock_limiter)

    await handle_trigger_research(mock_cb, runtime=runtime)

    assert len(edited_texts) >= 2
    assert "Selecting hackathon sources" in edited_texts[0]
    assert "Opportunity Scout Results" in edited_texts[-1]
    assert "Open AI Hack 2099" in edited_texts[-1]


# 11. Concurrent users' category selections and progress remain isolated.
@pytest.mark.asyncio
async def test_concurrent_users_category_and_progress_isolated():
    _EPHEMERAL_PAGE_CACHE.clear()
    user_messages: dict[int, list[str]] = {101: [], 202: []}

    def make_cb(uid: int, cat: str):
        cb = AsyncMock()
        cb.data = f"cat:{cat}"
        cb.from_user = SimpleNamespace(id=uid)
        cb.message = AsyncMock()
        cb.message.chat = SimpleNamespace(id=uid)

        async def _edit(text: str, **kwargs):
            user_messages[uid].append(text)

        cb.message.edit_text = AsyncMock(side_effect=_edit)
        return cb

    mock_service = MagicMock()

    async def fake_exec(ctx, progress_callback=None):
        await asyncio.sleep(0.05)
        return ResearchResponse(
            request_id=ctx.request_id,
            category=ctx.category,
            opportunities=[
                OpportunityItem(
                    title=f"Event for {ctx.category}",
                    url=f"https://example.com/{ctx.category}",
                    category=ctx.category or "all",
                    is_verified_open=True,
                )
            ],
            status=JobStatus.COMPLETED.value,
        )

    mock_service.execute_research = fake_exec
    mock_limiter = AsyncMock()
    mock_limiter.is_allowed = AsyncMock(return_value=True)
    runtime = SimpleNamespace(research_service=mock_service, rate_limiter=mock_limiter)

    await asyncio.gather(
        handle_trigger_research(make_cb(101, "hackathons"), runtime=runtime),
        handle_trigger_research(make_cb(202, "grants"), runtime=runtime),
    )

    assert "Event for hackathons" in user_messages[101][-1]
    assert "Event for grants" not in user_messages[101][-1]
    assert "Event for grants" in user_messages[202][-1]
    assert "Event for hackathons" not in user_messages[202][-1]


# 12. The stateless architecture is preserved + mocked end-to-end Hackathons telemetry test.
@pytest.mark.asyncio
async def test_mocked_e2e_hackathons_research_and_stateless_invariants():
    settings = _make_settings(
        ai_enabled=True,
        ai_max_requests_per_job=3,
        research_source_timeout_seconds=2.0,
        research_job_deadline_seconds=5.0,
    )
    assert settings.persist_conversations is False
    assert settings.persist_research_results is False
    assert settings.persist_user_data is False

    registry = SourceRegistry()
    all_sources = registry.load_all_sources()
    selected_sources = registry.get_sources_for_request(category="hackathons", fetchable_only=True)
    excluded_sources = [s for s in all_sources if s not in selected_sources]

    ai_calls = 0

    async def fake_ai_extract(text: str, source_url: str = "") -> ExtractionResult:
        nonlocal ai_calls
        ai_calls += 1
        return ExtractionResult(opportunities=[], reasoning_summary="AI enrichment unavailable (503).")

    mock_ai = MagicMock()
    mock_ai.circuit_breaker = AICircuitBreaker()
    mock_ai.validator = EvidenceValidator()
    mock_ai.extract_and_validate = AsyncMock(side_effect=fake_ai_extract)

    async def fake_fetch(url: str) -> FetchedPage:
        if "ethglobal.com" in url:
            return FetchedPage(url=url, status_code=403, is_success=False, error_code="HTTP_403_FORBIDDEN")
        if "devfolio.co" in url:
            return FetchedPage(
                url=url,
                status_code=200,
                title="Devfolio Hackathons",
                text="Open AI Hack 2099 hackathon registration open",
                raw_html=_devfolio_html(),
                is_success=True,
            )
        return FetchedPage(
            url=url,
            status_code=200,
            title="Hackathon Portal",
            text="Upcoming hackathon registration open",
            is_success=True,
        )

    mock_fetcher = MagicMock()
    mock_fetcher.fetch = AsyncMock(side_effect=fake_fetch)

    orchestrator = ResearchOrchestrator(
        settings=settings,
        source_registry=registry,
        fetcher=mock_fetcher,
        ai_client=mock_ai,
    )
    ctx = RequestContext(category="hackathons", custom_urls=[], metadata={"trace": "ephemeral"})
    resp = await orchestrator.execute_research(ctx)

    assert resp.status == JobStatus.COMPLETED.value
    assert resp.sources_selected == len(selected_sources)
    assert len(excluded_sources) > 0
    assert resp.ai_requests_made <= settings.ai_max_requests_per_job
    assert resp.total_count >= 1
    assert ctx.metadata == {}
    assert ctx.temp_dir is None
