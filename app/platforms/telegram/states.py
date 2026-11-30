"""Telegram in-memory FSM dialog states for Opportunity Scout."""

from __future__ import annotations

try:
    from aiogram.fsm.state import State, StatesGroup
except ImportError:
    # Graceful mock definitions when aiogram is not installed in the dev environment
    class State:  # type: ignore
        def __init__(self, state: str | None = None) -> None:
            self.state = state

    class StatesGroup:  # type: ignore
        pass


class ResearchDialogState(StatesGroup):
    """Ephemeral FSM dialog states for user interaction."""

    selecting_category = State()
    configuring_filters = State()
    entering_custom_url = State()
    researching = State()
    viewing_results = State()
