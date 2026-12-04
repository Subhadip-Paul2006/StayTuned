"""Telegram Bot API client initialization and dispatcher lifecycle."""

from __future__ import annotations

import logging
from typing import Any, Optional

from app.config.settings import Settings, get_settings
from app.platforms.common.interfaces import PlatformBot

logger = logging.getLogger("opportunity_scout.telegram.client")

try:
    from aiogram import Bot, Dispatcher, Router
    from aiogram.fsm.storage.memory import MemoryStorage, SimpleEventIsolation
    _HAS_AIOGRAM = True
except ImportError:
    _HAS_AIOGRAM = False

from app.platforms.telegram.middlewares import CallbackDiagnosticsMiddleware


class TelegramBotClient(PlatformBot):
    """aiogram 3 bot client using strictly in-memory FSM storage."""

    def __init__(self, settings: Optional[Settings] = None, runtime: Any = None) -> None:
        self.settings = settings or get_settings()
        self.runtime = runtime
        self.bot: Any = None
        self.dp: Any = None
        self._is_polling = False
        self.bot_user: Any = None
        self.verified_username: Optional[str] = None

    async def verify_identity(self) -> Optional[str]:
        """Automatically retrieve and verify the bot's public username via Telegram getMe API.

        Uses TELEGRAM_BOT_TOKEN as the single server-side bot credential without requiring
        a manual TELEGRAM_BOT_USERNAME environment variable.
        """
        if not self.bot:
            return None
        try:
            if hasattr(self.bot, "get_me"):
                me = await self.bot.get_me()
                self.bot_user = me
                self.verified_username = getattr(me, "username", None)
                if self.verified_username:
                    if not self.settings.telegram_bot_username:
                        self.settings.telegram_bot_username = self.verified_username
                    logger.info(
                        "Verified public Telegram bot identity via getMe: @%s (id=%s, first_name=%s)",
                        self.verified_username,
                        getattr(me, "id", "unknown"),
                        getattr(me, "first_name", ""),
                    )
                return self.verified_username
        except Exception as err:
            logger.error("Failed to verify Telegram bot identity via getMe: %s", err)
            raise
        return None

    def setup(self) -> None:
        """Initialize Bot, Dispatcher with MemoryStorage, and register all routers."""
        if not _HAS_AIOGRAM:
            logger.warning("aiogram is not installed in the current environment.")
            return

        token = self.settings.telegram_bot_token
        if not token:
            logger.warning("TELEGRAM_BOT_TOKEN is not configured.")
            return

        self.bot = Bot(token=token)
        # Strictly MemoryStorage — zero Redis / SQLite FSM persistence
        self.dp = Dispatcher(storage=MemoryStorage(), events_isolation=SimpleEventIsolation())
        if self.runtime:
            self.dp["runtime"] = self.runtime

        # Attach outer diagnostic middleware to track latency and routing
        self.dp.callback_query.outer_middleware(CallbackDiagnosticsMiddleware())

        from app.platforms.telegram.handlers.hackathon_filters import AbandonFilterMenu
        self.dp.callback_query.outer_middleware(AbandonFilterMenu())

        # Register functional Telegram routers in priority order
        from app.platforms.telegram.handlers import (
            categories,
            hackathon_filters,
            filters,
            menu,
            research,
            sources,
            start,
        )

        for mod, name in [
            (start, "start"),
            (menu, "menu"),
            (filters, "filters"),
            (sources, "sources"),
            (hackathon_filters, "hackathon_filters"),
            (research, "research"),
            (categories, "categories"),
        ]:
            router_obj = getattr(mod, "router", None)
            if router_obj:
                router_obj._parent_router = None
                self.dp.include_router(router_obj)
                logger.debug("Registered Telegram router: %s", name)

        # Fallback router for unhandled callbacks — strictly registered as a sub-router
        # and included LAST so it never intercepts valid callbacks
        fallback_router = Router(name="fallback")

        async def fallback_callback(callback_query: Any) -> None:
            cb_data = getattr(callback_query, "data", "unknown")
            logger.info("FALLBACK_CALLBACK_TRIGGERED: data=%s", cb_data)
            try:
                await callback_query.answer(
                    "⚠️ This action is expired or unrecognized. Send /start to open the main menu.",
                    show_alert=True,
                )
            except Exception as err:
                logger.debug("Could not answer fallback callback: %s", err)

        fallback_router.callback_query.register(fallback_callback)
        self.dp.include_router(fallback_router)
        logger.info("Telegram Bot client, routers, and fallback successfully configured.")

    async def start(self) -> None:
        """Start long-polling if token and aiogram are available."""
        if not _HAS_AIOGRAM:
            raise RuntimeError("Cannot start Telegram bot: aiogram is not installed.")

        if not self.settings.telegram_bot_token:
            raise ValueError("Cannot start Telegram bot: TELEGRAM_BOT_TOKEN is unset.")

        if self.dp is None:
            self.setup()

        # Automatically verify bot credentials and retrieve public username via getMe
        await self.verify_identity()

        self._is_polling = True
        logger.info(
            "Starting outbound long polling for Telegram updates (public bot: @%s)...",
            self.verified_username or self.settings.telegram_bot_username or "public",
        )
        await self.dp.start_polling(
            self.bot,
            handle_signals=False,
            close_bot_session=False,
        )

    async def stop(self, close_session: bool = True) -> None:
        """Stop polling and optionally close the Telegram bot session."""
        from app.platforms.telegram.handlers.hackathon_filters import close_sessions
        await close_sessions()
        from app.platforms.telegram.handlers.research import clear_page_cache
        clear_page_cache()
        try:
            if self._is_polling and self.dp:
                logger.info("Stopping Telegram dispatcher...")
                await self.dp.stop_polling()
        except Exception as err:
            logger.warning("Error stopping dispatcher: %s", err)
        finally:
            self._is_polling = False
            if self.dp:
                for sub in getattr(self.dp, "sub_routers", []):
                    try:
                        sub._parent_router = None
                    except Exception:
                        pass
            if close_session:
                await self.close_session()

    async def close_session(self) -> None:
        """Close the Telegram bot aiohttp session cleanly after polling has stopped."""
        if self.bot and hasattr(self.bot, "session") and self.bot.session is not None:
            try:
                logger.info("Closing Telegram Bot session...")
                await self.bot.session.close()
            except Exception as err:
                logger.warning("Error closing bot session: %s", err)
            finally:
                self.bot = None
