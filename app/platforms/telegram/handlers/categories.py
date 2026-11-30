"""Telegram category selection callback handlers."""

from __future__ import annotations

import logging
from typing import Any

from app.platforms.telegram.keyboards.category_menu import get_category_menu_keyboard

logger = logging.getLogger("opportunity_scout.telegram.handlers.categories")

try:
    from aiogram import F, Router
    from aiogram.types import CallbackQuery
    _HAS_AIOGRAM = True
except ImportError:
    _HAS_AIOGRAM = False

router = Router(name="categories") if _HAS_AIOGRAM else None


async def handle_category_selection(callback_query: Any) -> None:
    """Handle user tapping a specific opportunity category button."""
    data = getattr(callback_query, "data", "")
    category = data.split(":", 1)[1] if ":" in data else "general"

    logger.info("CATEGORY_SELECTED: %s", category)

    msg = (
        f"🎯 <b>Selected Category: {category.replace('_', ' ').title()}</b>\n\n"
        "🔎 Researching currently active opportunities across verified sources...\n"
        "<i>This may take a few seconds as live pages are queried and rendered.</i>"
    )

    await callback_query.message.edit_text(
        text=msg,
        parse_mode="HTML",
    )
    await callback_query.answer()


if _HAS_AIOGRAM and router:
    router.callback_query.register(handle_category_selection, F.data.startswith("cat:"))
