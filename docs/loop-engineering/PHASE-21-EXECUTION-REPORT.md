# Phase 21 — Release Acceptance and Compatibility Recovery

**Execution date:** 2026-12-04  
**Branch / HEAD:** `main` / `1c6403559929a1548e3cfbc77d090f094d664f30`  
**Release recommendation: NO-GO**  
**Phase status:** R1, R3 and R7 verified; R2, R4, R5 and R6 partial.  

The Phase 21 state file is [PHASE-21-EXECUTION-STATE.json](PHASE-21-EXECUTION-STATE.json). Existing uncommitted Phase 17–20 files were present at task start and preserved. Phase 21 made a narrow correction to unknown taxonomy defaults and orchestrator family assignment, with one adversarial unit test; no commits or pushes were made.

## Requirement results

| Requirement | Status | Evidence and remaining work |
|---|---|---|
| R1 — Environment recovery | **VERIFIED** | The repository `.venv` is Python 3.13.15 and contains `aiogram 3.34.0`. All six direct requirements satisfy their specifiers; `pip check` reports no broken requirements. `ApplicationRuntime.start()` / `stop()` completed under explicit bounds with Telegram token, AI/search and browser disabled. No global packages were installed. System Python is a separate environment; use `.venv` for project tests and runtime. |
| R2 — Browser compatibility | **PARTIAL** | Controlled network/browser tests pass, Chromium is installed, and two catalog-approved public sources were checked under 8-second request bounds. Devfolio returned HTTP 200 with content over pinned HTTP. Unstop browser-only fetch returns `PLAYWRIGHT_DNS_PINNING_UNAVAILABLE` before launching Chromium; the full source fetch returns HTTP 200 through pinned HTTP fallback but only 255 text characters. Hostname browser navigation and its redirect/subresource DNS cannot be pinned at the actual socket boundary by the current implementation. No guard was weakened. A safe browser transport design remains needed for renderer-only content. |
| R3 — Taxonomy accuracy | **VERIFIED** | Valid subtype mappings and all six request routes were exercised. `map_subtype_to_telegram_category()` and `get_family_for_subtype()` no longer silently classify an unknown subtype as Hackathons; callers can still provide an explicit default to the former. Adversarial unknown and empty values now have regression coverage. Hackathon filters remain covered by the same focused suite. |
| R4 — Provider provenance | **PARTIAL** | Deterministic Groq fixtures verify that an applied claim needs a safe, allowed URL reported as accessed, a title-bearing excerpt present in discovery text, and field-level validator acceptance. Existing tests reject hallucinated excerpts and prevent unsupported claims from creating conflicts. Gemini `ProviderManager` results are returned as structured items, but current pipeline call sites do not apply those items. Therefore there is no mutating Gemini fallback path to verify; keep this explicitly unverified if a future consumer applies them. No live AI calls were made. |
| R5 — Telegram acceptance | **PARTIAL** | Thirty automated dispatcher/integration tests passed, including all category callbacks, Hackathon no-work-before-confirmation, duplicate/stale callbacks, user/chat isolation, pagination, cancellation and shutdown. A read-only Telegram `getMe` request with the configured bot token succeeded. No message was sent and update polling was not started. No authorized test chat ID was supplied, so a real user journey remains manual. |
| R6 — Agent infrastructure | **PARTIAL** | Installed Codex CLI is `0.173.0`. `codex doctor --json` reported `config.load=ok`; the project validator parsed `.codex/config.toml`, all eight skill manifests, five role TOMLs and the hook configuration. The direct SessionStart contract returned valid JSON naming the Phase 21 state. No interactive trusted project session was started; CLI role discovery and first-use hook trust remain unverified. The doctor’s overall warning also reported a stale/unreachable app-server and an update probe returning HTTP 403; these are host/tooling observations, not application test failures. No trust bypass or recursive agent session was used. |
| R7 — Regression/release assessment | **VERIFIED** | Full offline suites, compilation, infrastructure validation, state JSON parsing and diff checks completed; see evidence below. Product release remains NO-GO because R2, R4, R5 and R6 acceptance is incomplete and Phase 19 runtime risks remain. |

## Changes made

