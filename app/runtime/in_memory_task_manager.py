"""In-memory task manager for bounded concurrency and lifecycle tracking.

Ensures that background and research tasks remain strictly in memory,
respect concurrency bounds, and clean up task references immediately upon completion.
"""

from __future__ import annotations

import asyncio
import logging
import time
from contextvars import ContextVar
from app.runtime.metrics import Metrics, record, stage

request_deadline: ContextVar[float | None] = ContextVar("request_deadline", default=None)
from typing import Any, Awaitable, Callable, Dict, Optional

logger = logging.getLogger("opportunity_scout.runtime.task_manager")


class TaskManagerError(RuntimeError):
    """Raised when task concurrency or management invariants are violated."""


class InMemoryTaskManager:
    """Bounded, in-memory task manager for asynchronous request execution."""

    def __init__(self, max_concurrent_jobs: int = 3, max_pending_jobs: int | None = None, max_queue_wait_seconds: float = 10.0, max_job_seconds: float = 45.0) -> None:
        self.metrics = Metrics(False)
        self.max_job_seconds = max_job_seconds
        self.running_count = 0
        self.max_concurrent_jobs = max_concurrent_jobs
        self.max_pending_jobs = max_concurrent_jobs if max_pending_jobs is None else max(0, max_pending_jobs)
        self.max_queue_wait_seconds = max_queue_wait_seconds
        self._semaphore = asyncio.Semaphore(max_concurrent_jobs)
        self._active_tasks: Dict[str, asyncio.Task[Any]] = {}
        self._lock = asyncio.Lock()
        self.closing = False

    def stop_admission(self) -> None:
        """Close admission before shutdown awaits any external owner."""
        self.closing = True

    async def spawn_task(
        self,
        request_id: str,
        coro_func: Callable[..., Awaitable[Any]],
        *args: Any,
        deadline_at: float | None = None,
        on_queue_expired: Callable[[], Awaitable[None]] | None = None,
        on_job_expired: Callable[[], Awaitable[None]] | None = None,
        **kwargs: Any,
    ) -> asyncio.Task[Any]:
        """Wrap and spawn an async coroutine within concurrency and tracking bounds."""
        self.metrics.record("jobs.requested")
        async with self._lock:
            if self.closing:
                self.metrics.record("jobs.rejected")
                raise TaskManagerError("Research runtime is shutting down")
            if request_id in self._active_tasks:
                raise TaskManagerError(f"Task with request_id '{request_id}' is already running.")
            if len(self._active_tasks) >= self.max_concurrent_jobs + self.max_pending_jobs:
                self.metrics.record("jobs.rejected")
                raise TaskManagerError("Research queue is full")

            task = asyncio.create_task(
                self._run_with_semaphore(request_id, coro_func, min(deadline_at or float("inf"), time.monotonic() + self.max_job_seconds), on_queue_expired, on_job_expired, *args, **kwargs),
                name=f"task_{request_id}",
            )
            self._active_tasks[request_id] = task

        # Attach completion callback to remove task reference immediately without spawning untracked tasks
        def _cleanup_done(done_task: asyncio.Task[Any]) -> None:
            if self._active_tasks.get(request_id) is done_task:
                self._active_tasks.pop(request_id, None)

        task.add_done_callback(_cleanup_done)
        return task

    async def _run_with_semaphore(
        self,
        request_id: str,
        coro_func: Callable[..., Awaitable[Any]],
        deadline: float,
        on_queue_expired: Callable[[], Awaitable[None]] | None,
        on_job_expired: Callable[[], Awaitable[None]] | None,
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        token = request_deadline.set(deadline)
        try:
            started = time.monotonic()
            await asyncio.wait_for(self._semaphore.acquire(), timeout=min(self.max_queue_wait_seconds, max(0, deadline-time.monotonic())))
            self.metrics.record("stage.admission.seconds", time.monotonic()-started)
            self.running_count += 1
            self.metrics.record("jobs.admitted")
            self.metrics.record("jobs.active", self.running_count)
            self.metrics.record("jobs.pending", max(0, len(self._active_tasks)-self.running_count))
        except BaseException as err:
            request_deadline.reset(token)
            if isinstance(err, TimeoutError):
                self.metrics.record("jobs.rejected")
                if on_queue_expired is not None:
                    async with asyncio.timeout(2):
                        await on_queue_expired()
                raise TaskManagerError("Research queue wait expired") from err
            raise
        try:
            async with asyncio.timeout_at(deadline):
                result = await coro_func(*args, **kwargs)
                self.metrics.record("jobs.completed")
                return result
        except asyncio.CancelledError:
            self.metrics.record("jobs.cancelled")
            logger.info("Task %s was cancelled.", request_id)
            raise
        except Exception as err:
            if isinstance(err, TimeoutError) and on_job_expired is not None:
                async with asyncio.timeout(2):
                    await on_job_expired()
            logger.error("Task %s failed: %s", request_id, type(err).__name__)
            raise
        finally:
            self.running_count -= 1
            self.metrics.record("jobs.active", self.running_count)
            self.metrics.record("jobs.pending", max(0, len(self._active_tasks)-self.running_count-1))
            self._semaphore.release()
            request_deadline.reset(token)

    async def _remove_task(self, request_id: str) -> None:
        async with self._lock:
            self._active_tasks.pop(request_id, None)

    async def cancel_task(self, request_id: str) -> bool:
        """Cancel an active task by request_id."""
        async with self._lock:
            task = self._active_tasks.get(request_id)
            if task and not task.done():
                task.cancel()
                return True
            return False

    async def cancel_all(self, timeout_seconds: float = 5.0) -> None:
        """Cancel all running tasks and wait for them to finish within a timeout."""
        async with self._lock:
            tasks = [t for t in self._active_tasks.values() if not t.done()]
            for t in tasks:
                t.cancel()

        if tasks:
            _, pending = await asyncio.wait(tasks, timeout=timeout_seconds)
            if pending:
                logger.warning(
                    "Timed out waiting for %d task(s) to cancel after %.1fs.",
                    len(pending),
                    timeout_seconds,
                )
        async with self._lock:
            for req_id, t in list(self._active_tasks.items()):
                if t.done():
                    self._active_tasks.pop(req_id, None)

    @property
    def active_task_count(self) -> int:
        """Return the number of currently tracked active tasks."""
        return len(self._active_tasks)
