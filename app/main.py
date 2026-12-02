"""Application bootstrap and runtime entry point for Opportunity Scout.

Initializes configuration, logging, and in-memory runtime components
without persistent databases or external storage.
"""

from __future__ import annotations

import asyncio
import logging
import signal
from typing import Optional

from app.config.settings import ConfigurationError, Settings, get_settings
from app.platforms.telegram.client import TelegramBotClient, _HAS_AIOGRAM
from app.runtime.in_memory_task_manager import InMemoryTaskManager
from app.runtime.rate_limiter import RateLimiter
from app.services.research_service import ResearchService
from app.utils.logging_config import setup_logging

logger = logging.getLogger("opportunity_scout.main")


class ApplicationRuntime:
    """Manages the in-memory stateless lifecycle of the Opportunity Scout application."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()
        self.task_manager = InMemoryTaskManager(
            max_concurrent_jobs=self.settings.in_memory_max_concurrent_jobs
        )
        self.rate_limiter = RateLimiter(
            max_requests_per_minute=self.settings.in_memory_rate_limit_per_user_per_minute
        )
        self.research_service = ResearchService(settings=self.settings)
        self.telegram_bot = TelegramBotClient(settings=self.settings, runtime=self)
        self._telegram_task: Optional[asyncio.Task[None]] = None
        self._is_running = False

    async def start(self) -> None:
        """Bootstrap the application and platform services."""
        self._is_running = True
        logger.info(
            "Opportunity Scout application starting in %s mode (timezone: %s).",
            self.settings.app_env,
            self.settings.app_timezone,
        )
        logger.info(
            "Stateless runtime active: max_concurrent_jobs=%d, user_rate_limit=%d/min.",
            self.settings.in_memory_max_concurrent_jobs,
            self.settings.in_memory_rate_limit_per_user_per_minute,
        )
        diag = self.settings.get_credential_diagnostics()
        logger.info(
            "AI credential diagnostics: groq_slots=%d active_slot=%s legacy=%s, gemini_slots=%d active_slot=%s legacy=%s, enabled_providers=%s.",
            diag["groq"]["configured_slots"],
            diag["groq"]["active_slot_number"],
            diag["groq"]["using_legacy_config"],
            diag["gemini"]["configured_slots"],
            diag["gemini"]["active_slot_number"],
            diag["gemini"]["using_legacy_config"],
            diag["enabled_providers"],
        )

        token = self.settings.telegram_bot_token
        if not token:
            logger.info("TELEGRAM_BOT_TOKEN is not set. Telegram bot polling will not start.")
            return

        if not _HAS_AIOGRAM:
            logger.warning("aiogram is not installed. Telegram bot polling cannot start.")
            return

        # Start Telegram bot polling as a managed task
        logger.info("Starting Telegram bot client...")
        self.telegram_bot.setup()
        self._telegram_task = asyncio.create_task(self.telegram_bot.start())

    async def stop(self) -> None:
        """Gracefully shut down active tasks and clear in-memory state."""
        if not self._is_running:
            return

        logger.info("Graceful shutdown initiated. Stopping Telegram bot...")
        self._is_running = False

        if self.telegram_bot:
            try:
                try:
                    await self.telegram_bot.stop(close_session=False)
                except TypeError:
                    await self.telegram_bot.stop()
            except Exception as err:
                logger.warning("Error stopping Telegram bot: %s", err)

        if self._telegram_task and not self._telegram_task.done():
            try:
                await asyncio.wait_for(self._telegram_task, timeout=5.0)
            except asyncio.TimeoutError:
                self._telegram_task.cancel()
                try:
                    await self._telegram_task
                except (asyncio.CancelledError, Exception):
                    pass
            except (asyncio.CancelledError, Exception):
                pass

        if self.telegram_bot and hasattr(self.telegram_bot, "close_session"):
            try:
                await self.telegram_bot.close_session()
            except Exception as err:
                logger.warning("Error closing Telegram bot session: %s", err)

        logger.info("Cancelling active in-memory research tasks...")
        await self.task_manager.cancel_all(timeout_seconds=5.0)
        logger.info("Closing research service AI and browser resources...")
        try:
            await self.research_service.close()
        except Exception as err:
            logger.warning("Error closing research service resources: %s", err)
        await self.rate_limiter.reset()
        logger.info("Application shutdown complete. Zero persisted data.")


async def run_app() -> None:
    """Main async application entry point."""
    try:
        settings = get_settings()
        setup_logging(
            log_level=settings.log_level,
            log_persist_to_file=settings.log_persist_to_file,
            sensitive_tokens=[
                t
                for t in [
                    settings.telegram_bot_token,
                    settings.gemini_api_key,
                    settings.discord_bot_token,
                ]
                if t
            ],
        )
    except ConfigurationError as err:
        print(f"Configuration Error: {err}")
        return

    runtime = ApplicationRuntime(settings)
    loop = asyncio.get_running_loop()

    stop_event = asyncio.Event()

    def handle_signal() -> None:
        logger.info("Shutdown signal received.")
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, handle_signal)
        except (NotImplementedError, AttributeError):
            # Windows signal handler limitations
            pass

    await runtime.start()

    try:
        # If no bot token is configured or aiogram is missing, exit cleanly
        if not settings.telegram_bot_token or not _HAS_AIOGRAM:
            logger.info("No credentials or aiogram available. Bootstrap check completed cleanly.")
            return

        await stop_event.wait()
    except (asyncio.CancelledError, KeyboardInterrupt):
        logger.info("Shutdown requested via user signal.")
    finally:
        await runtime.stop()
        # Allow Windows ProactorEventLoop pipe/subprocess transports and aiohttp SSL
        # close callbacks to drain before asyncio.run() closes the event loop.
        await asyncio.sleep(0.1)


def main() -> int:
    """Synchronous entry point with clean shutdown handling."""
    try:
        asyncio.run(run_app())
        return 0
    except (KeyboardInterrupt, SystemExit):
        # Graceful, clean shutdown on Windows / POSIX Ctrl+C with zero traceback
        return 0
    except Exception as err:
        logger.critical("Fatal application error: %s", err, exc_info=True)
        return 1
