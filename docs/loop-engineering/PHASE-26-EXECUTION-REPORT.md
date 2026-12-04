# Phase 26 — System Stabilization and Performance Tuning

2026-12-04; branch `main`, baseline `1c6403559929a1548e3cfbc77d090f094d664f30` with the preexisting dirty Phase17–25 worktree preserved. No commit/push. **Overall PARTIAL**: independently executable offline work is verified;26B is BLOCKED and browser-dependent26C/22D remain PARTIAL. Full release remains **NO-GO**. Automatic transition to independent Phase27 work occurred.

## Requirement matrix

| Requirement | Result | Evidence and limits |
| --- | --- | --- |
| 26A defect recovery | VERIFIED offline | New stabilization/dispatcher/accuracy tests plus final complete regression. |
| 26B browser isolation | BLOCKED | Existing Phase24 capability evidence unchanged; no supported all-protocol renderer runtime provisioned. Numeric IP navigation now also fails closed. |
| 26C lifecycle | PARTIAL | Admission shuts before awaits; terminal reuse; bounded HTTP/DNS/runtime-owner waits, retained failures/retries. Actual isolated-browser processes/native preemption unverified. |
| 26D concurrent overhead | VERIFIED scoped profiling | Before/after catalog/key profiles and final instrumentation matrix. One redundant catalog load removed; no universal latency improvement claimed. |
| 26E delayed benchmarks | VERIFIED simulated scope | Six10–1000ms source delays, repeated equivalent results/admission, instrumentation and mixed burst cases; separate provider latency/timeout fixtures. |
| 26F capacity | VERIFIED offline decision |2/2,3/3,3/6,4/4 active/pending comparisons; retain3/3. Bursts1/10/25/50/100 equivalent/mixed. |
| 26G expanded accuracy | VERIFIED fixed synthetic scope |60 independently hand-labeled cases across six categories;12TP/48TN/0FP/0FN. Original labels/artifacts preserved. |
| 26H switches/TTL | VERIFIED conservative decision | Real catalog render-type TTL/ranking corrected; TTL changes invalidate identity; optional routing/adaptive/standard remain off/off/deep. |
| 26I stress/soak/faults | VERIFIED offline scope |1000 requests in10 bounded intervals, capacity comparisons, explicit timeout/cancellation/population/cleanup/DNS/HTTP/provider regressions. |

## Confirmed root causes and minimal corrections

| Severity | Defect | Correction and regression |
| --- | --- | --- |
| P1 | Public numeric-IP browser navigation did not constrain native alternate-protocol traffic | No real navigation without an enforced boundary; hostname and numeric IP tests assert no launcher call. Interception/flags/proxy settings are insufficient. |
| P1 | Successful reuse shutdown reopened discovery; runtime admission remained open during external cleanup | Terminal closed reuse and early admission close. Explicit clean restart creates fresh owners; incomplete owners deny restart. |
| P1 | Cancellation-resistant HTTP/DNS gather waits could exceed wait_for timeout; one cleanup failure could prevent other cleanup | Bounded wait with retained tasks/processes, terminal HTTP session admission, independent session/resolver/browser cleanup; controlled resistant-owner tests. |
| P1 | Runtime could discard failed research owners on restart or wait indefinitely for a cleanup coroutine/poller | Owned bounded cleanup tasks, retained failure state, polling/maintenance waits, explicit retry. Never report uncooperative work as terminated. |
| P1 | Broad title-adjacent text windows crossed JSON-LD events, creating four false matches | Exact title+official URL structured descriptions scope evidence before field/freshness validation; unrelated records cannot lend open status. Cache evidence schema version bumped. |
| P2 | Explicit incompatible structured category types were overwritten by requested catalog category | Preserve explicit Hackathon/Grant type through normal source-scope mismatch rejection. Generic Event remains catalog-scoped; no speculative keyword classifier added. |
| P2 | Active research deadline left Telegram progress without terminal feedback; busy reservation lingered | Bounded job-expiry callback and immediate busy-reservation release; dispatcher deadline/busy tests. |
| P2 | Rate-user and filter-menu registries had no hard cardinality bound; numeric configuration accepted non-finite values |4096 rate-user/512 menu caps, monotonic rate windows, finite numeric/concurrency/retry limits and installed-timezone validation. Full registries deny new admission without evicting active owners. |
| P2 | Dynamic TTL/ranking used a legacy access string, missing actual PLAYWRIGHT_PUBLIC/javascript_rendered catalog entries | Recognize actual enum/parser types, preserve conservative30s TTL, include TTL settings in cache identity. |
| P3 | Repeated full catalog construction during cache-key lookup | One current snapshot serves registered-source lookup and key material; public policy is still checked before and after awaits. |

