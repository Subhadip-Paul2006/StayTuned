"""Telegram category selection inline keyboard builder."""

from __future__ import annotations

from typing import Any

try:
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    _HAS_AIOGRAM = True
except ImportError:
    _HAS_AIOGRAM = False

CATEGORIES = [
    ("💻 Hackathons", "cat:hackathons"),
    ("🚀 Pitching Competitions", "cat:startup_pitching"),
    ("🏆 Innovation Challenges", "cat:innovation_challenges"),
    ("💡 Ideathons", "cat:ideathons"),
    ("🏢 Accelerators & Incubation", "cat:startup_opportunities"),
    ("🎓 Internships & PPO", "cat:internships_ppo"),
]


def get_category_menu_keyboard() -> Any:
    """Build the category selection inline keyboard."""
    if _HAS_AIOGRAM:
        builder = InlineKeyboardBuilder()
        for label, cb_data in CATEGORIES:
            builder.button(text=label, callback_data=cb_data)
        builder.button(text="🔙 Back to Main Menu", callback_data="menu:main")
        builder.adjust(1)
        return builder.as_markup()

    return {
        "inline_keyboard": [
            [{"text": label, "callback_data": cb_data}] for label, cb_data in CATEGORIES
        ] + [[{"text": "🔙 Back to Main Menu", "callback_data": "menu:main"}]]
    }
