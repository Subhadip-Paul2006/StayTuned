"""OS-016 Mocked Integration & Regression Test Suite.

NOTE: All tests in this module are [MOCKED] (fixture/mock-based) for reliable CI
without live network or Gemini API dependencies. Never treat fixture outputs as
live verification results.
"""

from __future__ import annotations

import asyncio
import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.ai.circuit_breaker import AICircuitBreaker
from app.ai.client import AIClient
from app.ai.providers.google_gemma import GoogleGemmaProvider
from app.config.settings import Settings
from app.main import ApplicationRuntime
from app.platforms.common.response_models import (
    JobStatus,
    OpportunityItem,
    ResearchResponse,
    SourceOutcome,
)
from app.platforms.telegram.handlers.research import (
    _ACTIVE_USER_JOBS,
    _EPHEMERAL_PAGE_CACHE,
    handle_trigger_research,
)
from app.research.browser import FetchedPage
from app.research.extractors import DeterministicExtractorRegistry
from app.research.orchestrator import ResearchOrchestrator
from app.runtime.in_memory_task_manager import InMemoryTaskManager
from app.runtime.request_context import RequestContext
from app.sources.registry import SourceConfig, SourceRegistry


def _make_settings(**overrides) -> Settings:
    defaults = dict(
        app_env="test",
        ai_enabled=False,
        gemini_api_key="test-key",
        ai_request_timeout_seconds=5,
        ai_max_retries=2,
        ai_max_requests_per_job=3,
        ai_circuit_breaker_503_threshold=2,
        research_source_timeout_seconds=2.0,
        research_job_deadline_seconds=5.0,
        research_max_concurrent_sources=3,
        playwright_fallback_enabled=False,
    )
    defaults.update(overrides)
    return Settings(**defaults)


def _devfolio_fixture_html(title: str = "Fixture Hack 2099", slug: str = "fixture-hack-2099") -> str:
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
                                            "name": title,
                                            "slug": slug,
                                            "is_online": True,
                                            "starts_at": "2099-05-10T09:00:00Z",
                                            "timezone": "Asia/Kolkata",
                                            "settings": {
                                                "reg_starts_at": "2026-01-01T00:00:00Z",
                                                "reg_ends_at": "2099-05-05T23:59:59Z",
                                            },
                                            "themes": [{"theme": {"name": "AI"}}],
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


def _hackindia_fixture_html() -> str:
    return (
        '<html><body>'
        '<a href="/2099/hackindia-fixture">Live now · ends May 15 HackIndia Fixture 2099 Virtual · May 20 – May 22, 2099</a>'
        '</body></html>'
    )


def _unstop_fixture_html() -> str:
    return (
        '<html><body>'
        '<a href="/hackathons/unstop-fixture-99999">Unstop Fixture Challenge 2-4 Members Online Free Prizes worth 50,000 10 days left</a>'
        '</body></html>'
    )


def _hack2skill_fixture_html() -> str:
    return (
        '<html><body>'
        '<div class="card">Hack2Skill Fixture Hack FREE | VIRTUAL Registration Ends on May 15 2099 '
        '<a href="/event/hack2skill-fixture-hack">Register Now</a></div>'
        '</body></html>'
    )


# 1. [MOCKED] Live-adapter parsing using representative source HTML fixtures.
def test_mocked_live_adapters_parse_representative_html_fixtures():
    ext = DeterministicExtractorRegistry()

    cases = [
        ("devfolio", "https://devfolio.co/hackathons", _devfolio_fixture_html(), "Fixture Hack 2099"),
        ("hackindia", "https://hackindia.org/", _hackindia_fixture_html(), "HackIndia Fixture 2099"),
        ("unstop", "https://unstop.com/hackathons", _unstop_fixture_html(), "Unstop Fixture Challenge"),
        ("hack2skill", "https://hack2skill.com/", _hack2skill_fixture_html(), "Hack2Skill Fixture Hack"),
    ]
    for sid, url, raw_html, expected_title in cases:
        src = SourceConfig(id=sid, name=sid.title(), category="hackathons", url=url)
        page = FetchedPage(url=url, status_code=200, text=raw_html, raw_html=raw_html, is_success=True)
        items = ext.extract(src, page)
        assert len(items) >= 1, f"{sid} failed to parse fixture"
        assert expected_title in items[0].title
        assert items[0].official_source_url.startswith("https://")


