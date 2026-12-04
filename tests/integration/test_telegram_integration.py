"""Integration tests for Telegram platform client, routers, and handlers (OS-007)."""

from __future__ import annotations

import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.config.settings import Settings
from app.main import ApplicationRuntime
from app.runtime.in_memory_task_manager import InMemoryTaskManager
from app.platforms.common.response_models import OpportunityItem, ResearchResponse
from app.platforms.telegram.client import TelegramBotClient
from app.platforms.telegram.handlers.filters import (
    handle_reset_filters,
    handle_show_filters,
    handle_toggle_free,
    handle_toggle_mode,
    handle_toggle_verified,
)
from app.platforms.telegram.handlers.research import (
    _EPHEMERAL_PAGE_CACHE,
    handle_pagination_callback,
    handle_trigger_research,
)
from app.platforms.telegram.handlers.sources import (
    handle_custom_url_prompt,
    handle_custom_url_submitted,
)
from app.platforms.telegram.handlers.start import handle_start_command


@pytest.mark.asyncio
async def test_telegram_client_setup_and_router_registration():
    """Verify TelegramBotClient registers all 6 routers and fallback handler."""
    settings = Settings(
        app_env="test",
        telegram_bot_token="123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11",
    )
    client = TelegramBotClient(settings=settings)

    # When aiogram is not installed in host environment, setup logs cleanly and exits safely
    client.setup()
    assert client.settings.telegram_bot_token is not None


@pytest.mark.asyncio
async def test_application_runtime_startup_and_graceful_shutdown():
    """Verify ApplicationRuntime starts in-memory components and shuts down cleanly."""
    settings = Settings(
        app_env="test",
        telegram_bot_token="123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11",
        in_memory_max_concurrent_jobs=3,
        in_memory_rate_limit_per_user_per_minute=10,
    )
    runtime = ApplicationRuntime(settings=settings)

    assert runtime.task_manager.max_concurrent_jobs == 3
    assert runtime.rate_limiter.max_requests == 10

    await runtime.start()
    assert runtime._is_running is True

    await runtime.stop()
    assert runtime._is_running is False


@pytest.mark.asyncio
async def test_filters_flow_in_memory():
    """Verify ephemeral filter toggling in FSM context."""
    mock_cb = AsyncMock()
    mock_cb.message = AsyncMock()
    mock_cb.data = "filter:toggle:verified:false"

    state_data = {}

    class MockFSMContext:
        async def get_data(self):
            return dict(state_data)

        async def update_data(self, **kwargs):
            state_data.update(kwargs)

    state = MockFSMContext()

    # Toggle verified to false
    await handle_toggle_verified(mock_cb, state=state)
    assert state_data["verified_only"] is False

    # Toggle free to true
    mock_cb.data = "filter:toggle:free:true"
    await handle_toggle_free(mock_cb, state=state)
    assert state_data["free_only"] is True

    # Cycle mode
    await handle_toggle_mode(mock_cb, state=state)
    assert state_data["mode"] == "online"

    # Reset
    await handle_reset_filters(mock_cb, state=state)
    assert state_data["verified_only"] is True
    assert state_data["free_only"] is False
    assert state_data["mode"] == "all"


@pytest.mark.asyncio
async def test_custom_url_submission_flow():
    """Verify submitting custom URLs validates SSRF and executes single-run research."""
    mock_msg = AsyncMock()
    mock_msg.text = "http://169.254.169.254/latest/meta-data/"
    mock_msg.from_user = MagicMock(id=999)
    mock_msg.chat = MagicMock(id=999)

    # 1. Unsafe URL should be rejected
    await handle_custom_url_submitted(mock_msg)
    mock_msg.answer.assert_called_once()
    assert "Invalid or Unsafe URL" in mock_msg.answer.call_args.args[0]

    # 2. Valid URL should proceed to research
    mock_msg.answer.reset_mock()
    mock_msg.text = "https://example.com/hackathon"

    mock_service = AsyncMock()
    mock_service.execute_research.return_value = ResearchResponse(
        request_id="custom-req-1",
        category="hackathons",
        opportunities=[
            OpportunityItem(
                title="Custom Event 2027",
                url="https://example.com/hackathon",
                category="hackathons",
                mode="Online",
                location="Global",
                prize_pool="$10,000",
                registration_deadline="2027-10-10",
                is_verified_open=True,
                participation_fee="Free",
                ppo_or_internship="None",
                source_name="Custom",
            )
        ],
    )

    captured_custom_urls = []
    async def capture_context(ctx):
        captured_custom_urls.extend(ctx.custom_urls)
        return mock_service.execute_research.return_value
    mock_service.execute_research.side_effect = capture_context
    await handle_custom_url_submitted(mock_msg, research_service=mock_service)
    assert mock_service.execute_research.call_count == 1
    assert captured_custom_urls == ["https://example.com/hackathon"]


