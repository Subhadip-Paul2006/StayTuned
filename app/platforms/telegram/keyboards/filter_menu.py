"""Telegram ephemeral filter options inline keyboard builder."""

from __future__ import annotations

from typing import Any

try:
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    _HAS_AIOGRAM = True
except ImportError:
    _HAS_AIOGRAM = False


def get_filter_menu_keyboard(
    verified_only: bool = True,
    free_only: bool = False,
    mode: str = "all",
) -> Any:
    """Build the ephemeral filter configuration keyboard."""
    v_icon = "✅" if verified_only else "⚪"
    f_icon = "✅" if free_only else "⚪"
    m_icon = "🌐" if mode == "online" else ("🏢" if mode in ("offline", "in-person") else ("🔀" if mode == "hybrid" else "🔄"))
    mode_label = "In-Person / Offline" if mode in ("offline", "in-person") else mode.title()

    buttons = [
        [{"text": f"{v_icon} Verified Open Only", "callback_data": f"filter:toggle:verified:{str(not verified_only).lower()}"}],
        [{"text": f"{f_icon} Free Participation Only", "callback_data": f"filter:toggle:free:{str(not free_only).lower()}"}],
        [{"text": f"{m_icon} Mode: {mode_label}", "callback_data": "filter:toggle:mode"}],
        [{"text": "🔄 Reset Defaults", "callback_data": "filter:reset"}],
        [{"text": "🔙 Back to Main Menu", "callback_data": "menu:main"}],
    ]

    if _HAS_AIOGRAM:
        builder = InlineKeyboardBuilder()
        for row in buttons:
            for btn in row:
                builder.button(text=btn["text"], callback_data=btn["callback_data"])
        builder.adjust(1, 1, 1, 1, 1)
        return builder.as_markup()

    return {"inline_keyboard": buttons}