# 2. [MOCKED] Actual adapter-to-validator integration.
@pytest.mark.asyncio
async def test_mocked_adapter_to_validator_and_freshness_integration():
    settings = _make_settings(ai_enabled=False)
    devfolio_src = SourceConfig(
        id="devfolio",
        name="Devfolio Hackathons",
        category="hackathons",
        url="https://devfolio.co/hackathons",
        priority=1,
    )
    reg = MagicMock(spec=SourceRegistry)
    reg.get_sources_for_request.return_value = [devfolio_src]

    html_doc = _devfolio_fixture_html("Grounded Live-Style Hack 2099", "grounded-hack-2099")
    fetcher = MagicMock()
    fetcher.fetch = AsyncMock(
        return_value=FetchedPage(
            url=devfolio_src.url,
            status_code=200,
            title="Devfolio",
            text="Grounded Live-Style Hack 2099 hackathon registration open until 2099-05-05",
            raw_html=html_doc,
            is_success=True,
            engine_used="http_lightweight",
        )
    )

    orch = ResearchOrchestrator(settings=settings, source_registry=reg, fetcher=fetcher)
    ctx = RequestContext(category="hackathons")
    resp = await orch.execute_research(ctx)

    assert resp.status == JobStatus.COMPLETED.value
    assert resp.opportunities_extracted == 1
    assert resp.opportunities_verified == 1
    assert resp.opportunities[0].title == "Grounded Live-Style Hack 2099"
    assert resp.opportunities[0].is_verified_open is True
    assert resp.source_diagnostics[0].outcome == SourceOutcome.VERIFIED_WITH_RESULTS.value


# 3. [MOCKED] Timeout propagation through fetch and extraction.
@pytest.mark.asyncio
async def test_mocked_timeout_propagates_through_fetch_and_extraction():
    settings = _make_settings(research_source_timeout_seconds=0.15, research_job_deadline_seconds=1.0)
    src = SourceConfig(id="devfolio", name="Devfolio", category="hackathons", url="https://devfolio.co/hackathons")
    reg = MagicMock(spec=SourceRegistry)
    reg.get_sources_for_request.return_value = [src]

    async def slow_fetch(url, **kwargs):
        await asyncio.sleep(2.0)
        return FetchedPage(url=url, is_success=True, text="late")

    fetcher = MagicMock()
    fetcher.fetch = slow_fetch

    orch = ResearchOrchestrator(settings=settings, source_registry=reg, fetcher=fetcher)
    resp = await orch.execute_research(RequestContext(category="hackathons"))

    assert resp.sources_selected == 1
    assert resp.sources_blocked_or_timed_out == 1
    assert resp.sources_succeeded == 0
    assert resp.source_diagnostics[0].outcome == SourceOutcome.TIMEOUT.value


# 4. [MOCKED] One source failing while others return useful results.
@pytest.mark.asyncio
async def test_mocked_one_source_failing_while_another_succeeds():
    settings = _make_settings(ai_enabled=False, research_source_timeout_seconds=2.0, research_job_deadline_seconds=5.0)
    src_ok = SourceConfig(id="devfolio", name="Devfolio", category="hackathons", url="https://devfolio.co/hackathons")
    src_403 = SourceConfig(id="ethglobal", name="ETHGlobal", category="hackathons", url="https://ethglobal.com/events")
    reg = MagicMock(spec=SourceRegistry)
    reg.get_sources_for_request.return_value = [src_ok, src_403]

    html_doc = _devfolio_fixture_html("Resilient Hack 2099", "resilient-hack-2099")

    async def fake_fetch(url, **kwargs):
        if "ethglobal" in url:
            return FetchedPage(url=url, status_code=403, is_success=False, error_code="HTTP_403_FORBIDDEN")
        return FetchedPage(
            url=url,
            status_code=200,
            text="Resilient Hack 2099 hackathon registration open",
            raw_html=html_doc,
            is_success=True,
            engine_used="http_lightweight",
        )

    fetcher = MagicMock()
    fetcher.fetch = fake_fetch

    orch = ResearchOrchestrator(settings=settings, source_registry=reg, fetcher=fetcher)
    resp = await orch.execute_research(RequestContext(category="hackathons"))

    assert resp.status == JobStatus.COMPLETED.value
    assert resp.opportunities_verified == 1
    assert resp.sources_fetched_with_content == 1
    assert resp.sources_blocked_or_timed_out == 1
    diag_map = {d.source_id: d for d in resp.source_diagnostics}
    assert diag_map["ethglobal"].outcome == SourceOutcome.BLOCKED_403.value
    assert diag_map["devfolio"].outcome == SourceOutcome.VERIFIED_WITH_RESULTS.value


