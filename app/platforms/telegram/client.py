"""Telegram Bot API client initialization and dispatcher lifecycle."""

from __future__ import annotations

import logging
from typing import Optional

from app.config.settings import Settings, get_settings
from app.platforms.common.interfaces import PlatformBot

logger = logging.getLogger("opportunity_scout.telegram.client")

try:
    from aiogram import Bot, Dispatcher
    from aiogram.fsm.storage.memory import MemoryStorage
    _HAS_AIOGRAM = True
except ImportError:
    _HAS_AIOGRAM = False


class TelegramBotClient(PlatformBot):
    """aiogram 3 bot client using strictly in-memory FSM storage."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()
        self.bot: Any = None
        self.dp: Any = None
        self._is_polling = False

    def setup(self) -> None:
        """Initialize Bot, Dispatcher with MemoryStorage, and register routers."""
        if not _HAS_AIOGRAM:
            logger.warning("aiogram is not installed in the current environment.")
            return

        token = self.settings.telegram_bot_token
        if not token:
            logger.warning("TELEGRAM_BOT_TOKEN is not configured.")
            return

        self.bot = Bot(token=token)
        # Strictly MemoryStorage — zero Redis / SQLite FSM persistence
        self.dp = Dispatcher(storage=MemoryStorage())

        # Register router modules
        from app.platforms.telegram.handlers import categories, menu, start

        if start.router:
            self.dp.include_router(start.router)
        if menu.router:
            self.dp.include_router(menu.router)
        if categories.router:
            self.dp.include_router(categories.router)

        logger.info("Telegram Bot client and routers successfully configured.")

    async def start(self) -> None:
        """Start long-polling if token and aiogram are available."""
        if not _HAS_AIOGRAM:
            raise RuntimeError("Cannot start Telegram bot: aiogram is not installed.")

        if not self.settings.telegram_bot_token:
            raise ValueError("Cannot start Telegram bot: TELEGRAM_BOT_TOKEN is unset.")

        if self.dp is None:
            self.setup()

        self._is_polling = True
        logger.info("Starting outbound long polling for Telegram updates...")
        await self.dp.start_polling(self.bot)

    async def stop(self) -> None:
        """Stop polling and close the Telegram bot session."""
        if self._is_polling and self.dp:
            logger.info("Stopping Telegram dispatcher...")
            await self.dp.stop_polling()
            self._is_polling = False

        if self.bot:
            logger.info("Closing Telegram Bot session...")
            await self.bot.session.close()