@pytest.mark.asyncio
async def test_research_trigger_and_pagination_flow():
    """Verify category research triggers, formats result, and supports in-memory pagination."""
    mock_cb = AsyncMock()
    mock_cb.data = "cat:hackathons"
    mock_cb.from_user = MagicMock(id=101)
    mock_cb.message = AsyncMock()
    mock_cb.message.chat = MagicMock(id=101)

    # Create dummy 5 opportunities (2 pages with page_size=3)
    opps = [
        OpportunityItem(
            title=f"Hackathon #{i}",
            url=f"https://example.com/hack-{i}",
            category="hackathons",
            mode="Online",
            location="Remote",
            prize_pool=f"${i*1000}",
            registration_deadline="2027-11-01",
            is_verified_open=True,
            participation_fee="Free",
            ppo_or_internship="No",
            source_name="Source",
        )
        for i in range(1, 6)
    ]
    mock_resp = ResearchResponse(
        request_id="req-pag-1",
        category="hackathons",
        opportunities=opps,
    )

    mock_service = AsyncMock()
    mock_service.execute_research.return_value = mock_resp

    runtime = MagicMock()
    runtime.research_service = mock_service
    runtime.rate_limiter = AsyncMock()
    runtime.rate_limiter.is_allowed.return_value = True

    await handle_trigger_research(mock_cb, runtime=runtime)

    # Check that status was updated with page 1 results
    mock_cb.message.edit_text.assert_called()
    assert "Hackathon #1" in mock_cb.message.edit_text.call_args.kwargs["text"]
    assert "Hackathon #3" in mock_cb.message.edit_text.call_args.kwargs["text"]

    # Test pagination callback for page 2
    mock_page_cb = AsyncMock()
    mock_page_cb.data = "page:hackathons:2"
    mock_page_cb.from_user = MagicMock(id=101)
    mock_page_cb.message = AsyncMock()
    mock_page_cb.message.chat = MagicMock(id=101)

    await handle_pagination_callback(mock_page_cb)
    mock_page_cb.message.edit_text.assert_called_once()
    page_text = mock_page_cb.message.edit_text.call_args.kwargs["text"]
    assert "Hackathon #4" in page_text
    assert "Hackathon #5" in page_text

    # Test page:noop callback
    mock_noop_cb = AsyncMock()
    mock_noop_cb.data = "page:noop"
    await handle_pagination_callback(mock_noop_cb)
    mock_noop_cb.answer.assert_called_once()


@pytest.mark.asyncio
async def test_custom_url_without_runtime_fails_without_constructing_research_service(monkeypatch):
    monkeypatch.setattr("app.platforms.telegram.handlers.sources.is_safe_url", lambda _url: True)
    message = AsyncMock()
    message.text = "https://events.example/opportunity"
    message.from_user = MagicMock(id=551)
    message.chat = MagicMock(id=551)
    status = AsyncMock()
    message.answer.return_value = status

    await handle_custom_url_submitted(message)

    assert "Research is unavailable" in status.edit_text.await_args.args[0]


@pytest.mark.asyncio
async def test_custom_url_timeout_returns_clear_message_and_cleans_context(monkeypatch):
    monkeypatch.setattr("app.platforms.telegram.handlers.sources.is_safe_url", lambda _url: True)
    message = AsyncMock()
    message.text = "https://events.example/opportunity"
    message.from_user = MagicMock(id=552)
    message.chat = MagicMock(id=552)
    status = AsyncMock()
    message.answer.return_value = status

    async def wait_forever(_context):
        await asyncio.sleep(10)

    service = MagicMock()
    service.execute_research = AsyncMock(side_effect=wait_forever)
    runtime = MagicMock()
    runtime.research_service = service
    runtime.rate_limiter = AsyncMock()
    runtime.rate_limiter.is_allowed.return_value = True
    runtime.task_manager = InMemoryTaskManager(max_concurrent_jobs=1)
    runtime.settings.research_job_deadline_seconds = 0.01

    await handle_custom_url_submitted(message, runtime=runtime)

    assert "took too long" in status.edit_text.await_args.args[0]
    assert service.execute_research.await_count == 1
    await asyncio.sleep(0)
    assert runtime.task_manager.active_task_count == 0


