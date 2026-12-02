"""In-memory circuit breaker for Google GenAI Gemma 4 quota and availability management."""

from __future__ import annotations

import logging
import threading
import time
from typing import Optional

logger = logging.getLogger("opportunity_scout.ai.circuit_breaker")


class AICircuitBreaker:
    """Thread-safe, volatile in-memory circuit breaker.
    
    Adheres strictly to the Ten No-Persistence Invariants:
    State lives exclusively in volatile RAM and is never persisted to disk or database.
    """

    def __init__(self, default_cooldown_seconds: float = 60.0) -> None:
        self.default_cooldown_seconds = default_cooldown_seconds
        self._lock = threading.Lock()
        self._tripped_until: float = 0.0
        self._trip_reason: str = ""
        self._trip_count: int = 0
        self._consecutive_failures: int = 0

    def is_open(self) -> bool:
        """Return True if circuit breaker is open (blocking requests during cooldown)."""
        with self._lock:
            if self._tripped_until <= 0.0:
                return False
            now = time.monotonic()
            if now < self._tripped_until:
                return True
            # Cooldown has elapsed; reset to closed state
            self._tripped_until = 0.0
            self._trip_reason = ""
            logger.info("AI_CIRCUIT_BREAKER_RESET: Cooldown window elapsed, circuit closed.")
            return False

    def is_available(self) -> bool:
        """Return True if requests may proceed (circuit is closed)."""
        return not self.is_open()

    def trip(self, cooldown_seconds: Optional[float] = None, reason: str = "") -> None:
        """Trip the circuit breaker, opening it for cooldown_seconds."""
        duration = cooldown_seconds if (cooldown_seconds is not None and cooldown_seconds > 0) else self.default_cooldown_seconds
        with self._lock:
            self._tripped_until = time.monotonic() + duration
            self._trip_reason = reason or "AI Quota Exhaustion (429)"
            self._trip_count += 1
            logger.warning(
                "AI_CIRCUIT_BREAKER_TRIPPED: Requests suppressed for %.1fs. Reason: %s (Total trips: %d)",
                duration,
                self._trip_reason,
                self._trip_count,
            )

    def remaining_cooldown(self) -> float:
        """Return seconds remaining in cooldown, or 0.0 if closed."""
        with self._lock:
            if self._tripped_until <= 0.0:
                return 0.0
            remaining = self._tripped_until - time.monotonic()
            return max(0.0, remaining)

    def record_transient_failure(
        self,
        threshold: int = 2,
        cooldown_seconds: Optional[float] = None,
        reason: str = "",
    ) -> bool:
        """Record a transient failure (e.g., 503/timeout) and trip if threshold is reached."""
        with self._lock:
            self._consecutive_failures += 1
            if self._consecutive_failures < max(1, threshold):
                return False
            duration = (
                cooldown_seconds
                if (cooldown_seconds is not None and cooldown_seconds > 0)
                else self.default_cooldown_seconds
            )
            self._tripped_until = time.monotonic() + duration
            self._trip_reason = reason or "Repeated AI transient failures (503/timeout)"
            self._trip_count += 1
            self._consecutive_failures = 0
            logger.warning(
                "AI_CIRCUIT_BREAKER_TRIPPED: Requests suppressed for %.1fs after %d failures. Reason: %s",
                duration,
                threshold,
                self._trip_reason,
            )
            return True

    def record_success(self) -> None:
        """Record successful invocation."""
        with self._lock:
            self._consecutive_failures = 0
            if self._tripped_until > 0.0 and time.monotonic() >= self._tripped_until:
                self._tripped_until = 0.0
                self._trip_reason = ""

    def reset(self) -> None:
        """Manually reset the circuit breaker to closed state."""
        with self._lock:
            self._tripped_until = 0.0
            self._trip_reason = ""
            self._consecutive_failures = 0


# Shared singleton instance in volatile memory
_global_circuit_breaker: Optional[AICircuitBreaker] = None
_breaker_lock = threading.Lock()


def get_circuit_breaker() -> AICircuitBreaker:
    """Get the global in-memory circuit breaker instance."""
    global _global_circuit_breaker
    if _global_circuit_breaker is None:
        with _breaker_lock:
            if _global_circuit_breaker is None:
                _global_circuit_breaker = AICircuitBreaker()
    return _global_circuit_breaker
