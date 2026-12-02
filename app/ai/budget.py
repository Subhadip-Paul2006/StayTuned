"""Volatile in-memory process-wide AI request and token budget manager (OS-018, OS-020)."""

from __future__ import annotations

import asyncio
import threading
from typing import Any, Dict, Optional

from app.ai.providers.base import ProviderUsage


class GlobalAIBudget:
    """Thread-safe, volatile in-memory AI budget shared across all providers, jobs, and users.

    Strictly adheres to zero-persistence invariants: state lives only in RAM.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.attempted: int = 0
        self.successful: int = 0
        self.failed: int = 0
        self.cancelled: int = 0
        self.rejected_by_budget: int = 0
        self.input_tokens: int = 0
        self.output_tokens: int = 0
        self.total_tokens: int = 0
        self.usage_available: bool = False
        self.per_provider: Dict[str, Dict[str, Any]] = {}
        self._concurrency_limit: int = 1
        self._async_sem: Optional[asyncio.Semaphore] = None

    @property
    def skipped(self) -> int:
        return self.rejected_by_budget

    def get_semaphore(self, max_concurrent: int = 1) -> asyncio.Semaphore:
        limit = max(1, int(max_concurrent))
        if self._async_sem is None or self._concurrency_limit != limit:
            self._concurrency_limit = limit
            self._async_sem = asyncio.Semaphore(limit)
        return self._async_sem

    def _ensure_provider(self, provider_name: str) -> Dict[str, Any]:
        key = (provider_name or "unknown").strip().lower()
        entry = self.per_provider.get(key)
        if entry is None:
            entry = {
                "attempted": 0,
                "successful": 0,
                "failed": 0,
                "cancelled": 0,
                "rejected_by_budget": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "total_tokens": 0,
                "usage_available": False,
            }
            self.per_provider[key] = entry
        return entry

    def try_acquire(
        self,
        max_requests_per_process: int,
        provider_name: str = "gemini",
        max_per_provider: Optional[int] = None,
    ) -> bool:
        """Attempt to reserve one AI request slot from the global process budget."""
        with self._lock:
            p = self._ensure_provider(provider_name)
            if max_requests_per_process <= 0 or self.attempted >= max_requests_per_process:
                self.rejected_by_budget += 1
                p["rejected_by_budget"] += 1
                return False
            if max_per_provider is not None and p["attempted"] >= max_per_provider:
                self.rejected_by_budget += 1
                p["rejected_by_budget"] += 1
                return False
            self.attempted += 1
            p["attempted"] += 1
            return True

    def record_success(self, provider_name: str = "gemini", usage: Optional[ProviderUsage] = None) -> None:
        with self._lock:
            self.successful += 1
            p = self._ensure_provider(provider_name)
            p["successful"] += 1
            if usage is not None and usage.usage_available:
                self.usage_available = True
                p["usage_available"] = True
                in_t = int(usage.input_tokens or 0)
                out_t = int(usage.output_tokens or 0)
                tot_t = int(usage.total_tokens if usage.total_tokens is not None else (in_t + out_t))
                self.input_tokens += in_t
                self.output_tokens += out_t
                self.total_tokens += tot_t
                p["input_tokens"] += in_t
                p["output_tokens"] += out_t
                p["total_tokens"] += tot_t

    def record_failure(self, provider_name: str = "gemini") -> None:
        with self._lock:
            self.failed += 1
            p = self._ensure_provider(provider_name)
            p["failed"] += 1

    def record_cancelled(self, provider_name: str = "gemini") -> None:
        with self._lock:
            self.cancelled += 1
            p = self._ensure_provider(provider_name)
            p["cancelled"] += 1

    def record_skipped(self, provider_name: str = "gemini") -> None:
        with self._lock:
            self.rejected_by_budget += 1
            p = self._ensure_provider(provider_name)
            p["rejected_by_budget"] += 1

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "attempted": self.attempted,
                "successful": self.successful,
                "failed": self.failed,
                "cancelled": self.cancelled,
                "rejected_by_budget": self.rejected_by_budget,
                "skipped": self.rejected_by_budget,
                "input_tokens": self.input_tokens if self.usage_available else None,
                "output_tokens": self.output_tokens if self.usage_available else None,
                "total_tokens": self.total_tokens if self.usage_available else None,
                "usage_available": self.usage_available,
                "per_provider": {k: dict(v) for k, v in self.per_provider.items()},
            }

    def reset(self) -> None:
        with self._lock:
            self.attempted = 0
            self.successful = 0
            self.failed = 0
            self.cancelled = 0
            self.rejected_by_budget = 0
            self.input_tokens = 0
            self.output_tokens = 0
            self.total_tokens = 0
            self.usage_available = False
            self.per_provider.clear()


_GLOBAL_AI_BUDGET: Optional[GlobalAIBudget] = None


def get_global_ai_budget() -> GlobalAIBudget:
    """Return the process-wide volatile GlobalAIBudget singleton."""
    global _GLOBAL_AI_BUDGET
    if _GLOBAL_AI_BUDGET is None:
        _GLOBAL_AI_BUDGET = GlobalAIBudget()
    return _GLOBAL_AI_BUDGET
