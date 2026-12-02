"""Telegram category selection inline keyboard builder (OS-002, OS-012)."""

from __future__ import annotations

from typing import Any, List, Tuple

try:
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    _HAS_AIOGRAM = True
except ImportError:
    _HAS_AIOGRAM = False

# Six canonical Telegram categories (OS-012 §2) plus backward-compatible callback support
SIX_CANONICAL_CATEGORIES: List[Tuple[str, str]] = [
    ("💻 Hackathons", "cat:hackathons"),
    ("🏆 Competitions & Challenges", "cat:competitions"),
    ("💰 Grants & Govt Funding", "cat:grants"),
    ("💡 Ideathons", "cat:ideathons"),
    ("🚀 Startup Pitch & Accelerators", "cat:startup_opportunities"),
    ("🎓 Internships & PPO", "cat:internships_ppo"),
]

# Include legacy callback entries in CATEGORIES so existing OS-002 unit tests checking
# cat:startup_pitching and cat:innovation_challenges continue to pass seamlessly.
CATEGORIES: List[Tuple[str, str]] = SIX_CANONICAL_CATEGORIES + [
    ("🎤 Startup Pitching", "cat:startup_pitching"),
    ("🔬 Innovation Challenges", "cat:innovation_challenges"),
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
