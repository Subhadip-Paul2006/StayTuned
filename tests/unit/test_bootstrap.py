"""Unit tests for app.main bootstrap and ApplicationRuntime (OS-001)."""

import pytest
from app.config.settings import Settings
from app.main import ApplicationRuntime


@pytest.mark.asyncio
async def test_runtime_lifecycle():
    settings = Settings(
        app_env="testing",
        in_memory_max_concurrent_jobs=2,
        in_memory_rate_limit_per_user_per_minute=3,
        telegram_bot_token=None,  # Headless mode
    )
    runtime = ApplicationRuntime(settings)

    await runtime.start()
    assert runtime._is_running is True
    assert runtime.task_manager.max_concurrent_jobs == 2

    # Verify no persistent DB or redis connections exist on runtime
    assert not hasattr(runtime, "database")
    assert not hasattr(runtime, "redis")
    assert not hasattr(runtime, "sqlite")

    await runtime.stop()
    assert runtime._is_running is False
