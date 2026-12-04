"""Pagination inline keyboard builder for research results."""

from __future__ import annotations

from typing import Any

try:
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    _HAS_AIOGRAM = True
except ImportError:
    _HAS_AIOGRAM = False


def get_pagination_keyboard(current_page: int, total_pages: int, category: str, token: str | None = None) -> Any:
    """Build pagination controls for multi-item opportunity results."""
    suffix = f":{token}" if token else ""
    buttons = []
    nav_row = []

    if current_page > 1:
        nav_row.append({"text": "⬅️ Prev", "callback_data": f"page:{category}:{current_page - 1}{suffix}"})
    nav_row.append({"text": f"{current_page}/{total_pages}", "callback_data": "page:noop"})
    if current_page < total_pages:
        nav_row.append({"text": "Next ➡️", "callback_data": f"page:{category}:{current_page + 1}{suffix}"})

    buttons.append(nav_row)
    buttons.append([{"text": "🔙 Back to Categories", "callback_data": "menu:categories"}])

    if _HAS_AIOGRAM:
        builder = InlineKeyboardBuilder()
        for row in buttons:
            for btn in row:
                builder.button(text=btn["text"], callback_data=btn["callback_data"])
        # Adjust layout
        row_widths = [len(r) for r in buttons]
        builder.adjust(*row_widths)
        return builder.as_markup()

    return {"inline_keyboard": buttons}
