"""In-memory task manager for bounded concurrency and lifecycle tracking.

Ensures that background and research tasks remain strictly in memory,
respect concurrency bounds, and clean up task references immediately upon completion.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Awaitable, Callable, Dict, Optional

logger = logging.getLogger("opportunity_scout.runtime.task_manager")


class TaskManagerError(RuntimeError):
    """Raised when task concurrency or management invariants are violated."""


class InMemoryTaskManager:
    """Bounded, in-memory task manager for asynchronous request execution."""

    def __init__(self, max_concurrent_jobs: int = 3) -> None:
        self.max_concurrent_jobs = max_concurrent_jobs
        self._semaphore = asyncio.Semaphore(max_concurrent_jobs)
        self._active_tasks: Dict[str, asyncio.Task[Any]] = {}
        self._lock = asyncio.Lock()

    async def spawn_task(
        self,
        request_id: str,
        coro_func: Callable[..., Awaitable[Any]],
        *args: Any,
        **kwargs: Any,
    ) -> asyncio.Task[Any]:
        """Wrap and spawn an async coroutine within concurrency and tracking bounds."""
        async with self._lock:
            if request_id in self._active_tasks:
                raise TaskManagerError(f"Task with request_id '{request_id}' is already running.")

            task = asyncio.create_task(
                self._run_with_semaphore(request_id, coro_func, *args, **kwargs),
                name=f"task_{request_id}",
            )
            self._active_tasks[request_id] = task

        # Attach completion callback to remove task reference immediately
        task.add_done_callback(lambda t: asyncio.create_task(self._remove_task(request_id)))
        return task

    async def _run_with_semaphore(
        self,
        request_id: str,
        coro_func: Callable[..., Awaitable[Any]],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        async with self._semaphore:
            try:
                return await coro_func(*args, **kwargs)
            except asyncio.CancelledError:
                logger.info("Task %s was cancelled.", request_id)
                raise
            except Exception as err:
                logger.error("Task %s failed: %s", request_id, type(err).__name__)
                raise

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
            await asyncio.wait(tasks, timeout=timeout_seconds)

    @property
    def active_task_count(self) -> int:
        """Return the number of currently tracked active tasks."""
        return len(self._active_tasks)
