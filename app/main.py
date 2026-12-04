"""Application bootstrap and runtime entry point for Opportunity Scout.

Initializes configuration, logging, and in-memory runtime components
without persistent databases or external storage.
"""

from __future__ import annotations

import asyncio
import logging
import json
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
        self.task_manager.metrics = self.research_service.metrics
        self.task_manager.max_job_seconds = self.settings.research_job_deadline_seconds
        self.telegram_bot = TelegramBotClient(settings=self.settings, runtime=self)
        self._telegram_task: Optional[asyncio.Task[None]] = None
        self._maintenance_task: Optional[asyncio.Task[None]] = None
        self._is_running = False
        self._cleanup_incomplete = False
        self.cleanup_wait_seconds = 5.0
        self._owned_cleanup_tasks: dict[str, asyncio.Task] = {}

    async def _await_owned_cleanup(self, name, operation) -> None:
        """Bound waiting without abandoning a cancellation-resistant owner."""
        task = self._owned_cleanup_tasks.get(name)
        if task is None:
            task = asyncio.create_task(operation(), name=f"cleanup_{name}")
            self._owned_cleanup_tasks[name] = task
        done, _ = await asyncio.wait([task], timeout=self.cleanup_wait_seconds)
        if not done:
            self._cleanup_incomplete = True
            logger.warning("Cleanup owner %s remains active after bounded wait.", name)
            return
        self._owned_cleanup_tasks.pop(name, None)
        if task.cancelled() or task.exception() is not None:
            self._cleanup_incomplete = True
            logger.warning("Cleanup owner %s failed; resource retained for retry.", name)

    async def start(self) -> None:
        """Bootstrap the application and platform services."""
        if self._is_running:
            return
        if self.task_manager.closing:
            if self.task_manager.active_task_count or self._cleanup_incomplete:
                raise RuntimeError("Previous runtime cleanup incomplete; tasks retained")
            # An explicit restart gets fresh owners; closed discovery must not
            # silently reopen for callbacks arriving during shutdown.
            self.research_service = ResearchService(settings=self.settings)
            self.task_manager = InMemoryTaskManager(
                max_concurrent_jobs=self.settings.in_memory_max_concurrent_jobs,
                max_job_seconds=self.settings.research_job_deadline_seconds)
            self.task_manager.metrics = self.research_service.metrics
        self._is_running = True
        self._maintenance_task = asyncio.create_task(self._prune_rate_limits())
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

    async def _prune_rate_limits(self) -> None:
        """Periodically discard idle in-memory rate-limit buckets."""
        while True:
            await asyncio.sleep(60)
            await self.rate_limiter.prune_stale()

    async def stop(self) -> None:
        """Gracefully shut down active tasks and clear in-memory state."""
        if not self._is_running and not self._cleanup_incomplete:
            return

        logger.info("Graceful shutdown initiated. Stopping Telegram bot...")
        self._is_running = False
        self._cleanup_incomplete = False
        self.task_manager.stop_admission()
        if self._maintenance_task is not None:
            self._maintenance_task.cancel()
            await asyncio.wait([self._maintenance_task], timeout=self.cleanup_wait_seconds)
            if not self._maintenance_task.done():
                self._cleanup_incomplete = True
            else:
                try:
                    self._maintenance_task.result()
                except asyncio.CancelledError:
                    pass
                except Exception as err:
                    logger.warning("Maintenance failed before shutdown: %s", type(err).__name__)
                self._maintenance_task = None

        if self.telegram_bot:
            async def stop_platform():
                try:
                    await self.telegram_bot.stop(close_session=False)
                except TypeError:
                    await self.telegram_bot.stop()
            await self._await_owned_cleanup('telegram_stop', stop_platform)

        if self._telegram_task and not self._telegram_task.done():
            await asyncio.wait([self._telegram_task], timeout=self.cleanup_wait_seconds)
            if not self._telegram_task.done():
                self._telegram_task.cancel()
                await asyncio.wait([self._telegram_task], timeout=self.cleanup_wait_seconds)
            if not self._telegram_task.done():
                self._cleanup_incomplete = True
            elif not self._telegram_task.cancelled():
                self._telegram_task.exception()

        if self.telegram_bot and hasattr(self.telegram_bot, "close_session"):
            await self._await_owned_cleanup('telegram_session', self.telegram_bot.close_session)

        logger.info("Cancelling active in-memory research tasks...")
        await self.task_manager.cancel_all(timeout_seconds=self.cleanup_wait_seconds)
        logger.info("Closing research service AI and browser resources...")
        await self._await_owned_cleanup('research', self.research_service.close)
        await self.rate_limiter.reset()
        metrics = self.research_service.metrics
        if metrics.enabled:
            summary = {name: {k: v for k, v in row.items() if k != "samples"}
                       for name, row in metrics.snapshot().items()}
            logger.info("METRICS_SUMMARY %s", json.dumps(summary, sort_keys=True))
        if self.task_manager.active_task_count or self._cleanup_incomplete:
            self._cleanup_incomplete = True
            logger.warning("Application shutdown incomplete: %d owned research tasks retained.",
                           self.task_manager.active_task_count)
        else:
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
                    settings.gemini_api_key_fallback,
                    *settings.gemini_api_keys,
                    settings.groq_api_key,
                    settings.groq_api_key_fallback,
                    *settings.groq_api_keys,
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

    try:
        await runtime.start()
        # If no bot token is configured or aiogram is missing, exit cleanly
        if not settings.telegram_bot_token or not _HAS_AIOGRAM:
            logger.info("No credentials or aiogram available. Bootstrap check completed cleanly.")
            return

        signal_task = asyncio.create_task(stop_event.wait())
        try:
            waiting = {signal_task}
            if runtime._telegram_task is not None:
                waiting.add(runtime._telegram_task)
            maintenance_task = getattr(runtime, "_maintenance_task", None)
            if maintenance_task is not None:
                waiting.add(maintenance_task)
            done, _ = await asyncio.wait(waiting, return_when=asyncio.FIRST_COMPLETED)
            if maintenance_task in done and not stop_event.is_set():
                if maintenance_task.cancelled():
                    raise RuntimeError("Rate-limit maintenance was cancelled unexpectedly")
                maintenance_task.result()
                raise RuntimeError("Rate-limit maintenance exited unexpectedly")
            if runtime._telegram_task in done and not stop_event.is_set():
                if runtime._telegram_task.cancelled():
                    raise RuntimeError("Telegram polling was cancelled unexpectedly")
                runtime._telegram_task.result()
                raise RuntimeError("Telegram polling exited unexpectedly")
        finally:
            signal_task.cancel()
            try:
                await signal_task
            except asyncio.CancelledError:
                pass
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
