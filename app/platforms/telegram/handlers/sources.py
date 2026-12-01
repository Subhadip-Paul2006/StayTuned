"""Telegram source selection and ephemeral custom URL handlers."""

from __future__ import annotations

import logging
from typing import Any

from app.platforms.common.request_context import RequestContext
from app.platforms.telegram.formatters.response_formatter import format_research_response
from app.platforms.telegram.handlers.research import _EPHEMERAL_PAGE_CACHE
from app.platforms.telegram.keyboards.pagination import get_pagination_keyboard
from app.platforms.telegram.states import ResearchDialogState
from app.runtime.cleanup import cleanup_request
from app.services.research_service import ResearchService
from app.utils.urls import is_safe_url

logger = logging.getLogger("opportunity_scout.telegram.handlers.sources")

try:
    from aiogram import F, Router
    from aiogram.fsm.context import FSMContext
    from aiogram.types import CallbackQuery, Message
    _HAS_AIOGRAM = True
except ImportError:
    _HAS_AIOGRAM = False

router = Router(name="sources") if _HAS_AIOGRAM else None


async def handle_custom_url_prompt(callback_query: Any, state: Any = None) -> None:
    """Prompt the user to enter a custom URL to research."""
    if state and hasattr(state, "set_state"):
        await state.set_state(ResearchDialogState.entering_custom_url)

    text = (
        "🌐 <b>Custom URL Research</b>\n\n"
        "Please reply with a valid public event or program URL (http:// or https://).\n\n"
        "<i>Our research engine will fetch the page, verify registration evidence, "
        "and extract opportunity details in memory for this single run.</i>"
    )
    await callback_query.message.edit_text(text=text, parse_mode="HTML")
    await callback_query.answer()


async def handle_custom_url_submitted(
    message: Any,
    state: Any = None,
    research_service: Any = None,
) -> None:
    """Validate and research the user-submitted custom URL."""
    raw_url = (getattr(message, "text", "") or "").strip()

    if not is_safe_url(raw_url):
        await message.answer(
            "⚠️ <b>Invalid or Unsafe URL</b>\n\n"
            "Please provide a valid, public http:// or https:// URL. "
            "Localhost, private networks, and non-HTTP schemes are rejected for security.",
            parse_mode="HTML",
        )
        return

    # Read ephemeral filters from state if set
    filter_opts = {}
    if state and hasattr(state, "get_data"):
        state_data = await state.get_data()
        for k in ("verified_only", "free_only", "mode"):
            if k in state_data:
                filter_opts[k] = state_data[k]

    # Reset dialog FSM state back to normal
    if state and hasattr(state, "set_state"):
        await state.set_state(None)

    status_msg = await message.answer(
        "🔎 <b>Researching Custom URL...</b>\n\n"
        "Fetching page content, executing AI extraction, and verifying registration openness.",
        parse_mode="HTML",
    )

    user_id = str(getattr(message.from_user, "id", "anon"))
    chat_id = str(getattr(message.chat, "id", "anon"))
    ctx = RequestContext(
        platform="telegram",
        user_id=user_id,
        chat_id=chat_id,
        custom_urls=[raw_url],
        filters=filter_opts,
    )

    svc = research_service or ResearchService()
    response = await svc.execute_research(ctx)

    cache_key = f"{chat_id}:{user_id}"
    if response.is_success and response.total_count > 0:
        _EPHEMERAL_PAGE_CACHE[cache_key] = response
        _EPHEMERAL_PAGE_CACHE[chat_id] = response

    total_pages = max(1, (response.total_count + 2) // 3)
    reply_markup = None
    if total_pages > 1 and response.is_success:
        reply_markup = get_pagination_keyboard(current_page=1, total_pages=total_pages, category="custom")

    formatted = format_research_response(response, page=1)
    await status_msg.edit_text(text=formatted, reply_markup=reply_markup, parse_mode="HTML")


if _HAS_AIOGRAM and router:
    router.callback_query.register(handle_custom_url_prompt, F.data == "menu:custom_url")
    router.message.register(handle_custom_url_submitted, ResearchDialogState.entering_custom_url)