- `app/opportunities/enums.py`: unknown subtype-to-category mapping now returns `None` by default rather than inventing a Hackathon category. Unknown subtype and category family mapping also returns `None`. Valid category mappings and an explicit caller-provided subtype default are preserved.
- `app/research/orchestrator.py`: if neither subtype nor source category has a known family, output retains `Unknown` instead of assigning the Hackathon family. Known category and subtype behavior is unchanged.
- `tests/unit/test_sources_registry.py`: added a positive/adversarial test asserting valid subtypes still map across the supported taxonomy and unknown/empty values are not fabricated as Hackathons; explicit default compatibility is tested.
- Added this report and `PHASE-21-EXECUTION-STATE.json`; updated `PROJECT_MEMORY.md` with verified results and the unresolved release gate.

The affected application and test files already contained unrelated uncommitted Phase 17–20 changes. The Phase 21 delta is limited to the helper defaults and appended regression test; review the complete dirty worktree with those pre-existing changes in mind.

## Reproducible validation

Run from `D:\telegram_Automation_Bot` in PowerShell. Provider/search enrichment was disabled in the bounded offline regression child processes.

```powershell
.\.venv\Scripts\python.exe -m pip check
```

Result: `No broken requirements found.` A separate read-only check compared installed versions to each of the six direct entries in `requirements.txt`; every package satisfies its declared specifier.

Focused commands and results:

```text
.venv Python: tests/unit/test_network_pinning.py tests/unit/test_browser_research.py
              tests/integration/test_provider_resilience.py
  26 passed in 2.73s

.venv Python: tests/unit/test_sources_registry.py tests/unit/test_research_orchestrator.py
              tests/integration/test_user_journey_validation.py
              tests/integration/test_hackathon_presearch.py
  Broad category/orchestrator/dispatcher run: 30 passed in 2.45s.

.venv Python: tests/unit/test_sources_registry.py
  Final explicit six-category family matrix and unknown-value checks: 15 passed in 1.49s

.venv Python: tests/unit/test_os017_metadata_and_groq.py tests/unit/test_os020_provider_manager.py
              tests/unit/test_os019_metadata_and_resilience.py
              tests/integration/test_os017_enrichment_pipeline.py
  38 passed in 1.04s; deterministic provider fixtures only

.venv Python: tests/integration/test_callback_reliability_and_shutdown.py
              tests/integration/test_telegram_integration.py
              tests/integration/test_public_multi_user.py
              tests/integration/test_hackathon_presearch.py
  30 passed in 7.64s

.venv Python: scripts/run_offline_regression.py
  Unit: 212 passed, 1 skipped in 11.42s; suite elapsed 21.42s.
  Integration: 96 passed in 16.30s; suite elapsed 25.96s.
  Each suite has a 90-second bound. Total collected: 309; 308 passed, 1 skipped.

.venv Python: -m compileall -q app tests scripts
  Passed.

python scripts/validate_agent_infra.py
  Passed: 8 skills, 5 Codex roles, config/hooks, entry points, Phase 20 state and links.

git diff --check
  Passed; Git printed line-ending conversion warnings for existing working-copy files.
```

The sole unit skip is `tests/unit/test_network_isolation.py::test_offline_guard_blocks_non_loopback_udp_sendmsg`; `pytest -rs` reports `socket.sendmsg is unavailable on this platform`. No test was deleted, weakened or omitted from the complete run. The full verbose output for the final code state is in the local temporary file `%TEMP%\staytuned-phase21-regression.log`, not a repository artifact.

Additional bounded checks:

- Tokenless application runtime start and stop completed using `.venv`, with AI/search and browser disabled; no Telegram polling was started.
- Browser readiness reported an installed Chromium executable. Direct browser-only access to the catalog-approved Unstop URL returned `PLAYWRIGHT_DNS_PINNING_UNAVAILABLE` and confirmed no browser process was launched.
- Approved Devfolio and Unstop HTTP fetches completed within 8 seconds. No AI provider or search API was invoked by these checks.
- Telegram `getMe` succeeded as a read-only API smoke check. No chat messages, updates, or user data were read.
- Direct hook invocation with a SessionStart-shaped payload returned valid Phase 21 checkpoint context. This tested the hook contract only; it did not approve or bypass Codex hook trust.

