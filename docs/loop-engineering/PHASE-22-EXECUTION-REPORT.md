# Phase 22 — Research Reliability and Runtime Hardening

**Date:** 2026-12-04 (Asia/Kolkata)  
**Branch / baseline HEAD:** `main` / `1c6403559929a1548e3cfbc77d090f094d664f30`  
**Release recommendation:** **NO-GO**.  
**State:** [PHASE-22-EXECUTION-STATE.json](PHASE-22-EXECUTION-STATE.json)

This phase preserved the pre-existing dirty Phase 17–21 worktree. No commit or push was made. The repository `.venv` was used. All provider fixtures were offline; no live AI requests, Telegram messages, or interactive hook approvals were performed.

## Original execution requirement results (historical)

| Requirement | Status | Evidence and limit |
|---|---|---|
| 22A — resolver-pinned browser | **BLOCKED, fail-closed** | `PlaywrightClient.fetch_page` still rejects hostname navigation before launch with `PLAYWRIGHT_DNS_PINNING_UNAVAILABLE`. Controlled pinning/shutdown suite: 15 passed. Chromium's direct network stack cannot be bound to the previously validated IP for every document, redirect, subresource, WebSocket, service worker, and alternative protocol by the current route guard. A naive `route.continue_` or `route.fetch` would resolve independently. No hostname rendering was enabled. Phase 21 observed approved Unstop renderer content unavailable and Devfolio pinned HTTP working; these are historical checks, not new live checks. The brief permits retaining fail-closed when a safe transport cannot be established. |
| 22B — provider evidence | **PARTIAL** | Fetched-page Gemini claims now enter `MetadataEnricher.apply_grounded_page_results` only on exact event identity, a verbatim title-bound excerpt, field-level `EvidenceValidator` acceptance, and an accessed source URL; unsupported citations/values and trusted-value conflicts are rejected. Groq structured enrichment also rejects title/official-URL mismatch. Focused provider suites: 30 and 25 passed. The Groq browser-search path and Gemini page path still use different application adapters, and ProviderManager Groq items without accessed-URL provenance remain unapplied. No live provider proof. |
| 22C / F5 — pagination | **VERIFIED offline** | Removed chat-only cache alias. Category and custom-URL paths share user/chat cache insertion, message identity and opaque request-token checks, 900-second default TTL (`PAGINATION_CACHE_TTL_SECONDS`), 50-entry default cap (`PAGINATION_CACHE_MAX_ENTRIES`), eviction, and shutdown clear. Tests cover same-chat intrusion, multiple chats, stale/replayed messages, expiry, capacity and settings bounds; 22 focused tests and 38 broader integration/shutdown tests passed. |
| 22D / F6 — deadlines/admission | **PARTIAL** | `InMemoryTaskManager` now caps pending jobs (default one pending per running slot), expires queue waits (10 seconds), and Telegram paths return a busy response. ProviderManager includes semaphore wait in the remaining deadline and recalculates provider timeout after admission. A user/chat reservation closes the duplicate-callback race before the first await. Admission/provider tests: 27 passed; callback/cancellation tests: 15 passed. Synchronous DNS in async validation paths, `asyncio.to_thread` HTTP worker lifetime, and full cleanup bounds remain unresolved. Cancellation of a waiting coroutine does not terminate its worker thread. |
| 22E / F7 — credentials | **VERIFIED offline** | Registered Telegram, Discord, primary, fallback and numbered Groq/Gemini credentials for redaction. The final formatter also redacts formatted arguments, exception messages and traceback text. Synthetic-marker logging tests: 4 passed. No real values were printed or recorded. |
| 22F / F8 — runtime supervision | **VERIFIED offline** | Runtime owns a periodic stale rate-limit pruning task, cancels/awaits it on shutdown, observes unexpected Telegram polling exit, propagates polling errors into cleanup, cleans up startup failures, avoids duplicate tasks on repeated `start()`, and supervises maintenance failure. Existing Hackathon filter sessions retain timed expiry and `close_sessions()` cleanup. Shutdown/runtime tests: 14 passed; browser/shutdown suite: 15 passed. Live polling health has not been exercised. |
| 22G — regression/self-review | **VERIFIED offline** | Final bounded runner: **229 unit passed, one `socket.sendmsg` platform skip, 96 integration passed**, each suite under its 90-second process bound. Six-category route, Hackathon filters, custom URL, source-policy, provider and freshness tests are included. `compileall`, infrastructure validator and `git diff --check` passed. |

