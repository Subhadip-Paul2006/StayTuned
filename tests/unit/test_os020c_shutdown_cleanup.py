"""Regression tests for clean Telegram polling, aiohttp ClientSession, and Playwright shutdown."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.config.settings import Settings
from app.main import ApplicationRuntime
from app.platforms.telegram.client import TelegramBotClient
from app.research.browser.playwright_client import PlaywrightClient


@pytest.mark.asyncio
async def test_telegram_start_polling_disables_signals_and_auto_close() -> None:
    settings = Settings(telegram_bot_token="123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11")
    client = TelegramBotClient(settings=settings)
    client.bot = MagicMock()
    client.dp = MagicMock()
    client.dp.start_polling = AsyncMock()
    client.verify_identity = AsyncMock(return_value="test_bot")  # type: ignore[method-assign]

    await client.start()

    client.dp.start_polling.assert_awaited_once_with(
        client.bot,
        handle_signals=False,
        close_bot_session=False,
    )


@pytest.mark.asyncio
async def test_runtime_stop_awaits_polling_task_before_closing_session() -> None:
    events: list[str] = []

    settings = Settings(telegram_bot_token="123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11")
    runtime = ApplicationRuntime(settings=settings)

    polling_released = asyncio.Event()

    async def fake_start() -> None:
        await polling_released.wait()
        events.append("polling_task_exited")

    async def fake_stop(close_session: bool = True) -> None:
        events.append(f"stop_polling(close_session={close_session})")
        polling_released.set()

    async def fake_close_session() -> None:
        events.append("close_session")

    runtime.telegram_bot = MagicMock()
    runtime.telegram_bot.stop = AsyncMock(side_effect=fake_stop)
    runtime.telegram_bot.close_session = AsyncMock(side_effect=fake_close_session)
    runtime.research_service = MagicMock()
    runtime.research_service.close = AsyncMock(side_effect=lambda: events.append("research_service_close"))

    runtime._is_running = True
    runtime._telegram_task = asyncio.create_task(fake_start())
    await asyncio.sleep(0)

    await runtime.stop()

    assert events == [
        "stop_polling(close_session=False)",
        "polling_task_exited",
        "close_session",
        "research_service_close",
    ]


@pytest.mark.asyncio
async def test_telegram_client_stop_closes_session_when_called_directly() -> None:
    settings = Settings(telegram_bot_token="123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11")
    client = TelegramBotClient(settings=settings)
    client._is_polling = True
    client.dp = MagicMock()
    client.dp.stop_polling = AsyncMock()
    client.dp.sub_routers = []
    mock_session = MagicMock()
    mock_session.close = AsyncMock()
    client.bot = MagicMock(session=mock_session)

    await client.stop()

    client.dp.stop_polling.assert_awaited_once()
    mock_session.close.assert_awaited_once()
    assert client.bot is None


@pytest.mark.asyncio
async def test_playwright_client_close_drains_cleanly() -> None:
    pw_client = PlaywrightClient(settings=Settings())
    pw_client._browser = MagicMock()
    pw_client._browser.close = AsyncMock()
    pw_client._pw = MagicMock()
    pw_client._pw.stop = AsyncMock()

    await pw_client.close()

    assert pw_client._browser is None
    assert pw_client._pw is None


@pytest.mark.asyncio
async def test_runtime_maintenance_prunes_and_stops() -> None:
    runtime = ApplicationRuntime(settings=Settings())
    runtime.telegram_bot = MagicMock()
    runtime.telegram_bot.stop = AsyncMock()
    runtime.telegram_bot.close_session = AsyncMock()
    runtime.research_service = MagicMock()
    runtime.research_service.close = AsyncMock()
    runtime.rate_limiter = MagicMock()
    runtime.rate_limiter.prune_stale = AsyncMock()
    runtime.rate_limiter.reset = AsyncMock()
    runtime._is_running = True
    runtime._maintenance_task = asyncio.create_task(runtime._prune_rate_limits())
    await asyncio.sleep(0)
    assert not runtime._maintenance_task.done()
    await runtime.stop()
    assert runtime._maintenance_task is None
    runtime.rate_limiter.reset.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_app_reports_unexpected_polling_exit(monkeypatch) -> None:
    import app.main as main_module

    stopped = False

    class FakeRuntime:
        def __init__(self, settings):
            self._telegram_task = None

        async def start(self):
            async def polling():
                raise RuntimeError("synthetic polling failure")
            self._telegram_task = asyncio.create_task(polling())

        async def stop(self):
            nonlocal stopped
            stopped = True

    monkeypatch.setattr(main_module, "get_settings", lambda: Settings(telegram_bot_token="synthetic-token"))
    monkeypatch.setattr(main_module, "_HAS_AIOGRAM", True)
    monkeypatch.setattr(main_module, "ApplicationRuntime", FakeRuntime)
    monkeypatch.setattr(main_module, "setup_logging", lambda **kwargs: None)
    with pytest.raises(RuntimeError, match="synthetic polling failure"):
        await main_module.run_app()
    assert stopped


@pytest.mark.asyncio
async def test_run_app_cleans_up_after_startup_failure(monkeypatch) -> None:
    import app.main as main_module
    stopped = False

    class FakeRuntime:
        def __init__(self, settings):
            pass
        async def start(self):
            raise RuntimeError("synthetic startup failure")
        async def stop(self):
            nonlocal stopped
            stopped = True

    monkeypatch.setattr(main_module, "get_settings", lambda: Settings(telegram_bot_token="synthetic-token"))
    monkeypatch.setattr(main_module, "_HAS_AIOGRAM", True)
    monkeypatch.setattr(main_module, "ApplicationRuntime", FakeRuntime)
    monkeypatch.setattr(main_module, "setup_logging", lambda **kwargs: None)
    with pytest.raises(RuntimeError, match="synthetic startup failure"):
        await main_module.run_app()
    assert stopped


@pytest.mark.asyncio
async def test_runtime_repeated_start_stop_does_not_leak_maintenance_task() -> None:
    runtime = ApplicationRuntime(settings=Settings(telegram_bot_token=None))
    await runtime.start()
    first = runtime._maintenance_task
    await runtime.start()
    assert runtime._maintenance_task is first
    await runtime.stop()
    assert first.done()
    assert runtime._maintenance_task is None
    await runtime.start()
    assert runtime._maintenance_task is not first
    await runtime.stop()
    assert runtime._maintenance_task is None


@pytest.mark.asyncio
async def test_run_app_reports_maintenance_failure(monkeypatch) -> None:
    import app.main as main_module
    stopped = False

    class FakeRuntime:
        def __init__(self, settings):
            self._telegram_task = None
            self._maintenance_task = None
        async def start(self):
            async def polling():
                await asyncio.Event().wait()
            async def maintenance():
                raise RuntimeError("synthetic maintenance failure")
            self._telegram_task = asyncio.create_task(polling())
            self._maintenance_task = asyncio.create_task(maintenance())
        async def stop(self):
            nonlocal stopped
            stopped = True
            self._telegram_task.cancel()
            await asyncio.gather(self._telegram_task, return_exceptions=True)

    monkeypatch.setattr(main_module, "get_settings", lambda: Settings(telegram_bot_token="synthetic-token"))
    monkeypatch.setattr(main_module, "_HAS_AIOGRAM", True)
    monkeypatch.setattr(main_module, "ApplicationRuntime", FakeRuntime)
    monkeypatch.setattr(main_module, "setup_logging", lambda **kwargs: None)
    with pytest.raises(RuntimeError, match="synthetic maintenance failure"):
        await main_module.run_app()
    assert stopped
