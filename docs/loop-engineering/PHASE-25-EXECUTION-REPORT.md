# Phase 25 — Intelligent Optimization

2026-12-04; `main` at `1c6403559929a1548e3cfbc77d090f094d664f30`, preserved dirty worktree. **VERIFIED offline**, production release **NO-GO**. Phase22A remains BLOCKED and22D PARTIAL. Phase24's report records shared recovery, cache, provenance and lifecycle decisions.

## Acceptance matrix

| Requirement | Status | Implementation and evidence |
| --- | --- | --- |
| 25A routing | VERIFIED offline | Opt-in deterministic secure-transport/priority/health ranking, then bounded actual source history at5 samples; all sources retained. Ranking/coverage tests. |
| 25B targeted AI | VERIFIED offline | Missing applicable fields, deduplicated candidate windows, literal compact evidence, per-job serialized provider budget; actual fetched-source proof for Groq/Gemini. |
| 25C concurrency | VERIFIED offline | Measured existing3 active+3 pending admission; retained HTTP8/perhost2/DNS4; paced actual HTTP redirects and browser attempts; no second scheduler or speculative increase. |
| 25D stopping | VERIFIED offline | Opt-in standard strategy stops only on verified deduplicated preference-compatible results and successful complete source coverage. PARTIAL/BUDGET_LIMITED diagnostics and warning; default deep. |
| 25E consolidated verification | VERIFIED offline | Repeated A–G/1–100-user/300-retention benchmarks; equivalent rich results/admission; final286 unit+110 integration passes,1 platform skip. |

## Decisions, configuration and changed files

New `app/research/optimization.py` holds bounded64-bucket public source/category observations and compact literal candidate excerpts. Warm/coalesced replays do not inflate routing history. All sources remain eligible; current insecure browser transport ranks unavailable. Defaults keep `SOURCE_ROUTING_ENABLED=false`, `ADAPTIVE_AI_ENABLED=false`, `RESEARCH_STRATEGY=deep`, minimum source coverage3 and verified result target5. Changing opt-in strategies is explicit because partial coverage can miss opportunities.

`app/research/orchestrator.py` performs deterministic stale/closed rejection and deduplication before useful AI, requests missing fields with explicit category/event/accessed URL, and accounts provider calls through per-job budget locking including lock-wait time. Accepted facts remain grounded in the full fetched document even when the prompt is compact. Complete accepted enrichment may be reused on an exact-content refresh; unresolved fields are retried. Summary-only or new-event dispatch whose output cannot be applied is avoided; this logical dispatcher count is not billed request usage. `app/research/enrichment.py` permits the existing common page-field adapter for both Groq and Gemini, still requiring independently accessed citations. Provider failover/source restrictions remain in force.

`app/research/fetchers/{__init__,async_transport}.py` reserve bounded host pacing slots before actual HTTP hops, including redirects; delays honor the catalog and at least1s. Browser attempts share pacing; browser security remains fail-closed. Concurrency was retained because measured cold/concurrent overhead did not justify higher limits. Cache/singleflight ownership and budget attribution are described in Phase24.

Additional changed files: `app/config/settings.py`, `app/runtime/metrics.py`, `app/platforms/common/response_models.py`; new `tests/unit/test_research_optimization.py`, `tests/integration/test_pipeline_optimization.py`; `scripts/benchmark_optimization.py` and benchmark support changes; `.env.example`, `docs/engineering/{INDEX,architecture,performance,reuse-and-optimization}.md`, Phase24/25 reports/states/evidence, Phase22 recovery, `PROJECT_MEMORY.md`, `.loop-engineering-state.json`. Shared structured provenance/tests/runtime files are enumerated in Phase24. The filter fixture cleanup is in `tests/integration/test_user_journey_validation.py`. Preexisting Phase17–23 work was preserved; no commit/push.

## Actual measurements

[Final benchmark](phase-25-evidence/final-benchmark.json), [independent repeat](phase-25-evidence/repeat-benchmark.json), [equivalence checks](phase-25-evidence/reproducibility.json), [supplemental decisions](phase-25-evidence/decisions.json). Application-content hashes match current source and repeated runs. Scenario labels/corpus targets are unchanged from Phase23, whose historical artifacts remain intact. Before/after both use the corrected secure implementation; after enables Phase24/25 mechanisms.

| Measurement | Before | After |
| --- | --- | --- |
| 30 equivalent sequential requests | 30 fetches, p50 15.01ms | 1 fetch, p50 4.77ms |
| 25 simultaneous requests | 6 fetches, p50 18.93ms | 1 fetch, p50 36.79ms; same6 admitted/19 rejected |
| 100-user burst | 6 completed/94 rejected, p50 29.75ms | Same admission, p50 48.40ms |
| 300 sequential requests | 300 fetches, p50 15.21ms | 1 fetch, p50 5.16ms; 2 entries/10,869 serialized bytes |
| Grounded10-request provider fixture | 10 simulated attempts; reported500 input/200 output tokens | 1 attempt; reported50/20; equivalent evidence-backed results |
| Fresh identical content fixture | 10 actual fixture fetches | 1 simulated provider attempt across10 fetches |
| Supplemental deep/standard fixture | 3 fetches/~161ms, COMPLETED | 1 fetch/~19ms, PARTIAL; same1 verified duplicate-event result |
| Supplemental literal prompt fixture | 38,070 characters | 995 characters; not a token measurement |