Phase27 additionally recovered the missing user-facing cancellation acceptance path through a minimal chat/user-owned `/cancel` route. It reports pending cleanup honestly and suppresses late progress/results even if a downstream coroutine swallows cancellation. See Phase27 report.

## Measurements and interpretation

Artifacts under `phase-26-evidence/` are actual local measurements, not production predictions. `profile-before.json`/`profile-after.json` are intermediate cProfile checkpoints around the catalog change; `profile-final.json` is the reproducible current instrumentation matrix. Initial profile traces identify key/policy/catalog construction as substantial CPU work; the old fake registry repeatedly constructs SourceConfig records. Metrics add synchronous bookkeeping and tracemalloc magnifies allocations. No registry lock exists; admission between awaits is synchronous. Inclusive stage times overlap and are not summed as wall time. Shared-await scheduling/notification is included in reuse/end-to-end latency; real transport pacing is covered by controlled reservation/redirect tests rather than cheap fake network timing.

`network-benchmark-final.json` and `network-benchmark-repeat.json` compare the same corrected implementation with cache off/on. They warm imports, create fresh cache owners per batch and inject10/50/100/250/500/1000ms transport sleeps. Four25-user batches provide24 completed per-request samples per pair; p95 is calculated from actual samples, not medians. Rejected users are counted separately. Mixed-category/non-equivalent bursts and metrics/tracemalloc combinations are separate rows; never compare unlike instrumentation as a claimed speedup. Digests include delivered fields/evidence except retrieval timestamps. Reproducibility assertions compare counts/results/hashes, not noisy timing equality.

| Simulated source delay | Cache off p50/p95 | Cache on p50/p95 | Fetches off/on |
| --- | --- | --- | --- |
| 10ms | 34.26/61.63ms | 34.86/41.67ms | 24/4 |
| 50ms | 83.00/158.06ms | 92.94/112.05ms | 24/4 |
| 100ms | 130.22/250.12ms | 145.15/162.16ms | 24/4 |
| 250ms | 279.40/561.48ms | 285.19/303.53ms | 24/4 |
| 500ms | 534.13/1061.64ms | 526.08/541.59ms | 24/4 |
| 1000ms | 1027.68/2064.28ms | 1034.97/1052.29ms | 24/4 |

Each pair requested100, admitted/completed24 and rejected76; all paired/repeated rich results and admission match. No timing-equality assertion is made. The1s-source p95 changes2064.28→1052.29ms in this run; p50 is1027.68→1034.97ms, so this is a tail-latency result, not a universal improvement. Cache/provider switch comparisons are separately recorded in `configuration-decisions.json`.

The fixture's strongest measured benefit is reducing repeated work and queued-tail latency when network delay dominates. Cheap cold concurrent workloads can still regress. No increased production concurrency/default optional optimization is justified. `provider-latency.json` isolates ProviderManager fixture latency/timeouts/circuit behavior; no SDK/network/billing acceptance is implied. p95 is Unknown below20 samples, tokens/cost Unknown when unavailable. `reuse-provider.json` separately verifies grounded-result equivalence and10 simulated provider attempts→1; fixture-reported usage is never real billed usage.

`stress-soak.json` covers1000 sequential requests in10 independently cleaned runtime intervals, with cache/flight/task/rate registry, Python heap and OS process-memory observations. It is a bounded repeated soak with restarts between intervals, not a single uninterrupted production process. Cache limits bound serialized key+value bytes, with Python overhead separately bounded by entry count. RSS fluctuation and intentional bounded retention are distinguished from leaks; these artifacts are not a universal RSS ceiling. Active/pending capacity decisions consider rejection, completed throughput, latency and retained state together.

## Accuracy and security trade-offs

The original unchanged mixed corpus remains separately measured in `original-corpus.json`; expanded labels live in `tests/fixtures/phase26_accuracy.json`, with origins/reasons/supporting descriptions and explicit expected category/status/eligibility/preferences. These are independently hand-authored synthetic source fixtures, not model-generated ground truth or live pages. Expanded initial48 cases exposed4 false positives; after the event-scope fix those disappeared. Six explicit incompatible-type cases and six open-until timezone-offset positives extended the final corpus to60. Final12TP/48TN/0FP/0FN describes this fixed corpus only, not production accuracy. Field metadata can remain Unknown; actual eligibility and confirmed field counts are recorded instead of pretending all desired fields are complete. All12 accepted expanded fixtures retain Unknown eligibility in this deterministic-adapter-only setup with detail enrichment disabled. Classification/status accuracy is not full-field completeness, and no production metadata-completion claim is made.