## Remaining release blockers

### R2 — Renderer DNS pinning (P1)

The browser intentionally rejects hostname navigation. Removing this restriction or adding a preflight-only DNS check would reintroduce a DNS time-of-check/time-of-use gap for the main document, redirects and subresources. The current implementation can continue using its pinned HTTP path where compatible; JS-rendered extraction remains unavailable. Next implementation work should first define a transport that enforces public-address pinning at the browser’s actual connection boundary, then add redirect, subresource, rebinding and approved-host fixtures before enabling it.

### R4 — Gemini evidence application (P1)

Current ProviderManager/Gemini structured items are not applied by the production mutation path. This is fail-safe today but does not prove a future fallback can safely enrich results. Before consuming those items, add a single validation boundary for event identity, supported fields, field-specific title-bound evidence, citation access/policy and conflicts; test hostile and positive provider fixtures without live tokens.

### R5 — Human Telegram acceptance (P1)

The actual `getMe` smoke test only establishes that the configured token can authenticate. It does not verify callback UX or message rendering. A user with access to the authorized test bot/chat must run `/start`, all six categories, Hackathon preference changes/reset/back/confirm, duplicate callbacks, pagination, cancellation and error recovery. Repeat isolation checks with two users in one group chat.

### R6 — First-use Codex hook and role loading (P2)

An interactive project session must review the SessionStart hook through Codex `/hooks` and confirm custom role discovery. This phase intentionally did not auto-trust hooks or start recursive agents. The project config and manifests pass local validation; runtime role loading is still unverified.

## Phase 19 F5–F8 reliability backlog

These were inspected in current source and remain unaddressed by this phase. Treat them as **P2 reliability/privacy work before a production readiness claim**:

- **F5 — Pagination cache isolation/retention:** `app/platforms/telegram/handlers/research.py` retains a chat-only cache alias and falls back to it when a user-scoped entry is missing, permitting cross-user result exposure in shared chats. The category path removes at most one cache item on each insertion even if the size exceeds 100, has no TTL, and does not clear the cache on shutdown. Custom URL insertion loops to the size cap but still shares the chat-only alias.
- **F6 — Deadline/cancellation bounds:** `app/utils/urls.py` calls synchronous `socket.getaddrinfo`; `PageFetcher` offloads HTTP work with `asyncio.to_thread`, which may continue after cancellation. `ProviderManager` computes remaining time before semaphore acquisition, so queue delay is outside the per-request timeout. `InMemoryTaskManager` bounds running concurrency but does not cap queue length/age.
- **F7 — Credential redaction:** `app/main.py` passes Telegram, Gemini and Discord secrets to logging setup but omits configured Groq keys. `PrivacyRedactingFilter` redacts `record.msg` and arguments, not comprehensively formatted traceback text. No actual secret disclosure was reproduced; test using synthetic markers only.
- **F8 — Pruning and polling supervision:** `RateLimiter.prune_stale()` has no caller in application code. `run_app()` waits on `stop_event` while Telegram polling runs as a separate task; an early polling-task failure is not observed by the wait loop. No production uptime or recovery guarantee is established.

## Manual acceptance checklist

- [ ] In Codex CLI from repository root, review `.codex/config.toml` and inspect/trust the exact SessionStart hook through `/hooks` if appropriate; confirm startup context uses the latest state. Confirm each custom role is discoverable without launching recursive agents.
- [ ] In a controlled, authorized Telegram test chat, exercise `/start`, category selection for all six categories, and complete Hackathon filter actions. Test stale/replayed callbacks, concurrent users, pagination, cancellation and recoverable errors.
- [ ] Confirm production source policy/terms and public source quality for approved JS-rendered sources. Do not work around DNS pinning or robots/terms restrictions.
- [ ] Resolve/accept R2 and R4 before public release; schedule F5–F8 implementation and regression work before claiming production reliability.

**Release decision:** **NO-GO.** R1 recovery and offline regressions are verified, and unknown subtype classification was corrected. Browser-rendered hostname compatibility cannot safely run, Gemini applied provenance is not established, real user-facing Telegram acceptance is incomplete, and F5–F8 remain. Passing offline tests do not override those gaps.
