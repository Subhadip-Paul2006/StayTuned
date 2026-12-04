"""Optional bounded, payload-free process metrics; never durable request state."""
from __future__ import annotations

from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
import inspect
import re
import time


class Metrics:
    """Fixed label vocabulary and capped series/samples prevent user cardinality."""

    def __init__(self, enabled: bool = False, capacity: int = 256, samples: int = 128, source_ids=()):
        self.enabled = enabled
        self.capacity = max(1, min(capacity, 512))
        self.samples = max(1, min(samples, 256))
        self._series: dict[str, dict] = {}
        self.models: dict[str, list[str]] = {}
        self._source_ids = frozenset(sorted(set(source_ids))[:63])
        self._sources: dict[str, Metrics] = {}

    def record(self, name: str, value: float = 1.0) -> None:
        if not self.enabled or name not in METRIC_NAMES:
            return
        if name not in self._series:
            if len(self._series) >= self.capacity:
                return
            self._series[name] = {"count": 0, "sum": 0.0, "min": value,
                                  "max": value, "samples": deque(maxlen=self.samples)}
        row = self._series[name]
        row["count"] += 1
        row["sum"] += value
        row["min"] = min(row["min"], value)
        row["max"] = max(row["max"], value)
        row["samples"].append(value)

    def snapshot(self) -> dict:
        return {name: {**row, "samples": list(row["samples"])} for name, row in self._series.items()}

    def source_record(self, source_id: str, name: str, value: float) -> None:
        if not self.enabled or name not in METRIC_NAMES:
            return
        bucket = source_id if source_id in self._source_ids else "other"
        if bucket not in self._sources:
            self._sources[bucket] = Metrics(True, capacity=32, samples=16)
        self._sources[bucket].record(name, value)

    def source_snapshot(self) -> dict:
        return {name: metrics.snapshot() for name, metrics in self._sources.items()}


STAGES = ("end_to_end", "research", "admission", "source_selection", "dns", "http", "browser",
          "extraction", "enrichment", "validation", "freshness", "deduplication",
          "filtering", "formatting", "delivery", "source", "provider_queue", "first_result")
PROVIDERS = ("groq", "gemini", "tavily")
METRIC_NAMES = {f"stage.{stage}.seconds" for stage in STAGES} | {
    f"provider.{provider}.{outcome}" for provider in PROVIDERS
    for outcome in ("attempt", "success", "failure", "cancelled", "retry", "failover",
                    "rate_limit", "circuit_open", "active", "input_tokens", "output_tokens", "total_tokens", "unknown_usage", "seconds")
} | {f"jobs.{name}" for name in ("requested", "admitted", "rejected", "completed", "cancelled", "pending", "active")} | {
    "research.logical", "research.deterministic", "source.attempt", "source.success", "source.failure",
    "source.blocked", "source.timeout", "source.transport_http", "source.transport_browser", "source.candidates", "source.verified", "source.rejected",
    "source.duplicates", "source.evidence_complete", "source.active", "dns.active", "http.active",
}
METRIC_NAMES |= {f"cache.{name}" for name in ("hit", "miss", "expired", "eviction", "bytes", "avoided_fetch", "avoided_extraction", "avoided_provider", "fingerprint_match", "fingerprint_changed", "fingerprint_miss")} | {f"singleflight.{name}" for name in ("operation", "waiter", "failure", "cancelled")} | {f"optimization.{name}" for name in ("unusable_dispatch_skipped", "deterministic_rejected", "input_characters", "early_stop", "routing")}
_current: ContextVar[Metrics | None] = ContextVar("staytuned_metrics", default=None)
_source: ContextVar[str | None] = ContextVar("staytuned_metric_source", default=None)
_attempt_counter: ContextVar[list[int] | None] = ContextVar("source_provider_attempts", default=None)


@contextmanager
def count_provider_attempts():
    counter = [0]
    token = _attempt_counter.set(counter)
    try:
        yield counter
    finally:
        _attempt_counter.reset(token)


def provider_attempt_count():
    counter = _attempt_counter.get()
    return counter[0] if counter is not None else None


def provider_model(provider: str, model: str) -> None:
    collector = _current.get()
    if collector is None or not collector.enabled or provider not in PROVIDERS:
        return
    value = model if isinstance(model, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./:-]{0,79}", model) else "Unknown"
    seen = collector.models.setdefault(provider, [])
    if value not in seen and len(seen) < 4:
        seen.append(value)


def record(name: str, value: float = 1.0) -> None:
    collector = _current.get()
    if collector is not None:
        collector.record(name, value)
        if _source.get() is not None:
            collector.source_record(_source.get(), name, value)


@contextmanager
def source_scope(source_id: str):
    token = _source.set(source_id)
    try:
        yield
    finally:
        _source.reset(token)


def source_timed(func):
    @wraps(func)
    async def wrapped(self, source, *args, **kwargs):
        with source_scope(source.id), stage("source"):
            record("source.active", 1)
            try:
                return await func(self, source, *args, **kwargs)
            finally:
                record("source.active", -1)
    return wrapped


@contextmanager
def metrics_scope(collector: Metrics):
    token = _current.set(collector)
    try:
        yield collector
    finally:
        _current.reset(token)


@contextmanager
def stage(name: str):
    started = time.monotonic()
    try:
        yield
    finally:
        record(f"stage.{name}.seconds", time.monotonic() - started)


def timed(name: str):
    def decorate(func):
        if inspect.iscoroutinefunction(func):
            @wraps(func)
            async def asynchronous(*args, **kwargs):
                with stage(name):
                    return await func(*args, **kwargs)
            return asynchronous
        @wraps(func)
        def synchronous(*args, **kwargs):
            with stage(name):
                return func(*args, **kwargs)
        return synchronous
    return decorate


@contextmanager
def provider_attempt(provider: str):
    """Wrap each actual HTTP/SDK attempt, including retries, exactly once."""
    started = time.monotonic()
    counter = _attempt_counter.get()
    if counter is not None:
        counter[0] += 1
    record(f"provider.{provider}.attempt")
    record(f"provider.{provider}.active", 1)
    outcome = {"failed": False}
    try:
        yield outcome
    except BaseException as exc:
        import asyncio
        record(f"provider.{provider}.cancelled" if isinstance(exc, asyncio.CancelledError)
               else f"provider.{provider}.failure")
        raise
    else:
        record(f"provider.{provider}.failure" if outcome["failed"] else f"provider.{provider}.success")
    finally:
        record(f"provider.{provider}.seconds", time.monotonic() - started)
        record(f"provider.{provider}.active", -1)


def provider_usage(provider: str, usage) -> None:
    if not usage.usage_available:
        record(f"provider.{provider}.unknown_usage")
        return
    for field in ("input_tokens", "output_tokens", "total_tokens"):
        value = getattr(usage, field, None)
        if isinstance(value, int) and value >= 0:
            record(f"provider.{provider}.{field}", value)
