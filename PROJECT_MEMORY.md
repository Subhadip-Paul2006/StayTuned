# StayTuned Project Memory

Concise, current resume summary. Detailed requirements and historical evidence live in the linked PRDs and phase reports, not in this file.

## Identity and implemented architecture

- StayTuned (older code/docs also call it Opportunity Scout) is a Python 3.13, asyncio Telegram research bot covering six categories. Telegram is the implemented interface; Discord remains scaffold/planned.
- Stateless by design: no database, Redis, saved profiles, or persistent research results. Requests use volatile `RequestContext`; runtime owns bounded tasks/rate limiting and cleanup.
- Research path: Telegram handlers → `ResearchService` → `ResearchOrchestrator` → `SourceRegistry` / policy-aware `PageFetcher` → deterministic extractors → evidence validation and freshness → deduplication/formatting → Telegram.
- Optional enrichment uses `ProviderManager` sequential failover and deterministic-first behavior, bounded process/job budgets, circuit breakers, and auth-only credential rotation. Evidence citations remain mandatory.
- Hackathon selection opens user/chat/message-scoped preferences and waits for explicit confirmation; the other five categories retain immediate research. See Phase 18 report.

## Verified current baseline

- Latest verified offline regression (Phase26/27,2026-12-04):306 unit+197 integration passed,1 Windows socket.sendmsg skip; separate90s process bounds. Final logs report no unclosed sessions/connectors/pending-task warnings. Offline evidence only.
- Phase 21 corrected unknown subtype/category family fallbacks so they no longer fabricate Hackathons; valid six-category mappings remain covered.
- Phase 22 release decision is **NO-GO**: hostname browser transport remains fail-closed; provider evidence is consolidated offline; browser-dependent lifecycle acceptance remains partial, and live Telegram acceptance is pending. Pagination, credential redaction, and runtime supervision were verified offline. See `docs/loop-engineering/PHASE-22-EXECUTION-REPORT.md`. Repository `.venv` is the intended Python 3.13.15 environment; it contains `aiogram 3.34.0`, satisfies all six direct dependency specifiers, and passes `pip check`. See `docs/loop-engineering/PHASE-21-EXECUTION-REPORT.md`.
- Current branch remains `main`, HEAD `1c6403559929a1548e3cfbc77d090f094d664f30`. Extensive uncommitted Phase17–25 changes remain in the worktree; preserve them. No commit/push.

## Decisions and constraints

- Preserve statelessness and existing source access policies; no database/Redis, new external service, Discord runtime, or AWS deployment without a separately authorized task.
- Do not weaken DNS pinning, evidence/freshness checks, rate limits, bounded deadlines, cancellation, user isolation, credential privacy, or test assertions.
- Use only the existing authenticated Codex subscription, minimize allowance, no API billing/add-on credits/resets, respect actual limits. Subscription use may count against both five-hour and weekly allowance; no selector is supported. Full policy: `docs/engineering/quota-policy.md`.

## Active phase and resume

- Completed infrastructure phase: **Phase 20 — AI Agent Infrastructure and Context Engineering**. State/report: `docs/loop-engineering/PHASE-20-EXECUTION-STATE.json` and `docs/loop-engineering/AI-AGENT-INFRASTRUCTURE-EXECUTION-REPORT.md`.
- Latest phases: **Phase26 stabilization and Phase27 release acceptance**, independently executable offline work verified; overall both PARTIAL because secure browser/live/human gates remain. Active state/report: `docs/loop-engineering/PHASE-27-EXECUTION-STATE.json` and `PHASE-27-EXECUTION-REPORT.md`. Phase22 remains OPEN:22A BLOCKED/22D PARTIAL. Next: approved isolated renderer and all-protocol tests, then dependent lifecycle and authorized live/human acceptance.
- For a new task, resume by reading this file, the latest phase state/report, and `git status --short --branch`, then select the next unresolved requirement. Do not reread old PRDs/reports unless active work needs them.
- Entry index and task routing: `docs/engineering/INDEX.md`. Execution protocol: `PLANS.md`.

## Historical records

Keep historical PRDs and execution reports intact. The roadmap through OS-020 is tracked in `.loop-engineering-state.json`; detailed Phase 00–19 history is in `docs/loop-engineering/`. Historical documentation can contain stale statuses; use current source and latest verification as truth.

## Original Phase 22 checkpoint (historical)

- 2026-12-04: 229 unit passed, one platform skip, 96 integration passed. Phase 22 report/state were active. Browser hostname transport remains blocked; provider provenance and DNS/worker lifetime are partial. Release NO-GO.


## Phase 22 recovery / Phase 23 verified checkpoint