All paired rich opportunity/evidence result digests and admission counts match; repeated runs agree. One routing fixture moves public ahead of dynamic while retaining both sources. Unsupported summary dispatcher fixture1→0 is a logical call reduction, not a wire/billing claim. Provider token values are fixture-reported synthetic usage; real tokens/cost remain Unknown. No live AI was called.

The unchanged mixed accuracy corpus improved from10TP/6TN/0FP/2FN to12TP/6TN/0FP/0FN through actual evidence recovery. Cross-category field assertions36/36, unsupported claims18/18 rejected, filter cases5/5, duplicate2→1;18 Hackathon preference combinations also pass. This small deterministic corpus is not a production recall estimate. Standard mode's supplemental fixture intentionally has duplicate results; it does not prove equal recall on arbitrary sources. Literal window compaction can omit useful context, so adaptive mode is opt-in and rejects unsupported responses.

Memory measurements are process/tracemalloc observations, not a proof of total RSS bounds. The serialized-cache cap excludes object overhead, bounded separately by entries. Successful retention shutdown shows zero cache entries/bytes/flights and zero remaining benchmark tasks. Noncooperative cancellation tests retain ownership and deny new work rather than pretending hard termination.

## Verification and corrective loop

Final separate suites: **286 unit passed/1 skip;110 integration passed**, under90s per suite. The complete log records measured timings. [Complete verbose evidence](phase-25-evidence/final-regression.txt). The skip is Windows lacking `socket.sendmsg`; pytest-asyncio also warns about an unset default fixture loop scope. Configuration/infrastructure, compilation, state/artifact hashes and diff checks are recorded in [validation.json](phase-25-evidence/validation.json).

Focused regressions cover routing history/bounds, both provider citation paths, literal excerpts, pacing, atomic per-job budgets, successful-source coverage, unknown metadata, all preference combinations, fingerprint reuse, cancellation-resistant cleanup and cleanup continuing after one owner fails. Earlier Phase24 fixture/catalog and clock failures and the dedup-open receipt defect are documented in its report. Final review corrected false source-budget-delta attribution, incomplete enrichment caching, unsupported empty admission, pre-start orphan ownership, event-vs-registration status and cleanup-error short-circuiting. No test assertion was weakened or skipped to produce passing results.

Final log review found an unclosed aiohttp session. Allocation/owner tracing identified `test_ephemeral_filters_actually_affect_orchestrator_results`: supplied candidates still triggered unrelated real detail enrichment, and the fixture omitted orchestrator cleanup. The fixture now sets the existing enrichment-item limit to0 and closes its owner in `finally`; every filter assertion remains intact. Application logic was unchanged. Evidence: `cleanup-allocation.txt`, `cleanup-owner.txt`, `cleanup-fixed.txt`. An initial debug+tracemalloc5 diagnostic exceeded its90s bound; debug-only with ambient enrichment settings returned109 pass/1 source-timeout failure. Repeating with the regression runner's explicit offline enrichment/search settings returned110 pass and identified the fixture. These diagnostic failures are not counted as passing release gates. The final normal gate was rerun after fixture correction.

Reproduce with existing `.venv`:

```powershell
.venv\Scripts\python.exe scripts/run_offline_regression.py
.venv\Scripts\python.exe scripts/benchmark_optimization.py --phase 25 --output <new-output.json>
.venv\Scripts\python.exe scripts/validate_agent_infra.py
.venv\Scripts\python.exe -m compileall -q app tests scripts
git diff --check
```

Run benchmarks with a finite outer process timeout90s. Do not overwrite historical evidence. See the engineering reuse guide for switches and limits. No global install, paid service, DB/Redis, deployment or hook-trust change occurred. Central quota policy is retained without another investigation.

## Remaining release gates and Phase26

Release **NO-GO**: an enforceable secure browser renderer is unavailable; dependent process/lifecycle guarantees remain partial. Docker daemon unavailable; WSL namespace works but lacks required execution/browser runtimes. Bounded async teardown does not establish hard preemption of synchronous/native operations. Browser destination security was not weakened.

Actual live Telegram, secure-browser/public-browser and provider acceptance were not performed. Human-only Telegram and interactive Codex hook trust remain separate gates. Manual checklist: all six category journeys; Hackathon confirmation with zero pre-confirmation AI/research,18 combinations/unknown/deadline boundaries, two users/chats, stale/duplicate callbacks, pagination/cancel/error; source restriction/redirect/DNS rejection; standard partial warning; repeated warm discovery with independent filtering; cancel one/all shared users; controlled start/stop and no leaked tasks/connections.

Recommended Phase26 executable order: provision an approved enforceable all-protocol renderer and prove DNS/destination isolation; finish22D browser lifecycle checks; profile cold/concurrent overhead with comparable workload before tuning; run explicitly authorized bounded live source/provider/Telegram acceptance. Further accuracy corpus expansion should use independently labeled evidence rather than inferred model output. Phase24/25 offline completion does not close Phase22 or establish production readiness.
