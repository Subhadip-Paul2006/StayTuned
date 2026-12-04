"""Regression test suite for Telegram callback reliability, fallback routing, and clean shutdown (OS-010).

Validates:
1. Every keyboard callback_data maps to the intended handler.
2. Fallback router never intercepts valid registered callbacks.
3. Fallback router catches unknown or expired callback queries.
4. Callback queries are acknowledged promptly without hanging.
5. Structured diagnostics middleware logs callback action, handler, outcome, and duration.
6. Clean Ctrl+C / KeyboardInterrupt handling without a traceback.
"""

from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
import pytest_asyncio

from app.config.settings import Settings
from app.main import ApplicationRuntime, main, run_app
from app.platforms.common.response_models import OpportunityItem, ResearchResponse
from app.platforms.telegram.client import TelegramBotClient
from app.platforms.telegram.handlers.categories import handle_category_selection
from app.platforms.telegram.handlers.filters import (
    handle_reset_filters,
    handle_show_filters,
    handle_toggle_free,
    handle_toggle_mode,
    handle_toggle_verified,
)
from app.platforms.telegram.handlers.menu import (
    handle_show_about,
    handle_show_categories,
    handle_show_main_menu,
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
from app.platforms.telegram.keyboards.category_menu import CATEGORIES, get_category_menu_keyboard
from app.platforms.telegram.keyboards.filter_menu import get_filter_menu_keyboard
from app.platforms.telegram.keyboards.main_menu import get_main_menu_keyboard
from app.platforms.telegram.keyboards.pagination import get_pagination_keyboard
from app.platforms.telegram.middlewares.diagnostics import CallbackDiagnosticsMiddleware


class MockBot:
    """Mock Bot for testing aiogram feed_update."""
    id = 123456789

    def __init__(self):
        self.calls = []

    async def __call__(self, method: Any, *args: Any, **kwargs: Any) -> Any:
        self.calls.append(method)
        return True


@pytest_asyncio.fixture
async def configured_client():
    """Create and configure TelegramBotClient with all routers."""
    settings = Settings(app_env="test", telegram_bot_token="123456:VALID_BOT_TOKEN")
    runtime = MagicMock()
    runtime.settings = settings
    runtime.research_service = AsyncMock()
    runtime.research_service.execute_research.return_value = ResearchResponse(
        request_id="offline-dispatcher", opportunities=[]
    )
    runtime.rate_limiter = AsyncMock()
    runtime.rate_limiter.is_allowed.return_value = True
    runtime.task_manager = None
    client = TelegramBotClient(settings=settings, runtime=runtime)
    client.setup()
    # The test transport records Telegram methods and must never permit HTTP/network fallback.
    yield client
    from app.platforms.telegram.handlers import research as research_handlers
    research_handlers._EPHEMERAL_PAGE_CACHE.clear()
    research_handlers._ACTIVE_USER_JOBS.clear()
    from app.platforms.telegram.handlers.hackathon_filters import close_sessions
    await close_sessions()
    if client.bot and client.bot.session:
        await client.bot.session.close()
    if client.dp:
        for sub in getattr(client.dp, "sub_routers", []):
            try:
                sub._parent_router = None
            except Exception:
                pass
        await client.dp.storage.close()
        await client.dp.fsm.events_isolation.close()


def make_callback_update(callback_data: str, user_id: int = 101, chat_id: int = 101):
    """Helper to construct an aiogram Update with CallbackQuery."""
    try:
        from aiogram.types import CallbackQuery, Chat, Message, Update, User
        cb = CallbackQuery(
            id="query_1",
            from_user=User(id=user_id, is_bot=False, first_name="Tester"),
            chat_instance="instance_1",
            data=callback_data,
            message=Message(
                message_id=1,
                date=1,
                chat=Chat(id=chat_id, type="private"),
            ),
        )
        return Update(update_id=1, callback_query=cb)
    except ImportError:
        return None


@pytest.mark.asyncio
async def test_fallback_does_not_intercept_main_menu_buttons(configured_client):
    """Verify all 5 main menu actions route to their functional handlers and not fallback."""
    try:
        from aiogram import Bot
    except ImportError:
        pytest.skip("aiogram not installed")

    bot = MockBot()
    main_menu_buttons = [
        "menu:categories",
        "menu:research_all",
        "menu:custom_url",
        "menu:filters",
        "menu:about",
    ]

    for btn_data in main_menu_buttons:
        bot.calls.clear()
        u = make_callback_update(btn_data)
        if not u:
            continue

        await configured_client.dp.feed_update(bot=bot, update=u)

        # Verify that AnswerCallbackQuery did NOT return the fallback warning
        for call in bot.calls:
            if call.__class__.__name__ == "AnswerCallbackQuery":
                text = getattr(call, "text", "") or ""
                assert "Action expired or unavailable" not in text
                assert "unrecognized" not in text


@pytest.mark.asyncio
async def test_fallback_does_not_intercept_category_callbacks(configured_client):
    """Verify clicking category buttons starts research rather than fallback."""
    try:
        from aiogram import Bot
    except ImportError:
        pytest.skip("aiogram not installed")

    bot = MockBot()
    category_buttons = [cb_data for _, cb_data in CATEGORIES]

    for cat_data in category_buttons:
        bot.calls.clear()
        u = make_callback_update(cat_data)
        if not u:
            continue

        await configured_client.dp.feed_update(bot=bot, update=u)

        for call in bot.calls:
            if call.__class__.__name__ == "AnswerCallbackQuery":
                text = getattr(call, "text", "") or ""
                assert "expired or unrecognized" not in text


@pytest.mark.asyncio
async def test_fallback_catches_unknown_callbacks_with_alert(configured_client):
    """Verify unknown or unhandled callbacks are safely caught by the fallback router."""
    try:
        from aiogram import Bot
    except ImportError:
        pytest.skip("aiogram not installed")

    bot = MockBot()
    u = make_callback_update("completely:unknown:action")
    if not u:
        pytest.skip("aiogram not installed")

    await configured_client.dp.feed_update(bot=bot, update=u)

    # Check that fallback was triggered and answered with alert
    answered = False
    for call in bot.calls:
        if call.__class__.__name__ == "AnswerCallbackQuery":
            answered = True
            assert getattr(call, "show_alert", False) is True
            assert "expired or unrecognized" in getattr(call, "text", "")
    assert answered is True


@pytest.mark.asyncio
async def test_browse_categories_callback_updates_view():
    """Verify Browse Categories callback edits message to category menu."""
    mock_cb = AsyncMock()
    mock_cb.message = AsyncMock()

    await handle_show_categories(mock_cb)

    mock_cb.message.edit_text.assert_called_once()
    assert "Select an Opportunity Category" in mock_cb.message.edit_text.call_args.kwargs["text"]
    mock_cb.answer.assert_called_once()


@pytest.mark.asyncio
async def test_filter_toggles_and_reset_acknowledge_promptly():
    """Verify filter callbacks update state, refresh menu, and acknowledge prompt."""
    mock_cb = AsyncMock()
    mock_cb.message = AsyncMock()
    state_data = {}

    class MockFSM:
        async def get_data(self):
            return dict(state_data)
        async def update_data(self, **kwargs):
            state_data.update(kwargs)

    fsm = MockFSM()

    # Toggle verified
    mock_cb.data = "filter:toggle:verified:false"
    await handle_toggle_verified(mock_cb, state=fsm)
    assert state_data["verified_only"] is False
    mock_cb.answer.assert_called()

    # Toggle free
    mock_cb.answer.reset_mock()
    mock_cb.data = "filter:toggle:free:true"
    await handle_toggle_free(mock_cb, state=fsm)
    assert state_data["free_only"] is True
    mock_cb.answer.assert_called()

    # Toggle mode
    mock_cb.answer.reset_mock()
    mock_cb.data = "filter:toggle:mode"
    await handle_toggle_mode(mock_cb, state=fsm)
    assert state_data["mode"] == "online"
    mock_cb.answer.assert_called()

    # Reset
    mock_cb.answer.reset_mock()
    mock_cb.data = "filter:reset"
    await handle_reset_filters(mock_cb, state=fsm)
    assert state_data["verified_only"] is True
    assert state_data["free_only"] is False
    assert state_data["mode"] == "all"
    mock_cb.answer.assert_called()


@pytest.mark.asyncio
async def test_pagination_and_stale_cache_acknowledgement():
    """Verify pagination acknowledges prompt and informs user if session expired."""
    _EPHEMERAL_PAGE_CACHE.clear()

    # 1. Stale / expired pagination callback
    mock_cb_stale = AsyncMock()
    mock_cb_stale.data = "page:hackathons:2"
    mock_cb_stale.from_user = MagicMock(id=999)
    mock_cb_stale.message = AsyncMock()
    mock_cb_stale.message.chat = MagicMock(id=999)

    await handle_pagination_callback(mock_cb_stale)
    mock_cb_stale.answer.assert_called_once()
    assert "Session expired" in mock_cb_stale.answer.call_args.args[0]
    assert mock_cb_stale.answer.call_args.kwargs.get("show_alert") is True

    # 2. Page noop
    mock_cb_noop = AsyncMock()
    mock_cb_noop.data = "page:noop"
    await handle_pagination_callback(mock_cb_noop)
    mock_cb_noop.answer.assert_called_once()


@pytest.mark.asyncio
async def test_long_running_research_acknowledges_promptly():
    """Verify research handler answers callback before conducting heavy operations."""
    call_order = []

    mock_cb = AsyncMock()
    mock_cb.data = "cat:hackathons"
    mock_cb.from_user = MagicMock(id=505)
    mock_cb.message = AsyncMock()
    mock_cb.message.chat = MagicMock(id=505)

    async def record_answer(*args, **kwargs):
        call_order.append("callback_answered")
    mock_cb.answer.side_effect = record_answer

    async def record_edit_text(*args, **kwargs):
        call_order.append("message_edited")
    mock_cb.message.edit_text.side_effect = record_edit_text

    mock_service = AsyncMock()
    async def record_research(*args, **kwargs):
        call_order.append("research_executed")
        return ResearchResponse(request_id="req-test", category="hackathons", opportunities=[])
    mock_service.execute_research.side_effect = record_research

    runtime = MagicMock()
    runtime.research_service = mock_service
    runtime.rate_limiter = AsyncMock()
    runtime.rate_limiter.is_allowed.return_value = True

    await handle_trigger_research(mock_cb, runtime=runtime)

    # Check that callback was answered promptly before or immediately upon starting
    assert "callback_answered" in call_order
    assert "research_executed" in call_order
    # Ensure answer happened before research completed
    assert call_order.index("callback_answered") < call_order.index("research_executed")


@pytest.mark.asyncio
async def test_callback_diagnostics_middleware_records_execution():
    """Verify CallbackDiagnosticsMiddleware safely records action, handler, and duration."""
    middleware = CallbackDiagnosticsMiddleware()

    async def dummy_handler(event, data):
        await asyncio.sleep(0.005)
        return "handled_value"

    dummy_handler.__name__ = "dummy_test_handler"

    event = MagicMock()
    event.data = "menu:categories"
    data = {}

    with patch("app.platforms.telegram.middlewares.diagnostics.logger.info") as mock_logger:
        res = await middleware(dummy_handler, event, data)
        assert res == "handled_value"
        mock_logger.assert_called_once()
        log_call = mock_logger.call_args.args[0]
        assert "CALLBACK_DIAGNOSTIC" in log_call
        assert "action=%s" in log_call


def test_clean_shutdown_on_keyboard_interrupt_returns_zero():
    """Verify main() catches KeyboardInterrupt / SystemExit and returns exit code 0 without traceback."""
    def _interrupt_and_close(coro, *_args, **_kwargs):
        coro.close()
        raise KeyboardInterrupt()

    with patch("app.main.asyncio.run") as mock_run:
        mock_run.side_effect = _interrupt_and_close

        code = main()
        assert code == 0


def test_fatal_error_in_main_returns_code_one():
    """Verify unexpected fatal exceptions return exit code 1."""
    def _crash_and_close(coro, *_args, **_kwargs):
        coro.close()
        raise RuntimeError("Fatal crash")

    with patch("app.main.asyncio.run") as mock_run:
        mock_run.side_effect = _crash_and_close

        code = main()
        assert code == 1
