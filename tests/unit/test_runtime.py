"""Unit tests for app.runtime modules (OS-001)."""

import asyncio
import pytest
from app.runtime.cleanup import cleanup_request
from app.runtime.in_memory_task_manager import InMemoryTaskManager, TaskManagerError
from app.runtime.rate_limiter import RateLimiter
from app.runtime.request_context import RequestContext


def test_request_context_creation(tmp_path):
    ctx = RequestContext(
        platform="telegram",
        user_id="user_123",
        chat_id="chat_456",
        category="hackathons",
        temp_dir=tmp_path,
    )
    assert ctx.request_id is not None
    assert ctx.platform == "telegram"
    assert ctx.is_cancelled is False

    ctx.cancel()
    assert ctx.is_cancelled is True

    repr_str = repr(ctx)
    assert "hackathons" in repr_str
    # Raw user query should not leak into repr
    assert "user_123" not in repr_str


def test_cleanup_request(tmp_path):
    scratch_file = tmp_path / "scratch.txt"
    scratch_file.write_text("temporary DOM data")

    ctx = RequestContext(
        temp_dir=tmp_path,
        custom_urls=["https://example.com"],
        metadata={"key": "val"},
    )
    cleanup_request(ctx)

    assert not tmp_path.exists()
    assert len(ctx.custom_urls) == 0
    assert len(ctx.metadata) == 0
    assert ctx.temp_dir is None


@pytest.mark.asyncio
async def test_rate_limiter():
    limiter = RateLimiter(max_requests_per_minute=2, window_seconds=1.0)

    # First 2 allowed
    assert await limiter.is_allowed("user_a") is True
    assert await limiter.is_allowed("user_a") is True

    # 3rd disallowed
    assert await limiter.is_allowed("user_a") is False

    # user_b is isolated
    assert await limiter.is_allowed("user_b") is True

    # After waiting, user_a should be allowed again
    await asyncio.sleep(1.05)
    assert await limiter.is_allowed("user_a") is True

    # Pruning
    pruned = await limiter.prune_stale(max_idle_seconds=0.5)
    assert pruned >= 1


@pytest.mark.asyncio
async def test_task_manager_concurrency():
    manager = InMemoryTaskManager(max_concurrent_jobs=2)

    active_concurrent = 0
    max_observed = 0

    async def sample_job(duration: float):
        nonlocal active_concurrent, max_observed
        active_concurrent += 1
        if active_concurrent > max_observed:
            max_observed = active_concurrent
        await asyncio.sleep(duration)
        active_concurrent -= 1
        return "done"

    t1 = await manager.spawn_task("req_1", sample_job, 0.1)
    t2 = await manager.spawn_task("req_2", sample_job, 0.1)
    t3 = await manager.spawn_task("req_3", sample_job, 0.1)

    assert manager.active_task_count >= 1

    await asyncio.gather(t1, t2, t3)

    assert max_observed <= 2
    # Yield control to let done_callbacks execute
    await asyncio.sleep(0.05)
    assert manager.active_task_count == 0


@pytest.mark.asyncio
async def test_task_manager_cancellation():
    manager = InMemoryTaskManager(max_concurrent_jobs=2)

    async def long_job():
        await asyncio.sleep(10.0)

    task = await manager.spawn_task("req_cancel", long_job)
    cancelled = await manager.cancel_task("req_cancel")
    assert cancelled is True

    with pytest.raises(asyncio.CancelledError):
        await task
