# Phase 23 — Performance Observability and Benchmarking

Date: 2026-12-04 (Asia/Kolkata). Branch: `main`. Baseline HEAD:
`# AUTONOMOUS LOOP ENGINEERING — ERROR RECOVERY, PHASE 24 AND PHASE 25

## 1. Mission

Autonomously recover outstanding implementation defects, complete Phase 24 — Research Caching and Request Coalescing, and automatically execute Phase 25 — Intelligent Research Pipeline Optimization.

Primary objectives:

- Reduce actual application AI API consumption.
- Reduce research response latency.
- Improve opportunity accuracy and valid-result retention.
- Eliminate unnecessary repeated research operations.
- Preserve security, source policies, evidence integrity and runtime reliability.

This is an implementation mission, not another planning-only or audit-only task.

## 2. Context Recovery

Follow the existing repository instructions:

- AGENTS.md
- PLANS.md
- PROJECT_MEMORY.md
- docs/engineering/INDEX.md
- docs/engineering/quota-policy.md
- Relevant architecture, security, testing and performance references.

Use applicable existing skills:

- context-recovery
- loop-engineering
- implement-feature
- performance-optimization
- security-audit
- regression-testing
- code-review
- release-validation

Read the latest Phase 22 and Phase 23 execution reports and state files.

Inspect the Phase 23 benchmark artifacts, especially baseline.json, baseline-repeat.json and reproducibility.json.

Inspect Git status and preserve all existing uncommitted work.

Do not repeatedly reload historical documentation or reimplement verified requirements.

## 3. Verified Starting Baseline

The latest reported baseline is:

- 268 passing unit tests.
- 96 passing integration tests.
- One Windows-specific socket.sendmsg skip.
- Phase 22A remains blocked.
- Phase 22D remains partially verified because browser-dependent lifecycle guarantees remain unresolved.
- Other Phase 22 requirements are verified offline.
- Independent Phase 23 observability and benchmarking are verified offline.
- Release remains NO-GO.

Phase 23 benchmark observations:

- 10 of 12 valid opportunities retained.
- Precision: 1.0.
- Recall: 0.8333.
- F1: 0.9091.
- Two legitimate Hackathons rejected because of structured evidence propagation defects.
- All 18 unsupported claims rejected.
- 30 equivalent sequential requests produced 30 fetches and extraction passes.
- Six admitted concurrent equivalent requests produced six separate fetches.
- Ordinary deterministic fixtures made zero AI calls.
- Live browser performance and production API savings remain unmeasured.

Treat these as historical benchmark evidence and reproduce relevant workloads before claiming improvements.

## 4. Mandatory Autonomous Execution Loop

For every requirement:

1. Recover the latest checkpoint.
2. Inspect relevant implementation and tests.
3. Define measurable acceptance criteria.
4. Reproduce the defect or optimization opportunity.
5. Implement the smallest correct solution.
6. Execute targeted tests.
7. Analyse failures.
8. Correct root causes.
9. Repeat bounded verification.
10. Review correctness, security and resource ownership.
11. Persist verified evidence.
12. Continue automatically to the next requirement.

Do not stop after context acquisition or planning.

Do not require routine manual confirmation between requirements or phases.

Do not repeatedly attempt an unsuccessful strategy without new evidence.

---

# PART A — EXISTING ERROR RECOVERY

## 5. Recover Phase 22A — Secure Browser Connection Isolation

Inspect the previous browser architecture evaluation before attempting another implementation.

Previous reports established that Playwright route interception, Chromium flags and ordinary proxy configuration alone do not prove complete connection-boundary isolation.

Do not repeat those approaches as if their limitations were unknown.

Evaluate an enforceable browser execution boundary using supported process-level network isolation and the existing policy-aware pinned transport.

Consider:

- A restricted browser process that can communicate only with an authorized policy-enforcing transport.
- A controlled resolver-pinned proxy combined with independently verified egress restrictions.
- A restricted offline rendering mode with enforceable outbound network denial.
- A platform-specific isolated renderer where supported by the intended deployment environment.

Select the smallest defensible architecture.

Requirements:

- Enforce validated public-address connections.
- Preserve correct Host, SNI and TLS certificate validation.
- Apply destination policies to navigation, redirects and subresources.
- Prevent direct network fallback.
- Address WebSockets, service workers, WebRTC, UDP, QUIC and other unsupported network paths.
- Preserve source restrictions.
- Ensure bounded browser process ownership and teardown.
- Keep unsupported protocols disabled.
- Maintain fail-closed behavior on unsupported platforms.

Do not silently modify machine firewall settings, install privileged infrastructure, weaken sandboxing or approve system trust changes.

Use controlled fixtures and synthetic network destinations.

Never probe actual private services or sensitive internal endpoints.

If the current Windows environment cannot provide an enforceable isolation boundary, document the platform limitation and implement only independently safe components.

Do not enable insecure hostname navigation merely to complete the requirement.

## 6. Complete Remaining Phase 22D Lifecycle Requirements

Preserve the verified async DNS and HTTP transport implementation.

Inspect remaining browser-dependent and native-operation lifetime limitations.

Verify or improve:

- Browser process ownership.
- Pending navigation cancellation.
- Transport shutdown.
- DNS process cleanup.
- HTTP connection cleanup.
- Request deadline propagation.
- Cancellation during source processing.
- Runtime shutdown with active jobs.

Do not claim hard real-time preemption of arbitrary Python or native operations.

Record actual guarantees and unsupported cases.

Run targeted regression tests for all modified paths.

## 7. Recover Hackathon Evidence Accuracy

Resolve the two false negatives measured by Phase 23.

Inspect:

- Schema.org extraction.
- Structured-data parsers.
- Field provenance representation.
- Hackathon preference validation.
- EvidenceValidator.
- FreshnessChecker.
- ResearchOrchestrator.
- Benchmark fixtures.

Identify why genuine structured open-status evidence is lost or transformed into unsupported composed excerpts.

Implement structured field provenance that remains traceable to an actually accessed source document and exact event identity.

Requirements:

- Preserve the original structured field value and its source location or equivalent verifiable reference.
- Associate each claim with the correct event.
- Support valid registration status, deadline, mode and type evidence.
- Distinguish event availability from registration availability.
- Never infer open applications solely from a future deadline.
- Never manufacture a supposedly verbatim excerpt.
- Prevent unrelated structured objects from supplying evidence.
- Preserve strict provider evidence validation.
- Preserve Phase 18 preference semantics.

Add positive and adversarial pipeline-level tests.

Reexecute the existing Phase 23 accuracy corpus without changing labels to manufacture improvement.

Target recovery of both valid Hackathons while preserving rejection of all previously unsupported claims and closed opportunities.

Expand fixtures if necessary, but report original and expanded corpus results separately.

## 8. Existing Error Recovery Gate

Run targeted regression checks and review the remaining Phase 22 requirements.

Reverify previously completed pagination, credentials, provider evidence and runtime supervision only where relevant.

If a genuine browser isolation blocker remains after bounded attempts:

- Preserve fail-closed behavior.
- Record the exact missing capability.
- Keep Phase 22 open.
- Continue independent Phase 24 work.
- Exclude unsupported browser measurements from performance claims.

Do not allow a single platform limitation to indefinitely block unrelated optimizations.

---

# PART B — PHASE 24: CACHING AND REQUEST COALESCING

## 9. Phase 24A — Cache-Aside Architecture

Implement a bounded, runtime-owned, in-memory cache for reusable public opportunity discovery data.

Inspect existing caching mechanisms first.

The current Telegram pagination cache is user-owned presentation state. Do not repurpose it as a shared research cache.

Design the reusable cache around public source responses, validated evidence and normalized opportunity candidates.

Prefer the following separation:

- Public discovery and extraction.
- Shared reusable evidence.
- Request-specific filtering.
- User-specific ranking and presentation.

Do not cache complete personalized Telegram responses in shared entries.

### Cache Identity

Cache keys must account for applicable:

- Canonical source identity.
- Approved request scope.
- Source coverage.
- Category or discovery parameters.
- Transport configuration.
- Source policy version.
- Parser and extraction schema version.
- Evidence validation version.
- Relevant provider/model configuration.

Do not include user identifiers in public discovery keys.

Do not reuse incomplete narrow discovery as if it represented complete broad discovery.

Initially exclude private, authenticated, arbitrary custom-URL and user-specific research from shared reuse unless safe equivalence and isolation are explicitly established.

### Cache Safety

- Validate source policy before cache lookup and result reuse.
- Preserve provenance and source identity.
- Prevent mutable shared-object contamination.
- Preserve category isolation.
- Apply user preferences independently.
- Revalidate time-sensitive fields before delivery.
- Bound cache entries and total retained bytes.
- Ensure cache operations remain safe under concurrency.
- Clear owned cache state during shutdown.

Keep the architecture database-free.

## 10. Phase 24B — TTL and Invalidation

Implement configurable freshness-aware expiration.

Derive initial TTL values from source characteristics, evidence freshness and existing application requirements.

Do not apply an arbitrary universal TTL without documenting its trade-offs.

Requirements:

- Use monotonic time for cache expiration.
- Reevaluate application deadlines using current time.
- Distinguish cache freshness from opportunity freshness.
- Shorten reuse windows for time-sensitive opportunities.
- Invalidate entries when relevant policies, schemas or configurations change.
- Prevent expired opportunities from being presented as active.
- Do not treat a failed or incomplete fetch as a verified empty result.
- Do not silently serve stale results as fresh after refresh failure.
- Support deterministic capacity eviction.
- Use an injectable clock for expiry testing.

Do not introduce unconditional scheduled scraping or background refresh jobs.

### Tests

Cover:

- Cold cache.
- Warm cache.
- TTL expiry.
- Capacity and byte limits.
- Deadline changes.
- Policy changes.
- Partial source failure.
- Refresh failure.
- Verified empty results.
- Cross-category isolation.
- Different user preferences.
- Shutdown cleanup.

## 11. Phase 24C — Singleflight Request Coalescing

Implement asynchronous singleflight for equivalent public discovery operations.

When equivalent admitted requests arrive concurrently, one owned discovery operation should execute and eligible callers should reuse its results.

### Requirements

- Use normalized discovery keys consistent with cache identity.
- Maintain a bounded in-flight registry.
- Preserve existing admission and rate-limiting controls.
- Bound the number of waiters and distinct active discovery operations.
- Avoid holding global locks across network operations.
- Avoid nested semaphore deadlocks.
- Give each waiting request its own deadline and cancellation state.
- Prevent one cancelled caller from terminating work still required by others.
- Cancel orphaned shared work when no authorized callers remain.
- Ensure shared operations have an independent bounded lifetime.
- Remove in-flight entries on success, failure, cancellation and shutdown.
- Deliver independently filtered results to each user.
- Prevent shared exceptions from corrupting future requests.

Do not count rejected requests as successfully coalesced research.

Do not automatically weaken admission limits to improve benchmark completion counts.

### Tests

Cover:

- Equivalent concurrent requests.
- Different filters sharing compatible discovery.
- Non-equivalent requests.
- Cancellation of the first caller.
- Cancellation of all callers.
- Independent caller deadlines.
- Shared operation failure.
- Retry after failure.
- Queue saturation.
- In-flight registry capacity.
- Shutdown with active shared work.
- Cache population after successful shared discovery.

## 12. Phase 24D — Content Fingerprinting

Implement content-based extraction reuse.

Use a stable cryptographic fingerprint of the relevant source content or structured extraction input.

Include source identity, extraction configuration and applicable schema versions in the reuse boundary.

Requirements:

- Unchanged content can reuse compatible extraction results.
- Changed relevant content triggers re-extraction.
- Different events or unrelated sources cannot accidentally share provenance.
- Normalization must not remove deadline, registration or other meaningful changes.
- Preserve independently verified evidence receipts.
- Revalidate time-sensitive fields on every use.
- Do not reuse unsupported AI claims.
- Keep fingerprint storage bounded.
- Invalidate when extraction or validation behavior changes.

Where appropriate, support conditional HTTP requests using ETag or Last-Modified without weakening transport security.

Do not cache transient provider failures as successful extraction results.

## 13. Phase 24E — Metrics and Benchmark Verification

Extend existing Phase 23 instrumentation to record:

- Cache hits.
- Cache misses.
- Expired entries.
- Evictions.
- Cache memory usage.
- Shared discovery operations.
- Coalesced waiters.
- Singleflight failures and cancellations.
- Avoided fetches.
- Avoided extraction passes.
- Avoided provider requests.
- Fingerprint matches.
- Fingerprint invalidations.

Reuse the existing bounded metrics collector.

Run the original Phase 23 benchmark scenarios under equivalent settings.

Additionally create provider-dependent fixtures containing genuinely reusable, evidence-backed AI enrichment.

Ordinary deterministic fixtures already make zero AI calls, so they cannot demonstrate reductions in AI billing.

Compare:

- Cold-cache performance.
- Warm-cache performance.
- Repeated equivalent requests.
- Concurrent equivalent requests.
- Mixed categories and filters.
- Partial source failures.
- Memory and resource retention.
- Accuracy and evidence completeness.

Use the same admission settings when comparing baseline and optimized workloads.

Verify actual savings instead of assuming them.

## 14. Phase 24 Completion Gate

Phase 24 is complete only when:

- Bounded cache-aside behavior is implemented.
- TTL and invalidation are verified.
- Singleflight is verified under concurrency and cancellation.
- Content fingerprint reuse is verified.
- Source policy and user isolation remain intact.
- Freshness validation remains intact.
- Performance improvements are supported by reproducible measurements.
- No accuracy or security regression is introduced.
- Complete bounded offline regression outcomes are recorded.

Create Phase 24 execution state, report and benchmark artifacts.

Automatically proceed to Phase 25 after independently executable Phase 24 requirements are verified.

If a requirement is genuinely blocked, record its dependencies and continue only with Phase 25 work that does not rely on that requirement.

---

# PART C — PHASE 25: INTELLIGENT RESEARCH PIPELINE OPTIMIZATION

## 15. Phase 25A — Intelligent Source Routing

Optimize source selection using the existing catalog and Phase 23/24 instrumentation.

Prioritize sources based on:

- Category compatibility.
- Known source capabilities.
- Verified historical usefulness.
- Evidence completeness.
- Request preferences.
- Source reliability.
- Expected processing cost.
- Transport availability.
- Freshness requirements.

Requirements:

- Preserve source access restrictions.
- Preserve minimum useful source coverage.
- Maintain fallback discovery.
- Distinguish unavailable sources from empty results.
- Avoid permanently excluding sources based on small synthetic samples.
- Treat unknown source capabilities conservatively.
- Preserve all six opportunity categories.

Use a deterministic, explainable source-ranking mechanism rather than another AI routing agent.

Provide configurable routing behavior and a compatibility fallback to the existing source selection strategy.

## 16. Phase 25B — Adaptive AI Processing

Reduce unnecessary Groq, Gemini and other applicable provider requests.

Preserve existing ProviderManager routing, credential protection, circuit breakers, budgets and unified evidence application.

Implement a tiered pipeline:

Tier 1 — Structured metadata and deterministic extraction.

Tier 2 — Source-specific parsing and evidence normalization.

Tier 3 — Targeted AI enrichment for genuinely unresolved useful fields.

Tier 4 — Existing provider fallback for eligible failures.

Requirements:

- Do not send complete webpages when relevant excerpts are sufficient.
- Remove irrelevant page content without removing meaningful evidence.
- Apply safe deterministic rejection before enrichment where appropriate.
- Deduplicate candidates before unnecessary AI processing.
- Request only missing or ambiguous fields.
- Use compact structured output schemas.
- Bound input and output tokens.
- Preserve event identity and citation provenance.
- Preserve trusted deterministic values.
- Avoid repeated enrichment of unchanged, already validated evidence.
- Retain Unknown when evidence is insufficient.

Evaluate small bounded extraction batches where supported.

Batching must maintain reliable candidate-to-claim mapping and prevent cross-event evidence contamination.

Do not introduce additional AI agents or paid providers.

## 17. Phase 25C — Optimized Bounded Parallelism

Inspect current asynchronous orchestration and measured bottlenecks.

Improve concurrency only where supported by evidence.

Evaluate:

- Source-level parallel execution.
- HTTP connection reuse.
- Per-host concurrency limits.
- Global resource limits.
- Provider concurrency budgets.
- Queue scheduling.
- Independent extraction tasks.
- Cancellation-aware task ownership.

Requirements:

- Preserve existing deadline propagation.
- Preserve bounded DNS and HTTP resources.
- Respect source rate limits.
- Prevent unbounded task creation.
- Avoid excessive provider request bursts.
- Preserve cancellation and shutdown behavior.
- Avoid creating a second conflicting scheduler.
- Do not treat rejected jobs as performance improvements.

Tune against measured throughput, latency and resource usage rather than maximizing concurrency blindly.

## 18. Phase 25D — Budget-Aware Early Termination

Introduce deterministic research budget management.

Research may terminate early when sufficient verified results have been collected and the configured minimum coverage requirement is satisfied.

Consider:

- Overall remaining request time.
- Number of verified matching opportunities.
- Source coverage.
- Evidence quality.
- Remaining source priority.
- Provider call budget.
- Remaining token budget.
- Available source transports.

Requirements:

- Never stop merely because a certain number of raw candidates was collected.
- Count only sufficiently verified, preference-compatible results.
- Preserve configurable minimum source coverage.
- Do not silently sacrifice valid-result recall.
- Distinguish completed, partial, timed-out and budget-limited research.
- Cancel unnecessary owned tasks safely.
- Preserve useful diagnostics.
- Keep compatibility with custom URL research.

Evaluate a configurable standard versus deeper-search strategy internally, without adding new Telegram features unless necessary for existing response correctness.

## 19. Phase 25E — Consolidated Verification

Compare the optimized implementation against the Phase 23 baseline and Phase 24 checkpoint.

Run comparable workloads covering:

- All six categories.
- All Hackathon preference combinations.
- Valid and invalid evidence.
- Cold and warm caches.
- Repeated research.
- Equivalent concurrent requests.
- Non-equivalent concurrent requests.
- Source failures.
- Provider failover.
- Deadline and cancellation cases.
- 1, 10, 25, 50 and 100-user simulated workloads.
- Longer repeated workloads to inspect memory retention.

Measure:

- p50 and p95 end-to-end latency.
- Throughput.
- Fetch attempts.
- Extraction passes.
- Provider attempts.
- Reported input and output tokens.
- Cache reuse.
- Coalesced requests.
- Memory usage.
- Timeout and rejection rates.
- Precision, recall and F1.
- Valid-result retention.
- Unsupported-claim acceptance.
- Filter mismatch rate.

Report simulated and live measurements separately.

Withhold statistically unsupported percentile values.

Do not claim live billing savings from mocked provider responses.

## 20. Optimization Acceptance Rules

The optimization must not introduce:

- Unsupported opportunity claims.
- Newly accepted expired opportunities.
- Category leakage.
- Hackathon preference mismatches.
- Cross-user result exposure.
- Source policy bypasses.
- Unsafe browser fallback.
- Unbounded memory or task retention.
- Invalid evidence reuse.

Compare accuracy against both the original Phase 23 corpus and the recovered accuracy baseline.

If a performance optimization introduces a correctness regression, fix or disable that optimization.

Prefer a slightly slower correct pipeline over a fast inaccurate pipeline.

---

# PART D — FINAL REGRESSION AND PERSISTENT DELIVERY

## 21. Complete Verification

Use the existing repository .venv and bounded offline regression scripts.

Execute:

- Complete unit suite.
- Complete integration suite.
- Benchmark reproducibility checks.
- Python compilation.
- Infrastructure validation.
- Execution-state and reference validation.
- git diff --check.

Investigate and correct relevant failures.

Do not remove or weaken tests.

Preserve the Windows-specific socket.sendmsg skip only if its existing technical justification remains applicable.

Use actual current test counts.

## 22. Constraints

- Follow the centralized quota policy.
- Use the existing authenticated Codex subscription.
- Do not reopen quota investigations.
- No separately billed coding-agent API usage or additional credits.
- No unnecessary subagents.
- Preserve all existing uncommitted work.
- No automatic commits or pushes.
- No database or Redis.
- No external monitoring infrastructure.
- No new paid provider.
- No Discord implementation.
- No AWS deployment.
- No unconditional scheduled source prefetching.
- No weakening security or evidence validation.
- No unauthorized live Telegram messages.
- No automatic hook trust approval.
- No unnecessary live AI requests.
- Live provider acceptance requires an explicitly authorized bounded budget.

Preserve the distinction between volatile public discovery state and persistent user data.

## 23. Deliverables

Update Phase 22 recovery documentation with new evidence.

Preserve historical Phase 23 baseline artifacts.

Create:

- docs/loop-engineering/PHASE-24-EXECUTION-STATE.json
- docs/loop-engineering/PHASE-24-EXECUTION-REPORT.md
- docs/loop-engineering/PHASE-25-EXECUTION-STATE.json
- docs/loop-engineering/PHASE-25-EXECUTION-REPORT.md
- Phase 24 benchmark artifacts.
- Phase 25 benchmark artifacts.
- Before-versus-after comparison artifacts.
- Cache and optimization configuration documentation.

Update PROJECT_MEMORY.md and the existing Loop Engineering recovery state.

Each execution report must include:

- Requirement completion matrix.
- Root causes and implementation decisions.
- Changed files.
- Configuration defaults and rationale.
- Actual verification evidence.
- Before-and-after measurements.
- Failed attempts and corrective actions.
- Accuracy and security trade-offs.
- Remaining blockers.
- Actual release recommendation.
- Recommended Phase 26 requirements.

## 24. Final Completion Rules

Mark each phase independently.

Do not falsely mark Phase 22 complete when browser security remains unresolved.

Do not mark Phase 24 complete without verified caching, invalidation, singleflight and fingerprint behavior.

Do not mark Phase 25 complete without implemented, tested and measured optimization mechanisms.

Human-only Telegram acceptance and interactive Codex trust checks remain separate release gates.

Do not declare production readiness solely because automated tests pass.

## 25. Immediate Execution

Start with the remaining error-recovery requirements.

Recover valid Hackathon evidence and establish the corrected benchmark baseline.

Implement and verify Phase 24.

Automatically transition into Phase 25.

Execute the complete implementation, testing, diagnosis, correction and benchmarking loops.

Persist checkpoints after every meaningful milestone.

Continue independent work when optional requirements are genuinely blocked.

Do not finish with another acknowledgement or proposed plan.

Execute until verified completion, an actual provider-enforced execution limit, or a genuine blocker affecting all remaining work.1c6403559929a1548e3cfbc77d090f094d664f30`; dirty worktree preserved. No commit/push.