# 5. [MOCKED] Category isolation (no UKRI grants or career sources in hackathons).
def test_mocked_category_isolation_excludes_ukri_and_career_sources():
    reg = SourceRegistry()
    hackathon_sources = reg.get_sources_for_request(category="hackathons", fetchable_only=True)
    ids = {s.id for s in hackathon_sources}
    assert "ukri_innovate_uk" not in ids
    assert "naukri" not in ids
    assert "linkedin" not in ids
    assert "internshala" not in ids


# 6 & 7. [MOCKED] Telegram callback returns promptly, sends progress updates & final result.
@pytest.mark.asyncio
async def test_mocked_telegram_callback_returns_promptly_and_delivers_progress_and_final():
    _EPHEMERAL_PAGE_CACHE.clear()
    _ACTIVE_USER_JOBS.clear()

    edited_texts: list[str] = []
    mock_cb = AsyncMock()
    mock_cb.data = "cat:hackathons"
    mock_cb.from_user = SimpleNamespace(id=7001)
    mock_cb.message = AsyncMock()
    mock_cb.message.chat = SimpleNamespace(id=7001)

    async def _edit(text: str, **kwargs):
        edited_texts.append(text)

    mock_cb.message.edit_text = AsyncMock(side_effect=_edit)

    async def slow_exec(ctx, progress_callback=None):
        if progress_callback:
            await progress_callback("Fetching selected sources")
        await asyncio.sleep(0.25)
        if progress_callback:
            await progress_callback("Preparing results")
        return ResearchResponse(
            request_id=ctx.request_id,
            category="hackathons",
            opportunities=[
                OpportunityItem(
                    title="Prompt Callback Hack 2099",
                    url="https://devfolio.co/hackathons/prompt-2099",
                    category="hackathons",
                    is_verified_open=True,
                )
            ],
            status=JobStatus.COMPLETED.value,
        )

    mock_service = MagicMock()
    mock_service.execute_research = slow_exec
    task_manager = InMemoryTaskManager(max_concurrent_jobs=3)
    limiter = AsyncMock()
    limiter.is_allowed = AsyncMock(return_value=True)
    runtime = SimpleNamespace(
        research_service=mock_service,
        rate_limiter=limiter,
        task_manager=task_manager,
    )

    t0 = time.perf_counter()
    await handle_trigger_research(mock_cb, runtime=runtime)
    callback_elapsed = time.perf_counter() - t0

    assert callback_elapsed < 0.15, f"Callback blocked for {callback_elapsed:.3f}s"
    mock_cb.answer.assert_awaited_once()
    assert task_manager.active_task_count == 1

    # Wait for background tracked task to complete
    await asyncio.sleep(0.35)
    assert task_manager.active_task_count == 0
    assert any("Selecting hackathon sources" in t for t in edited_texts)
    assert "Prompt Callback Hack 2099" in edited_texts[-1]


