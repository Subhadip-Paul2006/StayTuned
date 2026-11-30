"""Telegram main menu navigation callback handlers."""

from __future__ import annotations

import logging
from typing import Any

from app.platforms.telegram.keyboards.category_menu import get_category_menu_keyboard
from app.platforms.telegram.keyboards.main_menu import get_main_menu_keyboard

logger = logging.getLogger("opportunity_scout.telegram.handlers.menu")

try:
    from aiogram import F, Router
    from aiogram.types import CallbackQuery
    _HAS_AIOGRAM = True
except ImportError:
    _HAS_AIOGRAM = False

router = Router(name="menu") if _HAS_AIOGRAM else None


async def handle_show_categories(callback_query: Any) -> None:
    """Show the category selection menu."""
    logger.info("NAV_CATEGORIES_DISPLAYED")
    await callback_query.message.edit_text(
        text="🎯 <b>Select an Opportunity Category:</b>\n\nChoose the track you want to explore:",
        reply_markup=get_category_menu_keyboard(),
        parse_mode="HTML",
    )
    await callback_query.answer()


async def handle_show_main_menu(callback_query: Any) -> None:
    """Return to the main menu."""
    logger.info("NAV_MAIN_MENU_DISPLAYED")
    await callback_query.message.edit_text(
        text="👋 <b>Main Menu</b>\n\nSelect an option below to begin your research:",
        reply_markup=get_main_menu_keyboard(),
        parse_mode="HTML",
    )
    await callback_query.answer()


async def handle_show_about(callback_query: Any) -> None:
    """Display project and data privacy information."""
    logger.info("NAV_ABOUT_DISPLAYED")
    about_text = (
        "ℹ️ <b>About Opportunity Scout</b>\n\n"
        "Opportunity Scout is an autonomous research bot engineered to surface verified hackathon "
        "and startup opportunities across configured platforms.\n\n"
        "🛡 <b>Privacy Architecture:</b>\n"
        "• <b>Zero Persistence:</b> No databases, no Redis, no local SQLite, no conversation logs.\n"
        "• <b>In-Memory Execution:</b> All queries and DOM data are wiped immediately upon task completion.\n"
        "• <b>Public Access:</b> Open to all users without accounts or personal allowlists.\n\n"
        "<i>Built with aiogram 3, Google Gemma 4 26B, and Playwright fallback.</i>"
    )
    await callback_query.message.edit_text(
        text=about_text,
        reply_markup=get_main_menu_keyboard(),
        parse_mode="HTML",
    )
    await callback_query.answer()


if _HAS_AIOGRAM and router:
    router.callback_query.register(handle_show_categories, F.data == "menu:categories")
    router.callback_query.register(handle_show_main_menu, F.data == "menu:main")
    router.callback_query.register(handle_show_about, F.data == "menu:about")