**Independent Phase 23 scope: VERIFIED offline. Release: NO-GO. Phase 22 remains OPEN.**
Browser and its dependent lifecycle acceptance are blocked; this report does not
claim full live pipeline or production readiness. State: [PHASE-23-EXECUTION-STATE.json](PHASE-23-EXECUTION-STATE.json).
Recovery: [Phase 22 report](PHASE-22-EXECUTION-REPORT.md).

## Completion matrix

| Requirement | Status | Evidence |
|---|---|---|
| Pipeline timings | VERIFIED for available paths | Optional monotonic spans for admission, source selection, DNS, HTTP, browser attempts, extraction, enrichment, validation, freshness, deduplication, filtering, formatting and category delivery. Source/handler spans overlap; not additive. |
| Provider usage | VERIFIED offline | Low-level Groq/Gemini/Tavily attempts and outcomes, retry/failover/circuit/rate-limit counters, model identity and available reported usage. Missing tokens remain Unknown; no pricing estimates. |
| Source metrics | VERIFIED offline | Bounded catalog-ID buckets and `other`, per-source duration/transport/outcome/candidates/verification/rejection/duplicates/evidence ratio; existing SourceDiagnostic rows retained. |
| Accuracy | VERIFIED on fixed corpus | 12 positive opportunities across six categories, six closed-event negatives, 36 field assertions including 18 unsupported claims, five preference cases and duplicate control. Actual outcomes below. |
| Concurrency | VERIFIED simulated | A-G scenarios and 1/10/25/50/100-user bursts; separate request/admission/completion/rejection counters, no task retention after workload. |
| Resource measurements | VERIFIED sampled | Python heap plus OS RSS/peak working set, active/pending job and source/provider/DNS/HTTP metrics. Browser resource measurement unavailable while transport is disabled. |
| Reproducibility | VERIFIED counts/results | Two runs match fixture SHA, outcomes, admission/fetch/result counts and synthetic response usage. Wall times vary; no fabricated identical timing claim. |
| Privacy/bounds/disabled behavior | VERIFIED offline | Fixed labels, capped series/samples/source buckets/models, no raw requests or credentials; disabled metrics preserve pipeline output. |
| Regression | VERIFIED offline | **268 unit passed / 1 platform skip; 96 integration passed**. Compile/infrastructure/JSON/diff checks passed. |