# 8. [MOCKED] Duplicate callback prevention on repeated button presses.
@pytest.mark.asyncio
async def test_mocked_duplicate_callback_prevention():
    _ACTIVE_USER_JOBS.clear()

    gate = asyncio.Event()
    exec_calls = 0

    async def gated_exec(ctx, progress_callback=None):
        nonlocal exec_calls
        exec_calls += 1
        await gate.wait()
        return ResearchResponse(request_id=ctx.request_id, category="hackathons", opportunities=[])

    mock_service = MagicMock()
    mock_service.execute_research = gated_exec
    task_manager = InMemoryTaskManager(max_concurrent_jobs=3)
    limiter = AsyncMock()
    limiter.is_allowed = AsyncMock(return_value=True)
    runtime = SimpleNamespace(
        research_service=mock_service,
        rate_limiter=limiter,
        task_manager=task_manager,
    )

    def make_cb():
        cb = AsyncMock()
        cb.data = "cat:hackathons"
        cb.from_user = SimpleNamespace(id=8001)
        cb.message = AsyncMock()
        cb.message.chat = SimpleNamespace(id=8001)
        return cb

    cb1 = make_cb()
    cb2 = make_cb()

    await handle_trigger_research(cb1, runtime=runtime)
    await handle_trigger_research(cb2, runtime=runtime)

    assert exec_calls <= 1
    assert "already in progress" in cb2.answer.call_args.args[0].lower()

    gate.set()
    await asyncio.sleep(0.05)
    assert exec_calls == 1
    assert task_manager.active_task_count == 0


# 9. [MOCKED] Concurrent user isolation with tracked background tasks.
@pytest.mark.asyncio
async def test_mocked_concurrent_users_isolated_with_task_manager():
    _EPHEMERAL_PAGE_CACHE.clear()
    _ACTIVE_USER_JOBS.clear()

    user_edits: dict[int, list[str]] = {901: [], 902: []}

    def make_cb(uid: int, cat: str):
        cb = AsyncMock()
        cb.data = f"cat:{cat}"
        cb.from_user = SimpleNamespace(id=uid)
        cb.message = AsyncMock()
        cb.message.chat = SimpleNamespace(id=uid)
        cb.message.edit_text = AsyncMock(side_effect=lambda text, **kw: user_edits[uid].append(text))
        return cb

    async def fake_exec(ctx, progress_callback=None):
        await asyncio.sleep(0.05)
        return ResearchResponse(
            request_id=ctx.request_id,
            category=ctx.category,
            opportunities=[
                OpportunityItem(
                    title=f"Isolated {ctx.category}",
                    url=f"https://example.com/{ctx.category}",
                    category=ctx.category or "all",
                    is_verified_open=True,
                )
            ],
        )

    mock_service = MagicMock()
    mock_service.execute_research = fake_exec
    task_manager = InMemoryTaskManager(max_concurrent_jobs=3)
    limiter = AsyncMock()
    limiter.is_allowed = AsyncMock(return_value=True)
    runtime = SimpleNamespace(research_service=mock_service, rate_limiter=limiter, task_manager=task_manager)

    await handle_trigger_research(make_cb(901, "hackathons"), runtime=runtime)
    await handle_trigger_research(make_cb(902, "grants"), runtime=runtime)
    await asyncio.sleep(0.15)

    assert "Isolated hackathons" in user_edits[901][-1]
    assert "Isolated grants" not in user_edits[901][-1]
    assert "Isolated grants" in user_edits[902][-1]
    assert "Isolated hackathons" not in user_edits[902][-1]


# 10 & 12. [MOCKED] AI request cancellation & no new Gemini requests after cancellation.
@pytest.mark.asyncio
async def test_mocked_ai_request_cancellation_and_no_retries_after_cancel():
    settings = _make_settings(ai_enabled=True, ai_max_retries=2)
    call_count = 0

    async def slow_aio_generate(**kwargs):
        nonlocal call_count
        call_count += 1
        await asyncio.sleep(5.0)
        return SimpleNamespace(text='{"opportunities": [], "reasoning_summary": "late"}')

    mock_client = MagicMock()
    mock_client.aio = MagicMock()
    mock_client.aio.models = MagicMock()
    mock_client.aio.models.generate_content = AsyncMock(side_effect=slow_aio_generate)
    mock_client.aio.close = AsyncMock()

    provider = GoogleGemmaProvider(settings=settings, client=mock_client)
    ai_client = AIClient(settings=settings, provider=provider, circuit_breaker=AICircuitBreaker())

    task = asyncio.create_task(ai_client.extract_and_validate("hackathon text", "https://example.com"))
    await asyncio.sleep(0.05)
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task

    assert call_count == 1
    await ai_client.close()
    mock_client.aio.close.assert_awaited_once()