- 2026-12-04: 268 unit passed, 1 Windows socket.sendmsg skip; 96 integration passed under 90-second suite bounds. Compilation, infrastructure/state validation and diff checks passed. No commit/push or live AI/Telegram messages.
- Common Groq/Gemini field mutation boundary requires authorized fetched evidence; provider URL lists alone are insufficient. Source and API HTTP use owned async public-only DNS and connections; legacy injected sync SDK tests are not a production cancellation guarantee. Browser hostname rendering stays fail-closed.
- Optional bounded `METRICS_ENABLED` instrumentation and `scripts/benchmark_research.py` implemented. Two benchmark runs matched outcomes/counts. Synthetic 100-user burst: 6 accepted/completed, 94 rejected with active3/pending3. Mixed accuracy: 10TP/6TN/0FP/2FN, precision1/recall0.8333; Hackathon evidence propagation causes two false negatives. No production performance or cache-saving claim.
- Bounded public HTTP: Devfolio200, 28 title-grounded candidates; Unstop200, zero candidates. Live browser, current-open candidate acceptance, Telegram and provider acceptance remain unverified. Release NO-GO; see Phase 22 recovery and Phase 23 reports.

## Phase24/25 verified checkpoint (2026-12-04)

- 286 unit+110 integration passed,1 Windows socket.sendmsg skip;90s suite process bounds. Detailed final log: `docs/loop-engineering/phase-25-evidence/final-regression.txt`.
- Structured event-bound fetched-document references recover original corpus12TP/6TN/0FP/0FN; unsupported18/18 claims rejected; all18 Hackathon preference combinations tested. Future events/stock do not prove open applications; cancellation/registration/deadline evidence stays distinct.
- Runtime-only bounded public discovery cache, independent singleflight waiters, TTL/policy/config/category invalidation, exact-content snapshots and per-user final filtering implemented. Custom/private/auth sources excluded. Cache64 combined entries/8MiB serialized key+value, no persistent user data.
- Opt-in routing/adaptive AI/standard budget stopping implemented; defaults routing/adaptive false and deep. Existing admission3+pending3 retained; host HTTP pacing includes redirects.
- Repeated benchmark rich results/admission equivalent: warm30 fetches→1; grounded provider fixture10 simulated attempts→1. No actual billed usage or production speedup claim. Some cold/concurrent cases are slower. Retention300 requests leaves2 entries/10,869 serialized bytes before shutdown and0 after.
- Docker daemon unavailable; WSL namespace works but Python/Node/browser runtime absent. Browser remains fail-closed;22A BLOCKED/22D PARTIAL. Live Telegram/provider/browser and interactive hook trust acceptance unperformed. Release NO-GO.
- Central quota policy unchanged; no extra billing, commit or push.
- Final cleanup tracing found a filter test fixture opening unrelated detail enrichment without closing its owner. Existing item-limit0 plus `finally` teardown fixes test isolation; assertions/application logic preserved. Allocation/owner diagnostics are in Phase25 evidence.

## Phase26/27 verified checkpoint (2026-12-04)

- Corrected terminal shutdown/admission, retained cleanup/retry and bounded waits, numeric-IP browser gap, cross-event JSON-LD evidence, explicit incompatible structured category types, active Telegram timeout/busy feedback, bounded rate/menu registries, finite settings/timezones, actual rendered-source TTL/ranking and TTL key invalidation. Added chat/user-owned `/cancel` with no late results; real Telegram remains unverified.
- Original corpus12TP/6TN/0FP/0FN retained. Independent60-case synthetic corpus12TP/48TN/0FP/0FN; optional eligibility stays Unknown in12 accepted adapter-only fixtures. No production recall/full-field completeness claim.
- Repeated simulated10–1000ms network comparisons preserve results/admission;1s delay p95~2064→1052ms, p50~1028→1035ms. Cache reduces24 fetches→4 per100-request batched workload. Cold/local overhead persists; retain3+3 admission and off/off/deep optional defaults. Grounded provider fixture10→1 simulated attempts, never billed savings.1000-request repeated soak has bounded retained state and zero remaining owners after each interval.
-49-source matrix:31 current compatibility Unknown,10 browser dependent,8 restricted. Two permitted public HTTP checks Devfolio/Unstop returned200; no new open-result/live browser/provider/Telegram acceptance. Python3.13.15/pip check/timezone/import/no-token startup smoke verified; vulnerability scanner and Linux runtime unavailable.
- Full intended release NO-GO. Native hostnames and numeric IPs fail-closed. No provisioning/firewall/trust/billing changes, extra API use, DB/Redis, commit/push or deployment. Reports and operations guide contain next provisioning/live acceptance steps.