## Implementation and ownership

`app/runtime/metrics.py` holds optional bounded in-process counters and rolling
samples. Context variables attribute source child tasks without user labels.
`ResearchService` owns a collector, the runtime shares it with admission, and
shutdown logs aggregates through the existing redacting logger. `METRICS_ENABLED`
defaults false. No metrics server, database, service, framework, cache, source
routing optimization or singleflight implementation was introduced.

Source and API transports now use owned public-only async DNS. See Phase 22
recovery for security/timeout changes; observability did not relax evidence,
freshness, source policies, filters, failover or category isolation. Common provider
claim application reuses MetadataEnricher/EvidenceValidator, rather than adding a
competing validator. ProviderManager proposals without access receipts remain unused.

## Reproducible environment and commands

Python 3.13.15; Windows-11-10.0.26300-SP0;
`aiohttp 3.14.5`, `aiogram 3.34.0`,
`playwright 1.65.2`, `pydantic 2.14.4`.
Fixture version `phase23-v1`, SHA256 `caa28cb54c56f15d7e7b6096fe2a9ca59606b158a2dbc1cc501ae4d0fdc41d84`.
Seed 0; three running plus three pending jobs; provider responses simulated only.
Use the repository `.venv`, with each benchmark process bounded to 60 seconds.
The offline runner bounds each test suite to 90 seconds and disables live AI/search.