## Implementation and changed files

- Security/evidence: `app/research/enrichment.py`, `app/research/orchestrator.py`, `app/ai/manager.py`, `app/utils/logging_config.py`, `app/main.py`.
- Pagination/Telegram: `app/platforms/telegram/handlers/research.py`, `sources.py`, `client.py`, `app/platforms/telegram/keyboards/pagination.py`, `app/config/settings.py`.
- Admission: `app/runtime/in_memory_task_manager.py` and Telegram handlers above.
- Tests: `tests/unit/test_phase22_pagination.py`, `test_phase22_admission.py`, `test_phase22_provider_evidence.py`, `test_logging_config.py`, `test_os020c_shutdown_cleanup.py`; `tests/integration/test_public_multi_user.py`, `test_telegram_integration.py`.
- Phase records: this report, Phase 22 JSON state, `PROJECT_MEMORY.md`, and `.loop-engineering-state.json`.

All other dirty files shown by `git status` predated this phase. Review the full working diff with that distinction in mind.

## Failure and correction record

The first pagination integration run returned **37 passed, 1 failed**. `test_research_trigger_and_pagination_flow` omitted `from_user` on its synthetic page callback; the old chat-only alias allowed that invalid fixture to pass. The fixture now supplies the actual user ID, while a new same-chat intruder assertion verifies the security boundary. Rerun: **38 passed**. No assertion was weakened or test skipped.

## Reproduce

