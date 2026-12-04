# Phase 27 — Production Readiness and Release Acceptance

2026-12-04; `main`, baseline HEAD `1c6403559929a1548e3cfbc77d090f094d664f30`, preserved dirty worktree. Automatic transition followed Phase26's independent offline work. **Overall PARTIAL; full intended release NO-GO.** No restricted HTTP-only release scope was substituted for the owner's product scope.

## Acceptance matrix

| Requirement | Status | Verified scope / remaining gate |
| --- | --- | --- |
| 27A Telegram journeys | VERIFIED offline | Real Aiogram dispatcher and fake Telegram transport, all18 Hackathon combinations, ownership/replay/expiry/reset/back/replacement/start abandonment, timeout/busy, partial/empty/error/retry/pagination/cancellation; existing six-category routes retained. Not live Telegram. |
| 27B sources | PARTIAL |49-source matrix;2 bounded live public HTTP200 responses. Full source-specific open-result/browser compatibility is unverified. |
| 27C providers/cost | VERIFIED offline | Existing failover, retry, circuit, auth-only rotation, budgets, actual fixture attempts, grounded claims, cache/fingerprint and new latency/timeout fixtures. Live APIs/cost Unknown. |
| 27D security | PARTIAL | Targeted current-delta review and controlled SSRF/evidence/isolation/exhaustion/lifecycle regressions; no penetration test; secure browser unavailable. |
| 27E configuration | VERIFIED offline | Conservative and offline profiles, finite bounds/timezone validation, no owner .env edit, native browser fail-closed. |
| 27F environment/dependencies | PARTIAL | Repository Python3.13.15, installed modules/timezones and pip check pass. Linux application execution and vulnerability scan NOT_RUN. |
| 27G operations | VERIFIED documentation/local scope | Startup, health/supervision, bounded cleanup/retry, failure response, cache/capacity, rollback and deployment checklist prepared; no deployment. |
| 27H human/live preparation | PARTIAL | Owner-only checklist ready; real Telegram/provider/browser and interactive hook trust acceptance NOT_RUN. |
| 27I consolidated regression | VERIFIED offline | Final counts/log, expanded/original corpus, benchmarks, soak, compile/infrastructure/dependencies/reference/hash/diff checks. |
| 27J release assessment | VERIFIED decision | NO-GO supported by mandatory browser and live/human gates. A decision is not deployment authorization. |

## User-visible reliability and evidence corrections

Phase26 fixed terminal shutdown/admission, retained failed cleanup, bounded resistant-owner waits, non-finite/unbounded settings, registry bounds, actual render-type TTL/ranking and cross-event JSON-LD evidence. The security review also closes numeric public-IP native rendering because it cannot constrain every browser-originated protocol. Exact affected files/severities are in the Phase26 report; no source restrictions, TLS, DNS pinning, evidence checks or provider policies were weakened.

An active managed research deadline previously could leave Telegram progress indefinitely. The task manager now awaits a bounded timeout notification; queue expiry and busy remain distinct. Busy rejection releases the user/chat reservation. Runtime cleanup phases retain their owner tasks after finite waits rather than discarding them or waiting indefinitely; retry is explicit and restart is refused until cleanup completes.

Cancellation acceptance exposed no user-facing cancel route. A minimal `/cancel` command now targets only the originating user+chat's active job. It reports cancelled only after the task completes, otherwise reports cancellation requested with cleanup pending. Other users/chats remain active. Late progress/result delivery and pagination population are suppressed after cancellation, including a downstream coroutine returning after a cancellation request. This uses the existing task registry and Aiogram router; no new task scheduler or persistent state. Managed-task and real-dispatcher command tests are automated simulations, not actual Telegram acceptance.

## Source compatibility and bounded live evidence

[Complete source matrix](PHASE-27-SOURCE-COMPATIBILITY.md), machine-readable details and environment: [readiness.json](phase-27-evidence/readiness.json).49 catalog sources classify as31 Unknown current compatibility,10 Browser dependent and8 Restricted. Parser availability/catalog timestamps do not prove live extraction or current-open opportunity evidence. Every record includes categories/access/transport/parser/evidence/freshness/browser/restriction expectations and dated catalog claims.

