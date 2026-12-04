"""Telegram /start command handler for public unauthenticated access."""

from __future__ import annotations

import logging
from typing import Any

from app.platforms.telegram.keyboards.main_menu import get_main_menu_keyboard

logger = logging.getLogger("opportunity_scout.telegram.handlers.start")

try:
    from aiogram import Router
    from aiogram.filters import CommandStart
    from aiogram.types import Message
    _HAS_AIOGRAM = True
except ImportError:
    _HAS_AIOGRAM = False

router = Router(name="start") if _HAS_AIOGRAM else None


def get_welcome_message() -> str:
    """Generate the public welcome message."""
    return (
        "👋 <b>Welcome to Opportunity Scout!</b>\n\n"
        "Your AI-powered intelligence bot for discovering real-time, currently open:\n"
        "• 💻 <b>Hackathons</b>\n"
        "• 🚀 <b>Startup Pitching Competitions</b>\n"
        "• 🏆 <b>Innovation Challenges</b>\n"
        "• 💡 <b>Ideathons</b>\n"
        "• 🏢 <b>Accelerators & Incubators</b>\n"
        "• 🎓 <b>Internships & PPOs</b>\n\n"
        "<i>Zero tracking. Zero persistent storage. Pure live research.</i>\n\n"
        "Select an option below to begin:"
    )


async def handle_start_command(message: Any, state: Any = None) -> None:
    """Process public /start command with no user allowlist."""
    from app.platforms.telegram.handlers.hackathon_filters import clear
    await clear(state)
    logger.info("COMMAND_START_HANDLED")
    await message.answer(
        text=get_welcome_message(),
        reply_markup=get_main_menu_keyboard(),
        parse_mode="HTML",
    )


if _HAS_AIOGRAM and router:
    router.message.register(handle_start_command, CommandStart())