Existing cross-provider unsupported-field36-assertion/adversarial18-claim tests, all18 Hackathon preference combinations, conflicts, cached deadline expiry, duplicate and freshness boundaries remain part of the complete suite. No mandatory evidence was relaxed. Exact structured record scoping can reject a fact found elsewhere on the page without an event-bound receipt; that conservative loss is intentional. Generic Event classification still depends on catalog scope, so this is not a general semantic taxonomy guarantee.

## Failures and verification loop

`regression-initial.txt` records the first expanded gate:298 unit passes/1 skip,188 integration passes and one mocked missing-browser diagnostic failure. The new production isolation guard correctly prevented that fixture from reaching a mocked launch. The fixture now explicitly models an established boundary while mocking the launcher; its executable-error assertions are unchanged and client cleanup added. Independent real-capability tests still prove no actual launch. No security guard was bypassed in production.

New accuracy tests exposed the four false positives above; labels were preserved, not edited to match output. Focused lifecycle and dispatcher tests passed after corrections. `pytest.ini` explicitly selects function fixture-loop scope, resolving the preexisting pytest-asyncio default warning. Full exact counts/timings are in the final gate and Phase27 report. No assertions were skipped/weakened. The sole existing Windows socket.sendmsg skip remains platform-justified.

## Changed files and reproducible commands

Runtime changes: `app/main.py`, `app/config/settings.py`, `app/runtime/{in_memory_task_manager,rate_limiter}.py`, `app/utils/async_dns.py`, `app/research/{reuse,optimization,orchestrator}.py`, `app/research/fetchers/{__init__,async_transport}.py`, `app/research/browser/playwright_client.py`, `app/research/extractors/{__init__,structured_data}.py`, `app/ai/validators/evidence_validator.py`, Telegram `handlers/{research,hackathon_filters}.py`. New tests: `tests/unit/test_phase26_stabilization.py`, `tests/integration/test_phase26_accuracy.py`, `tests/integration/test_phase27_acceptance.py`, `tests/fixtures/phase26_accuracy.json`. Existing mocked diagnostic fixture: `test_provider_resilience.py`; `pytest.ini` loop scope; `.env.example` safety comments.

New standard-library harnesses: `scripts/{benchmark_stabilization,benchmark_provider_latency,profile_stabilization,stress_stabilization,accuracy_stabilization,release_readiness}.py`. Reports/states/evidence, engineering operations/index/security/architecture/performance/reuse notes, README, Phase22 recovery, project memory and root state updated. A final task file manifest distinguishes this task from all older dirty changes. No new dependency, framework, service, persistent user data or deployment.

```powershell
.venv\Scripts\python.exe scripts/run_offline_regression.py
.venv\Scripts\python.exe scripts/benchmark_stabilization.py --output <new-output.json>
.venv\Scripts\python.exe scripts/benchmark_provider_latency.py --output <new-output.json>
.venv\Scripts\python.exe scripts/profile_stabilization.py --output <new-output.json>
.venv\Scripts\python.exe scripts/stress_stabilization.py --output <new-output.json>
.venv\Scripts\python.exe scripts/accuracy_stabilization.py --output <new-output.json>
```

Each suite is supervised under90s; benchmark subprocesses under120s; targeted groups45–60s. Current correctness/reproducibility and historical artifact preservation are checked in Phase27 validation evidence. Never overwrite Phase23–25 historical benchmarks.

## Remaining blockers and exact next task

22A/26B remain BLOCKED: no usable enforceable all-protocol renderer runtime.22D/26C remain PARTIAL for actual browser process/lifetime and arbitrary native preemption. No unchanged capability probes were repeated indefinitely, no runtime/privileged infrastructure installed, no firewall/trust/sandbox/TLS change attempted. Native hostname and numeric-IP navigation are disabled.

Next executable external-dependent task: provision an owner-approved isolated Linux renderer environment and demonstrate all-protocol destination enforcement, then browser process/cancellation/lifecycle and bounded live source acceptance. Provisioning/controlled-test requirements and human acceptance are in [operations.md](../engineering/operations.md). Independent Phase27 work proceeded; its report contains live/offline/operational readiness separately. No live AI budget, Telegram messages, AWS/Discord/DB/Redis, commit or push was used.

Final consolidated gate:306 unit+197 integration passed,1 Windows platform skip. See Phase27 for the isolated short-timer fixture correction, exact timings and preserved failed-run evidence. Final application digest and historical artifact preservation are in `phase-27-evidence/validation.json`.
