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
        "Opportunity Scout is an autonomous intelligence bot engineered to discover and verify "
        "live hackathons, startup pitching, innovation challenges, and internship opportunities.\n\n"
        "🛡 <b>Privacy & Stateless Architecture:</b>\n"
        "• <b>Public Access:</b> Open to all Telegram users with zero personal accounts or allowlists.\n"
        "• <b>Zero Persistence:</b> No databases, no Redis, no local SQLite, and no saved user profiles.\n"
        "• <b>In-Memory Execution:</b> All queries, search filters, and DOM data are processed in volatile RAM "
        "and purged immediately upon request completion.\n"
        "• <b>External Processing:</b> Live research queries public target platforms and uses Google Gemini API "
        "(Gemma 4) for ephemeral extraction; no user identifiers or conversation histories are stored.\n\n"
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
