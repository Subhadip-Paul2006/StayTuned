# Performance and Bounded Work

## Implemented mechanisms

- Async source orchestration with per-source and overall request deadlines, bounded source/browser concurrency, and configured polite source delays.
- In-memory task admission and per-user rate limits; cancellation and shutdown ownership through the application runtime.
- Deterministic-first extraction and a shared process AI-request budget; optional sequential provider failover bounded by remaining time.
- Bounded enrichment candidate count/browser calls, bounded pagination/request state, and cleanup after request completion.

These controls are volatile process-local safeguards. They are not a distributed limiter or production capacity proof.

## Original Phase 23 optimization roadmap (historical)

- TTL cache for safe public responses/evidence, only after privacy, freshness, and source policy design.
- Request coalescing for identical simultaneous public research requests.
- Content fingerprints for bounded in-run deduplication and unchanged-page detection.
- Source routing using measured success, latency and category fit without violating policy or fairness.
- AI prompt/input reduction with evidence coverage and quality regression gates.
- Repeatable end-to-end latency, resource, memory and cost benchmarking across representative source sets.

Do not implement these as part of agent-infrastructure work. Establish baseline data and a separate approved task first. Any future cache must preserve the no-persistent-storage architecture unless that architectural decision is explicitly changed.


## Phase 23 observability (2026-12-04)

Set `METRICS_ENABLED=true` for optional in-process instrumentation. Default is false.
`ResearchService.metrics.snapshot()` exports fixed-name aggregates and a rolling
sample window; `source_snapshot()` exports catalog source buckets. Runtime emits
aggregate `METRICS_SUMMARY` at shutdown through the existing redacting logger.
There is no endpoint, monitoring service, durable user history or cache.

Global series are capped at 256 (hard maximum 512), with 128 timing samples per
series (hard maximum 256). Source dimensions are restricted to at most 63 catalog
IDs plus `other`, each with at most 32 series and 16 samples. Custom URLs and user
IDs cannot become labels. Provider model identities are bounded to four configured
models per provider; request/response payloads and credentials are never metric
attributes. Counters are process-local; timestamps/latencies use monotonic clocks.

Timings cover research, admission, source selection, DNS, HTTP, browser attempts,
extraction, enrichment, evidence validation, freshness, deduplication, filtering,
formatting and category-handler delivery. `first_result` is time to the final
useful batch, not streaming delivery. `end_to_end` spans confirmation to the
category-handler final send. Custom-URL delivery has no equivalent complete span.
Stage durations overlap (sources/providers run concurrently); never add all stage
sums and call that wall time. Source processing includes its transport/extraction.
`source.evidence_complete` measures the fraction of existing evidence records
having verified value, URL and excerpt; it does not imply all desired fields exist.
Active source/provider series are +1/-1 deltas; their sum is current active count.
Job/DNS/HTTP active samples are instantaneous values; the last sample is current.

Actual SDK/HTTP attempts are counted at transport call boundaries, not again in
ProviderManager. Failover/retry/circuit/rate-limit outcomes are separate counters.
Missing usage creates `unknown_usage` and no synthetic zero token totals. Token
sums contain only available response metadata and can therefore be incomplete.
No pricing or cost estimates are supplied. Application AI usage is unrelated to
the Codex subscription allowance. No live AI budget was consumed for fixtures.

Run `.venv/Scripts/python.exe scripts/benchmark_research.py --output <path.json>`.
The A-G workloads use deterministic source transports and provider responses,
actual extraction/validation/freshness/filtering/formatting and admission control.
The baseline is a **partial pipeline**: DNS/HTTP/browser and Telegram delivery are
not live benchmarked; detail-page enrichment is disabled in these fixtures.
Provider failover and one bounded 503 retry have separate synthetic baselines.
Process RSS/peak working set (where available) and Python heap are distinguished.
p95 is suppressed for fewer than 20 completed samples; p99 for fewer than 100.
Latencies exclude rejected requests; requested/admitted/completed/rejected counts
are reported separately. Burst rejection is not completed research throughput.

See `docs/loop-engineering/PHASE-23-EXECUTION-REPORT.md` and the versioned JSON
baseline for measured findings. Instrumentation is not a claim of optimization or
production capacity. Phase 24 cache/singleflight work remains unimplemented.


## Current Phase 24/25 implementation

Public cache-aside, bounded singleflight and exact-content extraction/validated
metadata reuse are implemented. Optional deterministic source ordering, compact
missing-field AI requests and explicit standard/deep research budgets are also
implemented. The original roadmap above is historical. Configuration, safety,
metrics semantics and rollback switches are in [reuse-and-optimization.md](reuse-and-optimization.md).
Paired benchmarks show fewer operations and faster repeated warm requests;
several cold/concurrent/failure fixtures are slower. No universal speedup, live
billing saving or production capacity claim is made. See Phase 24/25 reports.

## Phase26 measured tuning

A current catalog snapshot removes redundant lookup construction. Final profiles separate metrics/tracemalloc variants; simulated10–1000ms transport comparisons preserve admission and rich results. Slow-network tail latency can improve with shared work; cheap cold cases still have local overhead. Retain3 active+3 pending, optional routing/adaptive off and deep search. Actual PLAYWRIGHT_PUBLIC/javascript_rendered entries use30s dynamic TTL and unavailable ranking; TTL configuration participates in key invalidation. Phase26 evidence includes a1000-request repeated soak and bounded capacity alternatives, not production scalability.
