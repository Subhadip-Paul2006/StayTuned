# Phase 24 — Public Discovery Reuse and Recovery

Verified offline on 2026-12-04. Branch `main`, baseline HEAD `1c6403559929a1548e3cfbc77d090f094d664f30`, dirty working tree preserved. This report describes the Phase 24/25 task delta, not all changes since HEAD. Phase 24 is **VERIFIED within the offline scope below**. Release: **NO-GO**, because Phase 22A remains blocked and 22D partial.

## Requirement acceptance

| Requirement | Status | Evidence |
| --- | --- | --- |
| Recovery: Hackathon false negatives | VERIFIED offline | Original unchanged labels: 10TP/6TN/0FP/2FN → 12TP/6TN/0FP/0FN; recovered-baseline.json. |
| Recovery: secure browser | BLOCKED | isolation-capabilities.json; hostname navigation remains disabled. |
| Recovery: lifecycle | PARTIAL | Bounded close, retained failed ownership, admission cap, independent owner cleanup tests; no hard process-preemption guarantee. |
| 24A public cache | VERIFIED offline | Public catalog/config/category/policy identity, isolated copies, excluded private/custom/auth requests; discovery recovery tests. |
| 24B TTL/invalidation | VERIFIED offline | Injected monotonic expiry, deadline/current freshness, changed bytes/model/policy, unknown-empty and failure retry tests. |
| 24C singleflight | VERIFIED offline | Independent waiter deadlines, first/all waiter cancellation, capacity, own lifetime, orphan and uncooperative shutdown tests. |
| 24D fingerprint | VERIFIED offline | Exact document fingerprints, validated snapshots, fresh document evidence check; ten fresh fixture fetches require one fixture provider call. |
| 24E measurement/regression | VERIFIED offline | Two final benchmark runs, rich result digests/admission counts equal; final 286 unit +110 integration passed, one platform skip. |

## Root causes and decisions

Structured JSON-LD evidence previously lost application-open/type/mode claims between extraction, validation and freshness. Deduplication could select a summary without the open phrase and reject a valid receipt. The fix records document-block/node hashes, indexes, field paths and original values, checks exact event identity and fetched-source membership, and rederives supported claims. A serialized node is a reference payload, never a fabricated verbatim quotation. Future event dates and stock availability do not imply open applications. Registration start/deadline, cancellation, timezone timestamps, unknowns, unrelated nodes and unaccessed citations have adversarial coverage. Canceled/postponed events remain unavailable even across duplicate graph nodes.

Reuse stores serialized public discovery candidates and deterministic evidence, never personalized responses. Each caller repeats freshness, deduplication, preferences and formatting. Policy is checked before lookup and after shared work. Identity includes the registered full source configuration, category, access-policy catalog snapshot, relevant transport/model/budget settings and explicit schema version. Custom URL, authenticated, restricted, mismatched catalog and injected-client requests bypass sharing. No user ID, credential or raw page is stored in a key.

Only complete successful discovery or a narrowly recognized explicit category-bound empty document can populate the successful cache. Unsupported extraction, degraded/failed enrichment and ambiguous emptiness are retried. Exact text+HTML fingerprints permit extraction and accepted metadata reuse after a fresh fetch; incomplete critical fields remain eligible for useful enrichment. This is exact-content reuse, not similarity matching.

Each caller owns its timeout; the shared task has an independent bounded lifetime. One departing caller cannot cancel another. The final waiter cancels orphan work. Generation/ownership checks deny late cache population and post-shutdown delivery. Shutdown waits are bounded; cancellation-resistant work remains tracked and new work is refused. Other HTTP/provider owners still receive cleanup if reuse cleanup fails. Async cancellation is cooperative; no forced native/process termination claim is made.

## Configuration and bounds

See [configuration and design](../engineering/reuse-and-optimization.md) and `.env.example`. Defaults: public cache enabled, 64 combined entries, 8MiB combined serialized key+value bytes, HTML120s/API60s/dynamic30s; 16 flights/32 waiters; fingerprint300s. Each store receives half the combined limits. Known deadlines cap TTL; near-deadline TTL is at most15s. Keys are bounded to256 characters; entry count bounds Python object overhead separately from measured serialized bytes. Expiration is lazy and never serves expired entries. No scheduled prefetch or persistent user state.

## Before/after measurements

Final paired artifact: [final-benchmark.json](phase-24-evidence/final-benchmark.json); independent [repeat](phase-24-evidence/repeat-benchmark.json), [comparison](phase-24-evidence/reproducibility.json). Both use the same corrected runtime with reuse disabled/enabled, original fixed fixture labels and admission3+pending3. They do not compare different security policies.

