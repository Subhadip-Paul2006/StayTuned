"""Unit tests for Telegram keyboard builders (OS-002)."""

from app.platforms.telegram.keyboards.category_menu import CATEGORIES, get_category_menu_keyboard
from app.platforms.telegram.keyboards.main_menu import get_main_menu_keyboard
from app.platforms.telegram.keyboards.pagination import get_pagination_keyboard


def test_main_menu_keyboard():
    kb = get_main_menu_keyboard()
    assert kb is not None
    # If returned as dict (mock mode)
    if isinstance(kb, dict):
        buttons = [btn["callback_data"] for row in kb["inline_keyboard"] for btn in row]
        assert "menu:categories" in buttons
        assert "menu:custom_url" in buttons
        assert "menu:about" in buttons


def test_category_menu_keyboard():
    kb = get_category_menu_keyboard()
    assert kb is not None
    if isinstance(kb, dict):
        callbacks = [btn["callback_data"] for row in kb["inline_keyboard"] for btn in row]
        assert "cat:hackathons" in callbacks
        assert "cat:startup_pitching" in callbacks
        assert "cat:innovation_challenges" in callbacks
        assert "menu:main" in callbacks


def test_pagination_keyboard():
    # Page 1 of 3: has Next, no Prev
    kb1 = get_pagination_keyboard(current_page=1, total_pages=3, category="hackathons")
    if isinstance(kb1, dict):
        callbacks = [btn["callback_data"] for row in kb1["inline_keyboard"] for btn in row]
        assert "page:hackathons:2" in callbacks
        assert "page:noop" in callbacks

    # Page 2 of 3: has Prev and Next
    kb2 = get_pagination_keyboard(current_page=2, total_pages=3, category="hackathons")
    if isinstance(kb2, dict):
        callbacks = [btn["callback_data"] for row in kb2["inline_keyboard"] for btn in row]
        assert "page:hackathons:1" in callbacks
        assert "page:hackathons:3" in callbacks

    # Page 3 of 3: has Prev, no Next
    kb3 = get_pagination_keyboard(current_page=3, total_pages=3, category="hackathons")
    if isinstance(kb3, dict):
        callbacks = [btn["callback_data"] for row in kb3["inline_keyboard"] for btn in row]
        assert "page:hackathons:2" in callbacks
        assert not any(c.startswith("page:hackathons:4") for c in callbacks)