```powershell
.\.venv\Scripts\python.exe scripts/benchmark_research.py --output docs/loop-engineering/phase-23-evidence/baseline.json
.\.venv\Scripts\python.exe scripts/benchmark_research.py --output docs/loop-engineering/phase-23-evidence/baseline-repeat.json
.\.venv\Scripts\python.exe scripts/run_offline_regression.py
.\.venv\Scripts\python.exe -m compileall -q app tests scripts
.\.venv\Scripts\python.exe scripts/validate_agent_infra.py
git diff --check
```

Artifacts: [baseline](phase-23-evidence/baseline.json),
[repeat](phase-23-evidence/baseline-repeat.json),
[comparison](phase-23-evidence/reproducibility.json),
[final verbose regression](phase-23-evidence/final-regression-verified.txt),
[bounded public HTTP check](phase-23-evidence/public-http-check.json).
Execution state checks parse Phase 22/23 JSON, enforce status vocabulary, verify
linked files and check root recovery state/counters. Validation evidence is in
`phase-23-evidence/validation.json`.

## Measured baseline — simulated partial pipeline

Transport is injected before actual extraction/validation/freshness/filtering;
formatting and task admission are real. Detail-page enrichment is disabled in the
fixtures. DNS, live HTTP, browser rendering and actual Telegram delivery durations
are **unmeasured**, not zero. A direct client probe correctly reports
`PLAYWRIGHT_DNS_PINNING_UNAVAILABLE`. Final useful batch time is measured where
available; there is no streaming-first-item delivery claim.