| Workload | Before | After |
| --- | --- | --- |
| 30 sequential equivalent requests | 30 fetches; p50 15.00ms | 1 fetch; p50 5.26ms |
| 25 simultaneous requests | 6 admitted/19 rejected; 6 fetches; p50 22.27ms | Same admission; 1 fetch; p50 40.58ms |
| 300 sequential retention requests | 300 fetches | 1 fetch; 2 entries/10,869 serialized bytes; zero flights |
| Grounded provider fixture, 10 requests | 10 simulated attempts | 1 simulated attempt; same verified results |

Retention shutdown leaves zero entries/bytes/flights. Benchmark cases cover A–G, 1/10/25/50/100 users, failures, mixed filters, closed events and retention. Rich opportunity/evidence digests and admission outcomes match across pairs and repeated runs; retrieved-at timestamps are excluded from equivalence. Final artifacts identify dependency versions and the exact application-content SHA256. These are deterministic partial-pipeline simulations with tracemalloc overhead and very cheap fake network calls. Cold/concurrent latency regressed; reduced fetches do not prove universal speedup. No live tokens, costs, browser timings or production accuracy are claimed.

## Changed files and failures corrected

New runtime: `app/research/reuse.py`, `app/research/extractors/structured_evidence.py`. Updated: `app/research/orchestrator.py`, `app/research/extractors/structured_data.py`, `app/opportunities/{schemas,preferences}.py`, `app/ai/{client,validators/evidence_validator}.py`, `app/freshness/checker.py`, `app/research/browser/playwright_client.py`, `app/config/settings.py`, `app/platforms/common/response_models.py`, `app/runtime/metrics.py`.

New tests: `tests/unit/test_public_reuse.py`, `tests/integration/test_discovery_recovery.py`. Benchmark support: `scripts/benchmark_research.py`, `scripts/benchmark_optimization.py`; `.env.example`, engineering index/architecture/performance/reuse guide, this report/state/artifacts, Phase 22 recovery, project memory and root state. Additional shared Phase 25 files are listed in its report. Historical Phase 23 artifacts were not overwritten.

The initial integration run exposed a synthetic source registry whose selection allowed ETHGlobal while policy loaded the real restricted catalog. The fixture now returns its own explicit synthetic catalog for both paths; source restrictions/assertions remain intact (`test_os012_source_expansion.py`). A date-boundary fixture initially patched only one of two clock authorities; both are now controlled. A dedup/open-status failure required the application receipt fix above. Review also corrected pre-start orphan cleanup, incomplete empty-cache admission, retained cancellation-resistant work and cleanup-error propagation. See intermediate regression evidence; assertions were not weakened.

## Reproduction and remaining gates

From repository root with the existing `.venv`:

```powershell
.venv\Scripts\python.exe scripts/run_offline_regression.py
.venv\Scripts\python.exe scripts/benchmark_optimization.py --phase 24 --output <new-output.json>
.venv\Scripts\python.exe scripts/validate_agent_infra.py
.venv\Scripts\python.exe -m compileall -q app tests scripts
git diff --check
```

Regression runner bounds each verbose unit/integration subprocess to90s. Benchmark subprocesses were bounded to90s. Final combined log: [final-regression.txt](phase-25-evidence/final-regression.txt); final configuration/compilation checks: [validation.json](phase-25-evidence/validation.json). Offline platform skip is `socket.sendmsg` unavailable on Windows. See Phase 25 for cleanup diagnostic findings.

Read-only capability checks found unavailable Docker daemon and a working WSL network namespace, but no WSL Python/Node/browser runtime. No supported enforceable all-protocol renderer boundary is provisioned. No package, firewall or trust change was attempted. Phase22A is BLOCKED,22D PARTIAL; no unsafe browser fallback.

Manual/live release checklist: provision and verify isolated renderer egress/DNS/redirect/subresource/WebSocket behavior; validate real controlled browser start/cancel/close; verify all six Telegram categories, Hackathon defaults/change/reset/back/duplicate/stale/cancel/pagination and separate users; review SessionStart trust interactively; perform only explicitly budgeted provider/live source acceptance. None of these live checks was performed in this mission.

Recommended Phase26: secure renderer capability first; dependent lifecycle acceptance; profile measured cold/concurrent overhead before increasing concurrency; then explicitly authorized live acceptance. Continue independent Phase25 work without declaring Phase22 complete. Central quota policy remains unchanged: authenticated subscription, minimized usage, no extra billing or unsupported quota-pool selection.
