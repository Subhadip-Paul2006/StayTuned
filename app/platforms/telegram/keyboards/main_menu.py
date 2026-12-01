"""Telegram main menu inline keyboard builder for Opportunity Scout."""

from __future__ import annotations

from typing import Any

try:
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    _HAS_AIOGRAM = True
except ImportError:
    _HAS_AIOGRAM = False


def get_main_menu_keyboard() -> Any:
    """Build the main navigation inline keyboard."""
    if _HAS_AIOGRAM:
        builder = InlineKeyboardBuilder()
        builder.button(text="🔍 Browse Categories", callback_data="menu:categories")
        builder.button(text="⚡ Quick Research All", callback_data="menu:research_all")
        builder.button(text="🌐 Research Custom URL", callback_data="menu:custom_url")
        builder.button(text="⚙️ Ephemeral Filters", callback_data="menu:filters")
        builder.button(text="ℹ️ About & Privacy", callback_data="menu:about")
        builder.adjust(1, 1, 1, 1, 1)
        return builder.as_markup()

    # Dictionary representation for mock tests
    return {
        "inline_keyboard": [
            [{"text": "🔍 Browse Categories", "callback_data": "menu:categories"}],
            [{"text": "⚡ Quick Research All", "callback_data": "menu:research_all"}],
            [{"text": "🌐 Research Custom URL", "callback_data": "menu:custom_url"}],
            [{"text": "⚙️ Ephemeral Filters", "callback_data": "menu:filters"}],
            [{"text": "ℹ️ About & Privacy", "callback_data": "menu:about"}],
        ]
    }
