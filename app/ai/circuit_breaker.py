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
        self._state: str = "closed"
        self._last_error_category: Optional[str] = None
        self._half_open_probe_in_flight: bool = False

    @property
    def state(self) -> str:
        with self._lock:
            if self._state == "open" and time.monotonic() >= self._tripped_until:
                self._state = "half_open"
                self._half_open_probe_in_flight = False
            return self._state

    @property
    def last_error_category(self) -> Optional[str]:
        with self._lock:
            return self._last_error_category

    @property
    def consecutive_failures(self) -> int:
        with self._lock:
            return self._consecutive_failures

    def is_open(self) -> bool:
        """Return True if circuit breaker is open (blocking requests during cooldown)."""
        with self._lock:
            if self._state == "closed":
                return False
            if self._state == "half_open":
                return self._half_open_probe_in_flight
            now = time.monotonic()
            if now < self._tripped_until:
                return True
            # Cooldown has elapsed; transition to half_open to allow 1 recovery probe
            self._state = "half_open"
            self._half_open_probe_in_flight = False
            logger.info("AI_CIRCUIT_BREAKER_HALF_OPEN: Cooldown elapsed, allowing recovery probe.")
            return False

    def try_acquire_half_open_probe(self) -> bool:
        """Allow a single probe request in half_open state."""
        with self._lock:
            if self._state == "closed":
                return True
            if self._state == "open":
                if time.monotonic() < self._tripped_until:
                    return False
                self._state = "half_open"
                self._half_open_probe_in_flight = False
            if self._state == "half_open" and not self._half_open_probe_in_flight:
                self._half_open_probe_in_flight = True
                return True
            return False

    def is_available(self) -> bool:
        """Return True if requests may proceed (circuit is closed)."""
        return not self.is_open()

    def trip(self, cooldown_seconds: Optional[float] = None, reason: str = "", category: Optional[str] = None) -> None:
        """Trip the circuit breaker, opening it for cooldown_seconds."""
        duration = cooldown_seconds if (cooldown_seconds is not None and cooldown_seconds > 0) else self.default_cooldown_seconds
        with self._lock:
            self._state = "open"
            self._half_open_probe_in_flight = False
            self._tripped_until = time.monotonic() + duration
            self._trip_reason = reason or "AI Quota Exhaustion (429)"
            if category:
                self._last_error_category = category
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
        category: Optional[str] = None,
    ) -> bool:
        """Record a transient failure (e.g., 503/timeout) and trip if threshold is reached."""
        with self._lock:
            if category:
                self._last_error_category = category
            self._consecutive_failures += 1
            if self._state == "half_open" or self._consecutive_failures >= max(1, threshold):
                base = (
                    cooldown_seconds
                    if (cooldown_seconds is not None and cooldown_seconds > 0)
                    else self.default_cooldown_seconds
                )
                duration = min(300.0, base * (2 ** min(3, self._trip_count))) if self._trip_count > 0 else base
                self._state = "open"
                self._half_open_probe_in_flight = False
                self._tripped_until = time.monotonic() + duration
                self._trip_reason = reason or "Repeated AI transient failures (503/timeout)"
                self._trip_count += 1
                self._consecutive_failures = 0
                logger.warning(
                    "AI_CIRCUIT_BREAKER_TRIPPED: Requests suppressed for %.1fs. Reason: %s",
                    duration,
                    self._trip_reason,
                )
                return True
            return False

    def record_success(self) -> None:
        """Record successful invocation and close any half-open/elapsed breaker."""
        with self._lock:
            self._consecutive_failures = 0
            self._half_open_probe_in_flight = False
            self._state = "closed"
            self._tripped_until = 0.0
            self._trip_reason = ""
            self._last_error_category = None

    def reset(self) -> None:
        """Manually reset the circuit breaker to closed state."""
        with self._lock:
            self._state = "closed"
            self._half_open_probe_in_flight = False
            self._tripped_until = 0.0
            self._trip_reason = ""
            self._consecutive_failures = 0
            self._trip_count = 0
            self._last_error_category = None


# Shared singleton instance in volatile memory
_global_circuit_breaker: Optional[AICircuitBreaker] = None
_provider_breakers: dict[str, AICircuitBreaker] = {}
_breaker_lock = threading.Lock()


def get_circuit_breaker() -> AICircuitBreaker:
    """Get the global in-memory circuit breaker instance (default Gemini)."""
    global _global_circuit_breaker
    if _global_circuit_breaker is None:
        with _breaker_lock:
            if _global_circuit_breaker is None:
                _global_circuit_breaker = AICircuitBreaker()
    return _global_circuit_breaker


def get_provider_circuit_breaker(provider_name: str, default_cooldown_seconds: float = 60.0) -> AICircuitBreaker:
    """Get an independent volatile circuit breaker dedicated to a specific provider."""
    key = (provider_name or "default").strip().lower()
    if key == "gemini":
        return get_circuit_breaker()
    with _breaker_lock:
        breaker = _provider_breakers.get(key)
        if breaker is None:
            breaker = AICircuitBreaker(default_cooldown_seconds=default_cooldown_seconds)
            _provider_breakers[key] = breaker
        return breaker
