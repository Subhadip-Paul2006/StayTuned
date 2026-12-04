import asyncio
from unittest.mock import AsyncMock

import pytest

from app.ai.providers.base import ProviderUsage
from app.runtime.metrics import Metrics, metrics_scope, provider_attempt, provider_usage, record, stage


def test_metrics_are_bounded_and_reject_sensitive_labels():
    metrics = Metrics(True, capacity=2, samples=3, source_ids=("devfolio",))
    with metrics_scope(metrics):
        for _ in range(1000):
            record("source.attempt")
            record("raw-secret-user-url", 999)
        record("source.success")
        record("source.failure")
    snapshot = metrics.snapshot()
    assert len(snapshot) == 2
    assert snapshot["source.attempt"]["count"] == 1000
    assert len(snapshot["source.attempt"]["samples"]) == 3
    assert "secret" not in str(snapshot)
    for i in range(1000):
        metrics.source_record(f"https://user-{i}/secret", "source.attempt", 1)
    assert list(metrics.source_snapshot()) == ["other"]


def test_usage_unknown_is_not_zero_or_estimated():
    metrics = Metrics(True)
    with metrics_scope(metrics):
        provider_usage("groq", ProviderUsage())
        provider_usage("gemini", ProviderUsage(11, 7, 18, True))
    rows = metrics.snapshot()
    assert rows["provider.groq.unknown_usage"]["count"] == 1
    assert "provider.groq.total_tokens" not in rows
    assert rows["provider.gemini.total_tokens"]["sum"] == 18


def test_attempts_failures_retries_count_once():
    metrics = Metrics(True)
    with metrics_scope(metrics):
        with pytest.raises(RuntimeError):
            with provider_attempt("groq"):
                raise RuntimeError("synthetic secret payload")
        record("provider.groq.retry")
        with provider_attempt("groq"):
            pass
        with provider_attempt("tavily") as attempt:
            attempt["failed"] = True
    rows = metrics.snapshot()
    assert rows["provider.groq.attempt"]["count"] == 2
    assert rows["provider.groq.failure"]["count"] == 1
    assert rows["provider.groq.success"]["count"] == 1
    assert rows["provider.tavily.failure"]["count"] == 1
    assert "provider.tavily.success" not in rows
    assert "secret" not in str(rows)


def test_stage_uses_monotonic_clock_and_disabled_collector_is_empty(monkeypatch):
    import app.runtime.metrics as module
    clock = iter([1., 1.25])
    monkeypatch.setattr(module.time, "monotonic", lambda: next(clock))
    metrics = Metrics(True)
    with metrics_scope(metrics), stage("dns"):
        pass
    assert metrics.snapshot()["stage.dns.seconds"]["sum"] == .25
    disabled = Metrics(False)
    with metrics_scope(disabled):
        record("source.attempt")
    assert disabled.snapshot() == {}


@pytest.mark.asyncio
async def test_concurrent_metric_contexts_do_not_leak():
    async def run(count):
        collector = Metrics(True)
        with metrics_scope(collector):
            await asyncio.sleep(0)
            record("source.candidates", count)
        return collector.snapshot()["source.candidates"]["sum"]
    assert await asyncio.gather(run(1), run(7)) == [1, 7]


@pytest.mark.asyncio
async def test_benchmark_executes_actual_pipeline_and_is_repeatable():
    import tracemalloc
    from scripts.benchmark_research import workload
    tracemalloc.start()
    try:
        first = await workload("test", 1, 1)
        second = await workload("test", 1, 1, metrics_enabled=False)
    finally:
        tracemalloc.stop()
    assert first["result_yield"] == second["result_yield"] == 1
    assert first["results"] == second["results"]
    assert first["remaining_tasks"] == second["remaining_tasks"] == 0
    assert second["metrics"] == {}
    assert first["fetches"] == 1
    assert "stage.extraction.seconds" in first["metrics"]