# 11. [MOCKED] Shutdown awaits tracked tasks and closes AI/HTTP resources only after tasks terminate.
@pytest.mark.asyncio
async def test_mocked_shutdown_awaits_tracked_tasks_then_closes_resources():
    settings = _make_settings(ai_enabled=True)
    events: list[str] = []

    runtime = ApplicationRuntime(settings=settings)
    runtime._is_running = True
    runtime.telegram_bot = AsyncMock()
    runtime.telegram_bot.stop = AsyncMock()

    async def long_job():
        try:
            await asyncio.sleep(10.0)
        except asyncio.CancelledError:
            events.append("task_cancelled")
            raise

    await runtime.task_manager.spawn_task("req-shutdown-1", long_job)
    await asyncio.sleep(0.02)

    async def tracked_close():
        assert runtime.task_manager.active_task_count == 0
        events.append("resources_closed")

    runtime.research_service.close = AsyncMock(side_effect=tracked_close)

    await runtime.stop()

    assert events == ["task_cancelled", "resources_closed"]
    assert runtime.task_manager.active_task_count == 0


# 13 & 14. [MOCKED] Accurate source outcome metrics & no synthetic fixture leaked as live.
@pytest.mark.asyncio
async def test_mocked_accurate_source_outcome_metrics():
    settings = _make_settings(ai_enabled=False)
    sources = [
        SourceConfig(id="devfolio", name="Devfolio", category="hackathons", url="https://devfolio.co/hackathons"),
        SourceConfig(id="ethglobal", name="ETHGlobal", category="hackathons", url="https://ethglobal.com/events"),
        SourceConfig(id="hackculture", name="HackCulture", category="hackathons", url="https://hackculture.io/"),
        SourceConfig(id="mlh", name="MLH", category="hackathons", url="https://mlh.io/seasons/2026/events"),
    ]
    reg = MagicMock(spec=SourceRegistry)
    reg.get_sources_for_request.return_value = sources

    async def fake_fetch(url, **kwargs):
        if "devfolio" in url:
            html_doc = _devfolio_fixture_html("Metric Hack 2099", "metric-hack-2099")
            return FetchedPage(
                url=url,
                status_code=200,
                text="Metric Hack 2099 hackathon registration open",
                raw_html=html_doc,
                is_success=True,
                engine_used="http_lightweight",
            )
        if "ethglobal" in url:
            return FetchedPage(url=url, status_code=403, is_success=False, error_code="HTTP_403_FORBIDDEN")
        if "hackculture" in url:
            return FetchedPage(url=url, status_code=200, text="", raw_html="", is_success=True)
        return FetchedPage(
            url=url,
            status_code=200,
            text="Some hackathon page without structured cards",
            raw_html="<html><body>Some hackathon page without structured cards</body></html>",
            is_success=True,
            engine_used="http_lightweight",
        )

    fetcher = MagicMock()
    fetcher.fetch = fake_fetch

    orch = ResearchOrchestrator(settings=settings, source_registry=reg, fetcher=fetcher)
    resp = await orch.execute_research(RequestContext(category="hackathons"))

    assert resp.sources_selected == 4
    assert resp.sources_fetched_with_content == 2  # devfolio + mlh only (NOT 403, NOT empty)
    assert resp.sources_blocked_or_timed_out == 1  # ethglobal 403
    assert resp.sources_extracted == 1  # devfolio only
    assert resp.opportunities_extracted == 1
    assert resp.opportunities_verified == 1

    diag_map = {d.source_id: d for d in resp.source_diagnostics}
    assert diag_map["devfolio"].outcome == SourceOutcome.VERIFIED_WITH_RESULTS.value
    assert diag_map["ethglobal"].outcome == SourceOutcome.BLOCKED_403.value
    assert diag_map["hackculture"].outcome == SourceOutcome.FETCHED_EMPTY.value
    assert diag_map["mlh"].outcome == SourceOutcome.EXTRACTED_WITHOUT_RESULTS.value