| Scenario | Requested | Accepted into queue | Completed | Rejected | Fetches | Yield | p50 ms | p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A_single | 1 | 1 | 1 | 0 | 1 | 1 | 31.15 | Unknown |
| B_repeated | 30 | 30 | 30 | 0 | 30 | 30 | 19.16 | 26.54 |
| C_equivalent_concurrent | 25 | 6 | 6 | 19 | 6 | 6 | 56.92 | Unknown |
| D_mixed_categories | 12 | 12 | 12 | 0 | 12 | 10 | 39.53 | Unknown |
| E_source_timeout | 3 | 3 | 3 | 0 | 3 | 0 | 16.61 | Unknown |
| F_1_users | 1 | 1 | 1 | 0 | 1 | 1 | 24.66 | Unknown |
| F_10_users | 10 | 6 | 6 | 4 | 6 | 6 | 74.60 | Unknown |
| F_25_users | 25 | 6 | 6 | 19 | 6 | 6 | 72.31 | Unknown |
| F_50_users | 50 | 6 | 6 | 44 | 6 | 6 | 76.17 | Unknown |
| F_100_users | 100 | 6 | 6 | 94 | 6 | 6 | 74.53 | Unknown |
| G_closed_adversarial | 6 | 6 | 6 | 0 | 6 | 0 | 32.77 | Unknown |

