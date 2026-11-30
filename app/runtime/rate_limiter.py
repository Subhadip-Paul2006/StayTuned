"""Ephemeral in-memory rate limiter for Opportunity Scout.

Provides sliding-window per-user request rate limiting in volatile memory
with automated stale-bucket pruning to prevent memory growth.
"""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict
from typing import Dict, List


class RateLimiter:
    """In-memory sliding-window rate limiter."""

    def __init__(self, max_requests_per_minute: int = 5, window_seconds: float = 60.0) -> None:
        self.max_requests = max_requests_per_minute
        self.window_seconds = window_seconds
        self._user_timestamps: Dict[str, List[float]] = defaultdict(list)
        self._lock = asyncio.Lock()

    async def is_allowed(self, user_id: str) -> bool:
        """Check if user is within the rate limit, recording the timestamp if permitted."""
        async with self._lock:
            now = time.time()
            cutoff = now - self.window_seconds

            # Filter out timestamps older than the sliding window
            timestamps = [t for t in self._user_timestamps[user_id] if t > cutoff]

            if len(timestamps) >= self.max_requests:
                self._user_timestamps[user_id] = timestamps
                return False

            timestamps.append(now)
            self._user_timestamps[user_id] = timestamps
            return True

    async def prune_stale(self, max_idle_seconds: float = 120.0) -> int:
        """Prune inactive user buckets to keep volatile memory strictly bounded.

        Returns the number of pruned buckets.
        """
        async with self._lock:
            now = time.time()
            cutoff = now - max_idle_seconds
            stale_keys = [
                uid
                for uid, timestamps in self._user_timestamps.items()
                if not timestamps or timestamps[-1] < cutoff
            ]
            for uid in stale_keys:
                del self._user_timestamps[uid]
            return len(stale_keys)

    async def reset(self) -> None:
        """Clear all rate limit state."""
        async with self._lock:
            self._user_timestamps.clear()

    @property
    def active_user_count(self) -> int:
        """Return the number of tracked active users."""
        return len(self._user_timestamps)