Exactly two permitted public HTTP targets were checked through the existing owned resolver-pinned transport: Devfolio hackathons HTTP200/190,032 body bytes and Unstop hackathons HTTP200/34,865 bytes. They are transport checks only; no new current-open candidate acceptance claim. No broad crawling, authentication, bot-control bypass or live browser occurred. Unavailable/restricted sources remain distinct from verified empty. Subsequent code changes affect cleanup/configuration, not relaxed connection security; final local transport fixtures remain authoritative for controlled behavior.

## Providers, configuration, environment and security review

All providers/search remain existing Groq/Gemini/Tavily abstractions. Deterministic-first extraction, mandatory provenance, policy-authorized accessed citations, source/category/config/schema identity, isolated JSON snapshots and independent final user filtering remain. Provider text/tool URLs are untrusted proposals; fields need event-bound fetched receipts. Source content never executes commands or changes policies/configuration. Cache failure/ambiguous empty/partial enrichment is not certified success. Existing redaction tests verify synthetic secrets and formatted tracebacks; reports/artifacts are scanned against configured secret values without printing them.

Cost evidence separates logical dispatch, simulated transport attempts/retries, fixture responses, reported usage and Unknown usage. Repeated grounded provider fixture10→1 calls and reported500/200→50/20 tokens are synthetic measurements, not real billing. The isolated latency fixture reports Unknown tokens/cost and preserves budget/circuit/timeout behavior. No pricing invented; no live Groq/Gemini/Tavily API request authorized or made by this mission.

Local readiness reports Python3.13.15, aiogram3.34.0, aiohttp3.14.5, Playwright1.65.2, Pydantic2.14.4, google-genai3.6.1, tzdata2026.6. `pip check` reports no broken requirements. These are installed versions, not claims of latest/secure versions. No suitable vulnerability scan ran. Linux/browser execution remains unavailable. The no-token runtime startup/shutdown smoke proves local imports/ownership only, with polling and optional providers/search disabled.

Conservative settings remain3 active+3 pending, cache64 entries/8MiB,120/60/30s TTL, routing=false, adaptive=false, deep strategy. New safe ceilings reject excessive concurrency/retries and NaN/infinity; invalid timezone fails clearly. Rate-user4096 and filter-menu512 bounds preserve active users while denying excess new admission. Owner `.env` values were not changed; offline test child environments explicitly disable optional providers/search. Generic HTTP detail enrichment is separately isolated in fixtures. No DB/Redis/framework/paid monitoring/service/deployment or hook-trust changes.

Review coverage is current task changes plus relevant existing source/URL/provider/user/cleanup paths and regression fixtures. It is not a comprehensive security penetration or supply-chain audit. Browser sandbox/egress, native lifecycle, actual third-party behavior and human UI remain mandatory residual risks.

## Final verification

**306 unit passed,197 integration passed,1 Windows socket.sendmsg skip;0 failures in the final saved gates.** Unit pytest36.20s/process55.63s; integration pytest53.76s/process79.70s, each process bounded90s. The unit gate was reused unchanged; integration was rerun after a test-only timer isolation correction. Combined evidence explicitly identifies this rerun. No unclosed sessions/connectors or pending/unhandled-task warnings were found.

Final evidence: [regression](phase-27-evidence/final-regression.txt), [validation](phase-27-evidence/validation.json), [dispatcher journeys](phase-27-evidence/integration-final.txt), Phase26 lifecycle/accuracy/network/reproducibility/provider/soak artifacts. Unit/integration subprocesses are independently bounded90s. Windows socket.sendmsg remains the single platform-specific skip. pytest-asyncio loop scope is explicitly function; final logs are checked for unclosed sessions/connectors, pending/unhandled tasks, resource warnings and unexpected network/provider attempts. New tests never weaken existing assertions.