No jobs were cancelled in these short baseline bursts; cancellation is exercised
by controlled runtime/transport tests. Latencies contain completed jobs only.
p95 is withheld below 20 completed samples; no scenario supports meaningful p99.
Per-scenario min/max, throughput, timeouts, resource samples, source diagnostics
and counters are present in JSON. `E_source_timeout` is an injected timeout
outcome, not a measured slow external server.

The mixed workload returned 10 of 12 labeled valid opportunities: precision 1.0,
recall 0.8333, F1 0.9091; zero category mismatches and six correctly rejected closed
events. The two false negatives were Hackathons with mandatory pre-search
preferences: composed Schema.org excerpts do not satisfy the current verbatim
preference-evidence requirement. The positive fixture contains open status, but
that fact is not preserved into mandatory field evidence. This is a measured
accuracy weakness, not an excuse to relax proof. All 36 financial/deadline/eligibility
assertions matched labels; all 18 unsupported claims were rejected. Filter mismatch
rate was 0/5; duplicate input 2 produced 1 result. This tiny corpus is not a
production accuracy estimate or proof against every adversarial input.

Source processing dominates the repeated fixture run; nested spans measured:
`stage.source.seconds` 384.30 ms aggregate, `stage.extraction.seconds` 49.29 ms aggregate, `stage.validation.seconds` 37.41 ms aggregate, `stage.formatting.seconds` 25.43 ms aggregate. Do not sum overlapping stages to infer wall time. Per-category
source buckets appear in the mixed artifact, but fixture timing differences do
not justify production source routing or exclusion. Unstop live HTTP yielded no
candidates; Devfolio yielded 28 title-grounded candidates, with current-open
acceptance still unproven.

