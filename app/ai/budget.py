"""Volatile in-memory process-wide AI request budget and telemetry counters (OS-018)."""

from __future__ import annotations

import threading
from typing import Dict, Optional


class GlobalAIBudget:
    """Thread-safe, volatile in-memory AI budget shared across all jobs and categories.

    Strictly adheres to zero-persistence invariants: state lives only in RAM.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.attempted: int = 0
        self.successful: int = 0
        self.failed: int = 0
        self.cancelled: int = 0
        self.skipped: int = 0

    def try_acquire(self, max_requests_per_process: int) -> bool:
        """Attempt to reserve one AI request slot from the global process budget."""
        with self._lock:
            if max_requests_per_process <= 0 or self.attempted >= max_requests_per_process:
                self.skipped += 1
                return False
            self.attempted += 1
            return True

    def record_success(self) -> None:
        with self._lock:
            self.successful += 1

    def record_failure(self) -> None:
        with self._lock:
            self.failed += 1

    def record_cancelled(self) -> None:
        with self._lock:
            self.cancelled += 1

    def record_skipped(self) -> None:
        with self._lock:
            self.skipped += 1

    def snapshot(self) -> Dict[str, int]:
        with self._lock:
            return {
                "attempted": self.attempted,
                "successful": self.successful,
                "failed": self.failed,
                "cancelled": self.cancelled,
                "skipped": self.skipped,
            }

    def reset(self) -> None:
        with self._lock:
            self.attempted = 0
            self.successful = 0
            self.failed = 0
            self.cancelled = 0
            self.skipped = 0


_GLOBAL_AI_BUDGET: Optional[GlobalAIBudget] = None


def get_global_ai_budget() -> GlobalAIBudget:
    """Return the process-wide volatile GlobalAIBudget singleton."""
    global _GLOBAL_AI_BUDGET
    if _GLOBAL_AI_BUDGET is None:
        _GLOBAL_AI_BUDGET = GlobalAIBudget()
    return _GLOBAL_AI_BUDGET
