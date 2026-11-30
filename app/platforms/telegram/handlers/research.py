"""Telegram research execution and pagination handlers for Opportunity Scout."""

from __future__ import annotations

import logging
from typing import Any, Optional

from app.platforms.common.request_context import RequestContext
from app.platforms.telegram.formatters.response_formatter import format_research_response
from app.platforms.telegram.keyboards.pagination import get_pagination_keyboard
from app.services.research_service import ResearchService

logger = logging.getLogger("opportunity_scout.telegram.handlers.research")

try:
    from aiogram import F, Router
    from aiogram.types import CallbackQuery
    _HAS_AIOGRAM = True
except ImportError:
    _HAS_AIOGRAM = False

router = Router(name="research") if _HAS_AIOGRAM else None

_GLOBAL_RESEARCH_SERVICE: Optional[ResearchService] = None


def get_research_service() -> ResearchService:
    global _GLOBAL_RESEARCH_SERVICE
    if _GLOBAL_RESEARCH_SERVICE is None:
        _GLOBAL_RESEARCH_SERVICE = ResearchService()
    return _GLOBAL_RESEARCH_SERVICE


async def handle_trigger_research(callback_query: Any) -> None:
    """Handle user tapping a category or 'research_all' callback."""
    data = getattr(callback_query, "data", "")
    category = None
    if data.startswith("cat:"):
        category = data.split(":", 1)[1]

    # Acknowledge callback query
    await callback_query.answer()

    # Inform user of active research
    status_msg = await callback_query.message.edit_text(
        text="🔎 <b>Researching verified sources...</b>\n\nQuerying pages and verifying registration evidence in memory.",
        parse_mode="HTML",
    )

    # Construct ephemeral RequestContext
    user_id = str(getattr(callback_query.from_user, "id", "anon"))
    chat_id = str(getattr(callback_query.message.chat, "id", "anon"))
    ctx = RequestContext(
        platform="telegram",
        user_id=user_id,
        chat_id=chat_id,
        category=category,
    )

    service = get_research_service()
    response = await service.execute_research(ctx)

    # Format output
    formatted = format_research_response(response, page=1)
    total_pages = max(1, (response.total_count + 2) // 3)

    reply_markup = None
    if total_pages > 1 and response.is_success:
        reply_markup = get_pagination_keyboard(current_page=1, total_pages=total_pages, category=category or "all")

    await status_msg.edit_text(
        text=formatted,
        reply_markup=reply_markup,
        parse_mode="HTML",
    )


if _HAS_AIOGRAM and router:
    router.callback_query.register(handle_trigger_research, F.data.startswith("cat:"))
    router.callback_query.register(handle_trigger_research, F.data == "menu:research_all")