From `D:\telegram_Automation_Bot` in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/unit/test_phase22_pagination.py tests/unit/test_phase22_admission.py tests/unit/test_phase22_provider_evidence.py
.\.venv\Scripts\python.exe scripts/run_offline_regression.py
.\.venv\Scripts\python.exe -m compileall -q app tests
.\.venv\Scripts\python.exe scripts/validate_agent_infra.py
git diff --check
```

The offline runner disables optional AI/search provider calls in its child test processes. Final run: unit 229 passed/1 skipped in 28.85 seconds process time; integration 96 passed in 29.74 seconds process time. `pytest-asyncio` emits a fixture-loop-scope deprecation warning; it did not fail tests. The existing Windows `socket.sendmsg` skip remains platform-specific.

## Manual and live acceptance

- In a permitted Telegram test chat, verify Hackathon filter selection, reset, back, confirmation, duplicate taps, pagination from the correct message, stale/replayed callbacks, cancellation and all five other category routes. No live message was sent in this phase.
- Confirm approved browser-rendered sources only after a connection-boundary transport is built and tested; do not enable hostname Chromium access in the current implementation.
- Verify live Groq/Gemini evidence behavior only with authorized credentials and a bounded test plan. No live AI was consumed.
- Interactive Codex SessionStart hook trust remains a human decision; no trust bypass was used.

## Next executable work

Design and test a browser transport that pins every Chromium-originated connection to validated public IPs while enforcing Host/TLS identity, redirect/subresource policy, alternative-protocol denial and teardown; keep browser hostname fetch disabled until proven. Then consolidate the two provider evidence adapters and finish F6 DNS/worker ownership. Re-run the bounded suite and human Telegram acceptance before reconsidering release. The current release is **NO-GO** because 22A is blocked and 22B/22D remain partial.


## Recovery execution — 2026-12-04

This section supersedes the original status matrix for current acceptance while
preserving the original execution evidence above. Phase 22 remains **OPEN**;
release remains **NO-GO**. Independent Phase 23 proceeded under the explicit
transition gate; see [Phase 23 report](PHASE-23-EXECUTION-REPORT.md).

| Requirement | Current status | Recovery evidence |
|---|---|---|
| 22A | BLOCKED, fail-closed | Hostname navigation still rejected before launch. See architecture evaluation below. |
| 22B | VERIFIED offline | Groq and Gemini normalize field value, citation URL, excerpt and provider identity into `_apply_provider_claims`. Exact event identity, an independently accessed/policy-allowed document, verbatim title-bound field excerpt and existing EvidenceValidator acceptance are mandatory. Trusted values survive; valid conflicting evidence remains marked. Groq tool URL lists alone no longer grant access. Unsupported ProviderManager outputs stay unapplied. |
| 22C | VERIFIED offline | Existing ownership/expiry/cap regression plus corrected pagination message binding when final edit falls back to sending a new message. Token retained; old message rejected. |
| 22D | PARTIAL | Source HTTP worker offload removed. Public-only owned DNS processes (four per resolver, 3-second resolution bound and explicit kill/wait) feed numeric addresses to aiohttp; original Host/TLS verification retained. Sources and API clients own sessions/resolvers and cancel/await pending operations. Source HTTP limit eight; body limit 4 MiB; redirects recheck policy. Queue time and provider semaphore wait consume the monotonic overall deadline. Confirmation timestamp is propagated into task admission; expired detached jobs notify and clean state. Browser-dependent lifetime/cleanup guarantees remain blocked, and synchronous CPU/native calls do not have hard real-time preemption. |
| 22E | VERIFIED offline | Existing final-message/argument/traceback redaction tests preserved and pass. Only synthetic markers used. |
| 22F | VERIFIED offline | A previously failed maintenance task no longer aborts real runtime cleanup. Installed Gemini SDK has `aclose()`, now supported; owned API resolvers close. Existing pruning, polling supervision, filter expiry and lifecycle suites preserved. |
| 22G | VERIFIED offline | Final 268 unit passed, one Windows socket.sendmsg skip; 96 integration passed. Unit process 26.28s, integration 44.35s; each bounded to 90s. Compile, infrastructure, JSON and diff checks pass. |

### Browser architecture evaluation and blocker

- **Local CONNECT/forward proxy:** feasible for ordinary HTTP/TLS TCP, retaining
  Host/SNI and pinning CONNECT destinations. A browser proxy preference alone does
  not demonstrate denial of direct WebRTC/UDP/QUIC or every alternative network
  path. A tested process-level egress boundary is still needed. No unsafe proxy
  enablement was attempted.
- **Pinned HTTP-backed route fulfillment/offline browser:** useful for restricted
  static resource replay, but route interception is not complete all-protocol
  outbound isolation. Service workers, WebSockets, redirects and non-HTTP channels
  need explicit coverage. It was not promoted to secure rendered-source support.
- **OS-enforced sandbox/egress policy:** defensible candidate when the browser can
  only contact the controlled proxy. No such supported, tested Windows process
  boundary exists in this repository configuration. No machine firewall/trust
  settings were silently changed. This is the next technical requirement.
- **Chromium host resolver rules/flags alone:** do not establish complete
  connection-boundary guarantees; hostname restriction retained.

The official [Playwright network documentation](https://playwright.dev/python/docs/network)
documents proxy/interception controls; it does not establish this application's
all-protocol OS isolation. The preceding security conclusion is our architectural
assessment, not a claim that proxy/interception APIs provide it. Installed aiohttp
3.14.5 connection/resolver implementation and [its client documentation](https://docs.aiohttp.org/en/stable/client_advanced.html)
were inspected for the async HTTP path. No TLS verification was disabled.

### Controlled and public-source verification

Controlled tests cover mixed/private/rebinding DNS answers, slow DNS, process
kill/wait on cancellation, queued resolver shutdown, numeric aiohttp connection
addresses with default origin TLS checks, policy-blocked redirects, stalled HTTP
cancellation and response close, admission/deadline saturation, SDK cleanup,
reserved/multicast and legacy numeric IP rejection. Existing browser fail-closed,
source restriction, all-category, provider-failover and Phase 18 tests pass.

One bounded authorized live HTTP check (8 seconds per source, 25-second process
bound) produced Devfolio HTTP 200, 3,329 text characters, **28 title-grounded
candidates**; Unstop HTTP 200, 255 characters, **zero candidates**. Candidate count
is not proof of current registration openness. This is HTTP extraction evidence,
not live browser acceptance. Artifact: `phase-23-evidence/public-http-check.json`.
No live AI requests, Telegram messages or hook trust approvals occurred.

### Failure/correction evidence

The first recovery run had one unit and one integration failure. The unit still
mocked urllib after the runtime switched to async HTTP; the integration supplied
only a provider tool URL list for a prize claim. Fixtures now exercise the async
transport and a separate fetched evidence receipt; all existing assertions remain.
A later run exposed a synchronous SDK fixture that forced the production branch;
it now uses the native async SDK fixture and retains the same HTTP400/no-rotation
assertions. Diff review also caught and corrected Retry-After parsing attribution,
SDK aclose compatibility, a deterministic-request metric that ignored Groq calls,
and browser-disabled errors being mislabeled as DNS failures. The final suite was
rerun after corrections. Historical failing logs remain under phase-23-evidence.

Legacy sync urllib helpers remain available for compatibility tests, but no
PageFetcher runtime path dispatches them with `to_thread`. Injected synchronous
Gemini test clients retain legacy threaded compatibility; cancelling that thread
is not claimed to terminate it. Runtime-created SDK clients require native async.
DNS-free metadata checks do not authorize a network destination: transport-time
public address validation and numeric pinning are mandatory.

### Remaining release gates

P1: complete secure rendered-browser access and its dependent lifetime/cleanup
acceptance (22A/22D). P2: investigate the measured Schema.org/preference evidence
false negatives without weakening mandatory proof. Human/live Telegram and
interactive Codex trust acceptance remain separate, unperformed checks. Phase 22
is not declared complete; the next implementation is the enforceable browser
transport boundary, followed by its full lifecycle regression.

## Phase24/25 recovery update — 2026-12-04

Phase24/25 independent offline implementation is verified; see their execution reports. Latest separate regression:286 unit+110 integration passed,1 Windows socket.sendmsg skip under90s suite bounds. Original unchanged accuracy labels now12TP/6TN/0FP/0FN through structured fetched-document evidence and freshness receipt propagation.

22A remains BLOCKED: read-only Docker/WSL probes found no usable enforceably isolated renderer (Docker daemon unavailable; WSL network namespace works but no Python/Node/browser runtime). No installation, firewall/trust modification or browser bypass occurred. Evidence: `phase-24-evidence/isolation-capabilities.json`.

22D remains PARTIAL: browser cleanup waits and context admission are bounded, failed resources retained/retried and new work refused after incomplete shutdown; reuse cleanup failure still allows provider/HTTP cleanup. These tests do not prove hard preemption of synchronous/native calls or a complete browser-process lifecycle guarantee.

No new live AI, Telegram or browser acceptance was performed. Release remains NO-GO; next executable gate is approved enforceable browser isolation and dependent lifecycle acceptance.

## Phase26/27 recovery — 2026-12-04

306 unit+197 integration passed,1 Windows platform skip under separate90s process bounds. Native numeric-IP rendering is now disabled too;22A remains BLOCKED. Terminal shared/HTTP admission, bounded runtime/HTTP/DNS cleanup and retained/retryable owners improve22D; actual isolated-browser process/native preemption remains PARTIAL. Two public HTTP200 transport checks do not prove browser/open-result acceptance. Full intended release NO-GO; see Phase26/27 reports and operations guide.