The B workload performed 30 fetches and
30 extraction passes for 30 equivalent
requests. **29 repeated fetch/extraction operations** are potential reuse candidates;
this is not a demonstrated cache saving. C admitted six equivalent requests and
performed six fetches/extractions: five potentially coalescible operations. Other
requests were rejected, not magically coalesced. Ordinary deterministic fixtures
made zero provider calls, so no AI-cache benefit can be claimed for them. Fixture
content is identical by construction; candidate/content fingerprint reuse remains
an optimization hypothesis, not a cache implementation.

The separate failover fixture counted two attempts (Groq failure, Gemini success),
one failover and synthetic response-reported usage 11 input / 7 output / 18 total
tokens. This is **fixture metadata**, not live/billed consumption. The Gemini 503
fixture counted exactly two attempts, one failure, one retry and one success;
elapsed 1.005s includes the real bounded
one-second retry delay. Token usage absent on an attempt remains Unknown.

OS RSS was 65777664 bytes; peak working set 67878912 bytes;
Python traced peak 530127 bytes. RSS includes interpreter,
libraries and unrelated allocator retention; Python heap excludes native browser
memory. All workload task registries returned to zero. Bounded metric history is
intentional retained state; these brief runs do not prove absence of long-running
RSS growth. Actual browser resources remain unmeasured.

## Review, failure investigation and limits

