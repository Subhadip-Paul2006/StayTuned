"""Bounded admission and queue-age regressions."""

import asyncio
import pytest

from app.runtime.in_memory_task_manager import InMemoryTaskManager, TaskManagerError


@pytest.mark.asyncio
async def test_full_queue_rejects_without_starting_extra_job():
    manager = InMemoryTaskManager(max_concurrent_jobs=1, max_pending_jobs=1)
    gate = asyncio.Event()
    async def job():
        await gate.wait()
    first = await manager.spawn_task("first", job)
    second = await manager.spawn_task("second", job)
    with pytest.raises(TaskManagerError, match="queue is full"):
        await manager.spawn_task("third", job)
    gate.set()
    await asyncio.gather(first, second)


@pytest.mark.asyncio
async def test_pending_job_expires_without_running():
    manager = InMemoryTaskManager(max_concurrent_jobs=1, max_pending_jobs=1, max_queue_wait_seconds=0.02)
    gate = asyncio.Event()
    ran = False
    async def slow():
        await gate.wait()
    async def pending():
        nonlocal ran
        ran = True
    first = await manager.spawn_task("first", slow)
    second = await manager.spawn_task("second", pending)
    with pytest.raises(TaskManagerError, match="wait expired"):
        await second
    assert not ran
    gate.set()
    await first


@pytest.mark.asyncio
async def test_duplicate_request_admission_is_atomic():
    manager = InMemoryTaskManager(max_concurrent_jobs=1)
    gate = asyncio.Event()
    async def job():
        await gate.wait()
    first = await manager.spawn_task("same", job)
    with pytest.raises(TaskManagerError, match="already running"):
        await manager.spawn_task("same", job)
    gate.set()
    await first


@pytest.mark.asyncio
async def test_concurrent_telegram_callbacks_reserve_before_rate_wait():
    from unittest.mock import AsyncMock, MagicMock
    from app.platforms.common.response_models import ResearchResponse
    from app.platforms.telegram.handlers.research import handle_trigger_research, _ACTIVE_USER_JOBS
    _ACTIVE_USER_JOBS.clear()
    entered = asyncio.Event()
    release = asyncio.Event()
    async def slow_admission(_user):
        entered.set()
        await release.wait()
        return True
    runtime = MagicMock()
    runtime.rate_limiter.is_allowed = AsyncMock(side_effect=slow_admission)
    runtime.research_service.execute_research = AsyncMock(return_value=ResearchResponse(
        request_id="r", category="competitions", opportunities=[]))
    def callback():
        cb = AsyncMock()
        cb.data = "cat:competitions"
        cb.from_user = MagicMock(id=7)
        cb.message.chat = MagicMock(id=8)
        return cb
    first = callback()
    second = callback()
    task = asyncio.create_task(handle_trigger_research(first, runtime=runtime))
    await entered.wait()
    await handle_trigger_research(second, runtime=runtime)
    second.answer.assert_awaited_once()
    assert runtime.rate_limiter.is_allowed.await_count == 1
    release.set()
    await task
    assert runtime.research_service.execute_research.await_count == 1
    _ACTIVE_USER_JOBS.clear()