The initial missing-browser fixture failure and four expanded-corpus false positives were reproduced, diagnosed and corrected; details and intermediate evidence are preserved in Phase26. A mocked launch-error fixture explicitly models an established isolation precondition while mocking Playwright; its error assertions remain intact. Production capability stays false. Final exact test inventory is collected by pytest rather than inferred from README.

Reproduce from repo root with existing `.venv`, finite subprocess bounds:

```powershell
.venv\Scripts\python.exe scripts/run_offline_regression.py
.venv\Scripts\python.exe scripts/accuracy_stabilization.py --output <new-output.json>
.venv\Scripts\python.exe scripts/benchmark_stabilization.py --output <new-output.json>
.venv\Scripts\python.exe scripts/stress_stabilization.py --output <new-output.json>
.venv\Scripts\python.exe scripts/release_readiness.py --output <new-output.json>
.venv\Scripts\python.exe -m compileall -q app tests scripts
.venv\Scripts\python.exe scripts/validate_agent_infra.py
.venv\Scripts\python.exe -m pip check
git diff --check
```

`release_readiness.py --public-http` is an explicit optional two-target live check; omit it for offline reproduction. Benchmark processes use120s outer bounds; normal suites90s. Historical Phase23–25 evidence files are hash-checked unchanged. Current application-content digest identifies repeated final benchmarks; timings need not be identical.

## Operations, manual acceptance and release decision

[Operations/startup/rollback/human checklist](../engineering/operations.md) supplies conservative settings, no-secret diagnostics, provider/source/capacity handling, graceful stop/retry/restart, isolation provisioning and deployment-readiness gates. No deployment or live Telegram message was sent. A read-only HTTP200 response is not a Telegram user journey or provider acceptance. Interactive Codex hook trust remains owner-only; the local validator checks config/hooks but does not approve trust or prove an interactive session hook ran.

| Readiness dimension | Decision |
| --- | --- |
| Code implementation | Task corrections implemented, existing stateless architecture preserved |
| Offline verification | Verified in declared deterministic fixture scope |
| Live verification | Two HTTP transport checks only; Telegram/provider/browser NOT_RUN |
| Browser capability | BLOCKED; all real native navigation fail-closed |
| Performance | Fewer repeated operations and measured slow-network tail benefits; cheap/cold trade-offs remain |
| Security | Controlled boundaries verified; intended secure browser scope unresolved |
| Operations | Documentation/local smoke ready; no deployed reliability proof |
| Human acceptance | NOT_RUN, concise checklist prepared |

**Full intended release: NO-GO.** Mandatory22A/26B secure browser isolation remains blocked and22D/26C browser-dependent acceptance partial; actual Telegram, explicitly budgeted provider and interactive trust acceptance are unperformed. No conditional scope is used to bypass these requirements.

Exact next executable task: provision an owner-approved Linux renderer runtime with enforceable all-protocol egress and numeric resolver-pinned authorized transport (or proven network-denied offline rendering); prove bypass/protocol/source/DNS/TLS/cancellation/crash boundaries before enabling native navigation. Then perform dependent browser lifecycle and explicitly authorized live provider/Telegram/human acceptance. Do not repeat unchanged capability/quota investigations or run uncontrolled crawling. Central authenticated-subscription policy remains unchanged; no extra API billing/credits/resets, commit or push.

## Final timer-fixture diagnosis

A late integration run hit its90s process bound after the new navigation/capacity test raced a30ms filter expiry. The short timer applied to unrelated assertions and made the fixture load-sensitive. Three focused cases, including `/cancel`, passed in3.19s. The fixture now uses the normal TTL for navigation/capacity, keeps30ms plus50ms await specifically for expiry, and preserves every assertion. The unchanged unit result was retained; integration alone then passed197 tests under the same90s bound. Failed evidence is preserved in `phase-27-evidence/regression-before-fixture-isolation.txt`; focused diagnostics in `failure-diagnostics.txt`. No application timeout or assertion was weakened.