Targeted groups passed (27, 56, 31 and 46 tests during recovery); the complete
final suite supersedes those intermediate counts. Final pytest times: unit 15.30s,
integration 34.02s; supervised process times 26.28s and 44.35s. One existing skip is
Windows lacking socket.sendmsg. pytest-asyncio emits a loop-scope deprecation
warning. No test was skipped/deleted/weakened to obtain a pass.

Diff review corrected stale urllib fixtures, provider access receipts, a forced
sync SDK fixture, SDK aclose, Retry-After counter/parsing interference, deterministic
request attribution and disabled-browser classification. Final self-review covered
changed callers, cancellation and close paths, source policies, evidence conflicts,
metric cardinality/privacy and synthetic/live distinction. Full live/provider/
Telegram acceptance remains unknown. Hard real-time preemption of arbitrary
synchronous/native operations is not established; browser lifecycle remains tied
to blocked 22A. No unsupported configuration or hook trust change was made.

## Phase 24 priorities supported by evidence

1. Resolve browser connection isolation and dependent lifecycle gates before
   public release. Recover verbatim preference evidence for valid Schema.org
   Hackathons without manufacturing open status; add a pipeline regression.
2. Design a bounded public-response/evidence TTL cache preserving source policy,
   freshness, filter and user isolation. The synthetic B workload has 29 duplicate
   operations; measure live-safe usefulness before choosing TTLs or savings targets.
3. Evaluate singleflight for equivalent accepted concurrent public requests; C has
   five duplicate operations. Cancellation ownership and independent user delivery
   must remain explicit. Do not treat rejected work as avoided cache misses.
4. Consider content fingerprints only after correct evidence propagation and
   freshness revalidation. Production provider/cache opportunities are Unknown;
   no live AI budget was authorized and deterministic fixtures already avoid AI.

These are next requirements, not implemented optimizations or verified savings.
Human checklist: authorized Telegram filters/reset/back/confirm/replay/cancel/
pagination/error and six-category journeys; interactive Codex trust review; secure
browser redirect/subresource/WebSocket/service-worker/UDP/QUIC tests once a real
egress boundary exists; bounded provider live acceptance only with explicit budget.

## Files created or modified in this recovery/Phase 23 mission

- `app/runtime/metrics.py`
- `app/utils/async_dns.py`
- `app/research/fetchers/async_transport.py`
- `app/research/fetchers/__init__.py`
- `app/runtime/in_memory_task_manager.py`
- `app/research/orchestrator.py`
- `app/research/enrichment.py`
- `app/services/research_service.py`
- `app/utils/urls.py`
- `app/ai/manager.py`
- `app/ai/providers/groq.py`
- `app/ai/providers/google_gemma.py`
- `app/research/search/tavily.py`
- `app/main.py`
- `app/config/settings.py`
- `app/sources/registry.py`
- `app/ai/validators/evidence_validator.py`
- `app/freshness/checker.py`
- `app/research/parsers/__init__.py`
- `app/research/extractors/base.py`
- `app/research/extractors/__init__.py`
- `app/research/browser/playwright_client.py`
- `app/opportunities/deduplication.py`
- `app/filters/engine.py`
- `app/platforms/telegram/formatters/response_formatter.py`
- `app/platforms/telegram/handlers/research.py`
- `app/platforms/telegram/handlers/sources.py`
- `.env.example`
- `tests/conftest.py`
- `tests/unit/test_recovery_transport.py`
- `tests/unit/test_recovery_evidence.py`
- `tests/unit/test_phase23_metrics.py`
- `tests/unit/test_phase22_pagination.py`
- `tests/unit/test_os017_metadata_and_groq.py`
- `tests/unit/test_os019_metadata_and_resilience.py`
- `tests/unit/test_os020b_reliability_remediation.py`
- `tests/integration/test_os017_enrichment_pipeline.py`
- `scripts/benchmark_research.py`
- `docs/engineering/performance.md`
- `docs/engineering/security.md`
- `docs/engineering/INDEX.md`
- `docs/loop-engineering/PHASE-22-EXECUTION-STATE.json`
- `docs/loop-engineering/PHASE-22-EXECUTION-REPORT.md`
- `docs/loop-engineering/PHASE-23-EXECUTION-STATE.json`
- `docs/loop-engineering/PHASE-23-EXECUTION-REPORT.md`
- `PROJECT_MEMORY.md`
- `.loop-engineering-state.json`
- `docs/loop-engineering/phase-23-evidence/`: synthetic baseline/repeat/comparison,
  verbose regression/validation and the public HTTP summary artifacts.

All other pre-existing dirty Phase 17–22 work remains preserved. Infrastructure
compatibility validation passed; no global package install, commit or push occurred.
Future sessions should read PROJECT_MEMORY.md, Phase 23 state/report and linked
Phase 22 recovery status, then `git status`; do not rerun historical work blindly.
