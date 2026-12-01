"""Telegram research execution and pagination handlers for Opportunity Scout."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from app.platforms.common.request_context import RequestContext
from app.platforms.common.response_models import ResearchResponse
from app.platforms.telegram.formatters.response_formatter import format_research_response
from app.platforms.telegram.keyboards.pagination import get_pagination_keyboard
from app.runtime.cleanup import cleanup_request
from app.runtime.rate_limiter import RateLimiter
from app.services.research_service import ResearchService

logger = logging.getLogger("opportunity_scout.telegram.handlers.research")

try:
    from aiogram import F, Router
    from aiogram.fsm.context import FSMContext
    from aiogram.types import CallbackQuery
    _HAS_AIOGRAM = True
except ImportError:
    _HAS_AIOGRAM = False

router = Router(name="research") if _HAS_AIOGRAM else None

_GLOBAL_RESEARCH_SERVICE: Optional[ResearchService] = None
_GLOBAL_RATE_LIMITER: Optional[RateLimiter] = None
# Volatile in-memory cache for recent responses by chat_id (max 50, strictly in-memory)
_EPHEMERAL_PAGE_CACHE: Dict[str, ResearchResponse] = {}


def get_research_service() -> ResearchService:
    global _GLOBAL_RESEARCH_SERVICE
    if _GLOBAL_RESEARCH_SERVICE is None:
        _GLOBAL_RESEARCH_SERVICE = ResearchService()
    return _GLOBAL_RESEARCH_SERVICE


def get_rate_limiter() -> RateLimiter:
    global _GLOBAL_RATE_LIMITER
    if _GLOBAL_RATE_LIMITER is None:
        _GLOBAL_RATE_LIMITER = RateLimiter(max_requests_per_minute=10)
    return _GLOBAL_RATE_LIMITER


async def handle_trigger_research(
    callback_query: Any,
    state: Any = None,
    runtime: Any = None,
) -> None:
    """Handle user tapping a category or 'research_all' callback."""
    data = getattr(callback_query, "data", "")
    category = None
    if data.startswith("cat:"):
        category = data.split(":", 1)[1]

    user_id = str(getattr(callback_query.from_user, "id", "anon"))
    chat_id = str(getattr(callback_query.message.chat, "id", "anon"))

    # Rate limiting check
    limiter = getattr(runtime, "rate_limiter", None) or get_rate_limiter()
    if not await limiter.is_allowed(user_id):
        await callback_query.answer(
            "⏳ Rate limit reached. Please wait a moment before searching again.",
            show_alert=True,
        )
        return

    # Acknowledge callback query
    await callback_query.answer()

    # Inform user of active research
    await callback_query.message.edit_text(
        text=(
            "🔎 <b>Researching verified sources...</b>\n\n"
            "Querying public event pages, verifying registration openness, and extracting opportunities."
        ),
        parse_mode="HTML",
    )

    # Read ephemeral filters from state if set
    filter_opts = {}
    if state and hasattr(state, "get_data"):
        state_data = await state.get_data()
        if "verified_only" in state_data:
            filter_opts["verified_only"] = state_data["verified_only"]
        if "free_only" in state_data:
            filter_opts["free_only"] = state_data["free_only"]
        if "mode" in state_data:
            filter_opts["mode"] = state_data["mode"]

    # Construct ephemeral RequestContext
    ctx = RequestContext(
        platform="telegram",
        user_id=user_id,
        chat_id=chat_id,
        category=category,
        filters=filter_opts,
    )

    service = getattr(runtime, "research_service", None) or get_research_service()
    try:
        response = await service.execute_research(ctx)
    finally:
        cleanup_request(ctx)

    # Store ephemeral result in volatile RAM cache for in-memory pagination
    cache_key = f"{chat_id}:{user_id}"
    if response.is_success and response.total_count > 0:
        _EPHEMERAL_PAGE_CACHE[cache_key] = response
        _EPHEMERAL_PAGE_CACHE[chat_id] = response  # Backward compatibility for chat-only lookup
        if len(_EPHEMERAL_PAGE_CACHE) > 100:
            # Evict oldest entry
            oldest_key = next(iter(_EPHEMERAL_PAGE_CACHE))
            _EPHEMERAL_PAGE_CACHE.pop(oldest_key, None)

    # Format output
    formatted = format_research_response(response, page=1)
    total_pages = max(1, (response.total_count + 2) // 3)

    reply_markup = None
    if total_pages > 1 and response.is_success:
        reply_markup = get_pagination_keyboard(current_page=1, total_pages=total_pages, category=category or "all")

    await callback_query.message.edit_text(
        text=formatted,
        reply_markup=reply_markup,
        parse_mode="HTML",
    )


async def handle_pagination_callback(callback_query: Any) -> None:
    """Handle pagination clicks (page:<category>:<num> and page:noop)."""
    data = getattr(callback_query, "data", "")

    if data == "page:noop":
        await callback_query.answer()
        return

    parts = data.split(":")
    if len(parts) < 3:
        await callback_query.answer()
        return

    category = parts[1]
    try:
        page_num = int(parts[2])
    except ValueError:
        await callback_query.answer()
        return

    user_id = str(getattr(callback_query.from_user, "id", "anon"))
    chat_id = str(getattr(callback_query.message.chat, "id", "anon"))
    cache_key = f"{chat_id}:{user_id}"
    response = _EPHEMERAL_PAGE_CACHE.get(cache_key) or _EPHEMERAL_PAGE_CACHE.get(chat_id)

    if not response or not response.is_success:
        await callback_query.answer("⚠️ Session expired. Please run a new search.", show_alert=True)
        return

    total_pages = max(1, (response.total_count + 2) // 3)
    page_num = max(1, min(page_num, total_pages))

    formatted = format_research_response(response, page=page_num)
    reply_markup = get_pagination_keyboard(current_page=page_num, total_pages=total_pages, category=category)

    await callback_query.message.edit_text(
        text=formatted,
        reply_markup=reply_markup,
        parse_mode="HTML",
    )
    await callback_query.answer()


if _HAS_AIOGRAM and router:
    router.callback_query.register(handle_trigger_research, F.data.startswith("cat:"))
    router.callback_query.register(handle_trigger_research, F.data == "menu:research_all")
    router.callback_query.register(handle_pagination_callback, F.data.startswith("page:"))