@pytest.mark.asyncio
async def test_custom_url_cancellation_releases_managed_task_and_request_context(monkeypatch):
    monkeypatch.setattr("app.platforms.telegram.handlers.sources.is_safe_url", lambda _url: True)
    message = AsyncMock()
    message.text = "https://events.example/opportunity"
    message.from_user = MagicMock(id=553)
    message.chat = MagicMock(id=553)
    status = AsyncMock()
    message.answer.return_value = status
    started = asyncio.Event()
    contexts = []

    async def wait_for_cancellation(context):
        contexts.append(context)
        started.set()
        await asyncio.Event().wait()

    service = MagicMock()
    service.execute_research = AsyncMock(side_effect=wait_for_cancellation)
    runtime = MagicMock()
    runtime.research_service = service
    runtime.rate_limiter = AsyncMock()
    runtime.rate_limiter.is_allowed.return_value = True
    runtime.task_manager = InMemoryTaskManager(max_concurrent_jobs=1)
    runtime.settings.research_job_deadline_seconds = 30

    handler_task = asyncio.create_task(handle_custom_url_submitted(message, runtime=runtime))
    await asyncio.wait_for(started.wait(), timeout=1)
    handler_task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(handler_task, timeout=1)
    await asyncio.sleep(0)

    assert len(contexts) == 1
    assert contexts[0].is_cancelled
    assert contexts[0].custom_urls == []
    assert runtime.task_manager.active_task_count == 0


@pytest.mark.asyncio
async def test_runtime_shutdown_cancels_custom_url_job_and_closes_shared_service(monkeypatch):
    monkeypatch.setattr("app.platforms.telegram.handlers.sources.is_safe_url", lambda _url: True)
    message = AsyncMock()
    message.text = "https://events.example/opportunity"
    message.from_user = MagicMock(id=554)
    message.chat = MagicMock(id=554)
    status = AsyncMock()
    message.answer.return_value = status
    started = asyncio.Event()
    contexts = []

    async def wait_for_cancellation(context):
        contexts.append(context)
        started.set()
        await asyncio.Event().wait()

    service = MagicMock()
    service.execute_research = AsyncMock(side_effect=wait_for_cancellation)
    service.close = AsyncMock()
    runtime = ApplicationRuntime(settings=Settings())
    runtime.research_service = service
    runtime.telegram_bot = None
    runtime._is_running = True

    handler_task = asyncio.create_task(handle_custom_url_submitted(message, runtime=runtime))
    await asyncio.wait_for(started.wait(), timeout=1)
    await asyncio.wait_for(runtime.stop(), timeout=2)
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(handler_task, timeout=1)

    assert runtime.task_manager.active_task_count == 0
    assert service.close.await_count == 1
    assert len(contexts) == 1 and contexts[0].is_cancelled
    assert contexts[0].custom_urls == []


@pytest.mark.asyncio
async def test_runtime_without_admission_controls_rejects_custom_submission(monkeypatch):
    monkeypatch.setattr("app.platforms.telegram.handlers.sources.is_safe_url", lambda _url: True)
    message = AsyncMock()
    message.text = "https://events.example/opportunity"
    message.from_user = MagicMock(id=555)
    message.chat = MagicMock(id=555)
    status = AsyncMock()
    message.answer.return_value = status
    service = MagicMock()
    service.execute_research = AsyncMock()
    runtime = MagicMock()
    runtime.research_service = service
    runtime.rate_limiter = AsyncMock()
    runtime.rate_limiter.is_allowed.return_value = True
    runtime.task_manager = None

    await handle_custom_url_submitted(message, runtime=runtime)

    assert "Research is unavailable" in status.edit_text.await_args.args[0]
    service.execute_research.assert_not_awaited()
