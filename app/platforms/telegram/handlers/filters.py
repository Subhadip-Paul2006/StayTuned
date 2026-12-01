"""Telegram ephemeral search filters callback handlers."""

from __future__ import annotations

import logging
from typing import Any

from app.platforms.telegram.keyboards.filter_menu import get_filter_menu_keyboard

logger = logging.getLogger("opportunity_scout.telegram.handlers.filters")

try:
    from aiogram import F, Router
    from aiogram.fsm.context import FSMContext
    from aiogram.types import CallbackQuery
    _HAS_AIOGRAM = True
except ImportError:
    _HAS_AIOGRAM = False

router = Router(name="filters") if _HAS_AIOGRAM else None


async def handle_show_filters(callback_query: Any, state: Any = None) -> None:
    """Show the ephemeral filter preferences menu."""
    data = {}
    if state and hasattr(state, "get_data"):
        data = await state.get_data()

    verified_only = data.get("verified_only", True)
    free_only = data.get("free_only", False)
    mode = data.get("mode", "all")

    text = (
        "⚙️ <b>Ephemeral Search Filters</b>\n\n"
        "Configure filter criteria for your current session.\n"
        "<i>These preferences exist only in memory and are never saved to disk.</i>\n\n"
        f"• <b>Verified Open Only:</b> {'Yes' if verified_only else 'No'}\n"
        f"• <b>Free Only:</b> {'Yes' if free_only else 'No'}\n"
        f"• <b>Mode:</b> {mode.title()}"
    )

    markup = get_filter_menu_keyboard(verified_only=verified_only, free_only=free_only, mode=mode)
    await callback_query.message.edit_text(text=text, reply_markup=markup, parse_mode="HTML")
    await callback_query.answer()


async def handle_toggle_verified(callback_query: Any, state: Any = None) -> None:
    """Toggle verified-only requirement."""
    cb_data = getattr(callback_query, "data", "")
    val = cb_data.rsplit(":", 1)[-1] == "true"
    if state and hasattr(state, "update_data"):
        await state.update_data(verified_only=val)
    await handle_show_filters(callback_query, state)


async def handle_toggle_free(callback_query: Any, state: Any = None) -> None:
    """Toggle free-only requirement."""
    cb_data = getattr(callback_query, "data", "")
    val = cb_data.rsplit(":", 1)[-1] == "true"
    if state and hasattr(state, "update_data"):
        await state.update_data(free_only=val)
    await handle_show_filters(callback_query, state)


async def handle_toggle_mode(callback_query: Any, state: Any = None) -> None:
    """Cycle participation mode: all -> online -> in-person -> all."""
    data = {}
    if state and hasattr(state, "get_data"):
        data = await state.get_data()

    current_mode = str(data.get("mode", "all")).lower()
    cycle = {
        "all": "online",
        "online": "offline",
        "offline": "hybrid",
        "in-person": "hybrid",
        "hybrid": "all",
    }
    next_mode = cycle.get(current_mode, "all")

    if state and hasattr(state, "update_data"):
        await state.update_data(mode=next_mode)
    await handle_show_filters(callback_query, state)


async def handle_reset_filters(callback_query: Any, state: Any = None) -> None:
    """Reset filters to default values."""
    if state and hasattr(state, "update_data"):
        await state.update_data(verified_only=True, free_only=False, mode="all")
    await handle_show_filters(callback_query, state)


if _HAS_AIOGRAM and router:
    router.callback_query.register(handle_show_filters, F.data == "menu:filters")
    router.callback_query.register(handle_toggle_verified, F.data.startswith("filter:toggle:verified"))
    router.callback_query.register(handle_toggle_free, F.data.startswith("filter:toggle:free"))
    router.callback_query.register(handle_toggle_mode, F.data == "filter:toggle:mode")
    router.callback_query.register(handle_reset_filters, F.data == "filter:reset")
