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
from app.runtime.in_memory_task_manager import InMemoryTaskManager
from app.runtime.rate_limiter import RateLimiter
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

        if not self.settings.telegram_bot_token:
            logger.warning(
                "TELEGRAM_BOT_TOKEN is not set. Bot polling will not start automatically."
            )

    async def stop(self) -> None:
        """Gracefully shut down active tasks and clear in-memory state."""
        if not self._is_running:
            return

        logger.info("Graceful shutdown initiated. Cancelling active in-memory tasks...")
        self._is_running = False
        await self.task_manager.cancel_all(timeout_seconds=5.0)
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

    # Wait for shutdown signal or exit if running in headless test/script mode
    try:
        # If no bot token is configured, exit cleanly after initialization check
        if not settings.telegram_bot_token:
            logger.info("No credentials provided. Bootstrap check successful.")
            await runtime.stop()
            return

        await stop_event.wait()
    finally:
        await runtime.stop()


def main() -> None:
    """Synchronous entry point."""
    asyncio.run(run_app())


if __name__ == "__main__":
    main()
