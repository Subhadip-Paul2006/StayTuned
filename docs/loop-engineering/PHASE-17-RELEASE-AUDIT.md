# Phase 17 — Telegram MVP pre-release audit

Date: 2026-12-03 (Asia/Calcutta). Recommendation: **NO-GO for public release**.

## Baseline and scope

Repository: `D:\telegram_Automation_Bot`; requested name StayTuned, repository documentation calls it Opportunity Scout. Branch `main`, HEAD `1c6403559929a1548e3cfbc77d090f094d664f30`, local `origin/main` at the same commit (remote not refreshed). Initial working tree clean. Recent commits: `1c64035`, `3f2ccf4`, `cf751b8`, `2b3c894`, `38aa464`. No application or test edits, commits, pushes, deployment, architecture changes, or new features were made.

Reviewed AGENTS.md/GEMINI.md, README, PROJECT_MEMORY, PRD requirements OS-001–020 and OS-020B, Phase 16 including A/B addenda, and the implementation paths identified below. This is a targeted release audit, not an exhaustive proof of every source line or every external integration. Documentation completion labels are not acceptance evidence. No knowledge graph existed; findings use direct source inspection and execution.

## Regression baseline

Evidence files are in `phase-17-evidence/` beside this report.

| Check | Current result | Evidence |
|---|---|---|
| Inventory | 239 collected: 154 unit, 85 integration | inventory.txt |
| Unit suite | 154 passed, 12.97s pytest duration, exit 0 | unit.txt |
| Integration suite | 85 collected; first test passed; second still executing at external 90s process limit; terminated | integration.txt |
| Stall diagnostic | Real source tasks and Playwright transport observed inside first callback test; stopped at external 40s limit | stall-diagnostic.txt, diagnose.py |

Integration result is **incomplete**, not 85 failures and not a passing regression gate. Remaining integration assertions were not reached in this bounded run. No tests were deleted, skipped, weakened, or rewritten. A pytest-asyncio warning reports an unset default fixture loop scope. Windows thread diagnostics plus explicit asyncio task stacks were used; the unit result does not establish live service correctness.

Reproduce from repository root with `.venv\Scripts\python.exe`:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit tests/integration --collect-only -q -p no:cacheprovider
.\.venv\Scripts\python.exe -m pytest tests/unit -vv --durations=15 -o faulthandler_timeout=20 -p no:cacheprovider
.\.venv\Scripts\python.exe -m pytest tests/integration -vv --durations=15 -o faulthandler_timeout=20 -p no:cacheprovider
.\.venv\Scripts\python.exe -u docs/loop-engineering/phase-17-evidence/diagnose.py
```

The faulthandler option is diagnostic, not a timeout. Audit runs used a parent `subprocess.Popen`, `wait(timeout=60)` for inventory, `wait(timeout=90)` for each suite, and `wait(timeout=40)` for diagnostic. On TimeoutExpired the parent ran `taskkill /PID <owned-child-pid> /T /F` and waited for exit, bounding the entire child process tree. Use the same supervisor when reproducing. Tests currently reach live sources; fix isolation before repeating large runs. Provider usage during these accidental live paths was not independently measured; no successful AI request is asserted by this audit.

## Integration stall: identified root cause

`tests/integration/test_callback_reliability_and_shutdown.py::test_fallback_does_not_intercept_main_menu_buttons`, line 122, awaits `configured_client.dp.feed_update`. Fixture `configured_client` constructs `TelegramBotClient(settings=settings)` without runtime or mock research service. MockBot intercepts Telegram sends only. The `menu:research_all` callback reaches `handle_trigger_research`, which uses `get_research_service()` and executes inline when no real InMemoryTaskManager is injected. That global service loads normal environment settings and performs actual research.

The diagnostic captured named source tasks including `src_dorahacks`, many tasks waiting on the source semaphore, and Playwright PipeTransport. The first test eventually passed; `test_fallback_does_not_intercept_category_callbacks` then exercises six categories through the same fixture and exceeded the suite budget. This is not evidence of an assertion failure or a deadlock in every application run. It is a **test isolation/lifecycle defect** exposing the suite to DNS, website availability and browser timing. Fixture teardown only detaches routers; it does not close the global research service/browser or reset its state. External latency is an environmental contributor, not an excuse for the unmocked test boundary.

Minimal follow-up: inject a deterministic fake runtime/service into dispatcher tests, explicitly close owned resources and reset test globals, assert advertised routing and acknowledgements, and fail unexpected outbound traffic. Preserve assertions. Keep any intentional live acceptance checks separately identifiable and bounded.

## Findings

Severity: P0 catastrophic/immediate; P1 public-release blocker; P2 important reliability/correctness issue; P3 maintenance/documentation. No P0 confirmed. Static findings are distinguished from executed reproductions.

### F1 — P1: outbound URL protection stops before redirects and browser requests

Static evidence: `app/utils/urls.py:is_safe_url`, `app/research/fetchers/__init__.py:fetch/_fetch_http_lightweight`, `app/research/browser/playwright_client.py:fetch_page`. Initial URL validation does not validate every urllib redirect; `urlopen` follows redirects. Browser navigation and subresource requests have no request interception guard. DNS validation and the subsequent connection are separate resolutions, and DNS errors are accepted. A public URL can redirect toward private addresses; script/subresource requests expand the exposure. No internal endpoint was contacted to demonstrate exploitation.

Minimal fix: fail closed on unresolved hosts, enforce destination policy at every redirect/navigation/subresource and connection boundary, with public-address resolution tied to the request. Add controlled fake-transport redirect/rebinding cases. Public custom URL input makes this a release blocker.

### F2 — P1: custom URLs bypass shared admission and lifecycle controls

Static evidence: `app/platforms/telegram/handlers/sources.py:handle_custom_url_submitted` creates `ResearchService()` per request, directly awaits it, and never closes it. It does not consult runtime rate limiting or the shared task manager. `ResearchService.close` exists but is not invoked on this path. Custom requests can create independent browser/provider resources, bypass global job admission, and are not owned by runtime shutdown. Its pagination writes have no cache limit.

Minimal fix: route custom requests through existing runtime service, limiter and task ownership; guarantee cleanup on success/error/cancellation. Verify simultaneous custom/category requests and shutdown. No new architecture required.

### F3 — P1: evidence validator can retain invented dates and produce VERIFIED_OPEN

Executed offline reproduction: `EvidenceValidator.validate_opportunity(ExtractedOpportunity(title='Imaginary Event', registration_deadline='2099-12-31'), 'Annual report 2099. No application dates supplied.')` retains `2099-12-31`; passing those title/deadline fields to `FreshnessChecker.evaluate_opportunity(Opportunity(...))` returns `FreshnessStatus.VERIFIED_OPEN`.

Cause: `app/ai/validators/evidence_validator.py` accepts a date when only its year occurs in source text, and merely logs ungrounded titles. `app/freshness/checker.py` accepts a future deadline. This is a reproduced component-boundary defect, not a claimed live fabricated message. Financial validation likewise accepts any matching numeric substring. `app/research/extractors/structured_data.py` also uses event endDate as registration deadline when no explicit deadline exists: inspect this semantic distinction before release.

Minimal fix: require evidence for the actual registration date and event identity; distinguish event dates from application dates; retain Unknown when insufficient. Add adversarial same-year/wrong-date, unrelated-number and endDate-only cases.

### F4 — P1: custom source construction bypasses catalog access policy

Static evidence: `app/sources/registry.py:get_sources_for_request` appends every safe, non-sunset custom URL as `PUBLIC_HTML` with official-organiser authority, without matching the host to known MANUAL_LINK_ONLY/restricted entries. Catalog filtering protects curated sources but does not establish the same policy for custom submissions. No restricted source was deliberately fetched to test this finding.

Minimal fix: apply canonical host/subdomain access policy before adding custom sources; do not assign official authority solely because a user supplies a URL. Verify restricted and sunset domains across custom and discovered URLs.

### F5 — P2: pagination isolation and retention defects

Static evidence: `app/platforms/telegram/handlers/research.py` writes both `chat:user` and chat-only cache entries; pagination falls back to chat-only. In a shared chat a different user without their own cache can retrieve the last user's result. The requested category/message is not checked against the cached response. Two insertions followed by at most one eviction can grow the dictionary beyond its stated bound; custom URL insertion is unbounded. No TTL exists, and runtime shutdown does not explicitly clear this cache.

Minimal fix: use user/chat/request ownership, enforce a real size limit with eviction until within the limit, expire stale responses and clear on shutdown. Verify two users in one group, old buttons and repeated custom searches. This is also a mismatch with immediate-cleanup documentation.

### F6 — P2: deadline and cancellation guarantees have gaps

Static evidence: synchronous `socket.getaddrinfo` in `is_safe_url` runs before PageFetcher wait_for, including calls during parsing. It can block the event loop. HTTP `asyncio.to_thread` work continues after coroutine cancellation. Source cancellation gathers and browser page/context close calls are not independently bounded. ProviderManager calculates remaining deadline before waiting for its semaphore, so queue wait consumes unaccounted time. InMemoryTaskManager bounds running work but not queued tasks or queue age; job deadlines start after admission. Duplicate-job registration occurs after multiple awaits in the handler.

Minimal fix: include admission and semaphore waits in elapsed budgets, reserve per-user jobs before yielding, bound cleanup and DNS, and ensure blocking workers cannot silently outlive declared shutdown. Verify slow DNS, cancellation during navigation, queue saturation and simultaneous duplicate callbacks. Actual worst-case shutdown duration remains unknown.

### F7 — P2: credential logging coverage is incomplete

Static evidence: `app/main.py:run_app` passes Telegram, legacy Gemini and Discord secrets to setup_logging, omitting Groq and numbered/fallback pools. `app/utils/logging_config.py` redacts configured strings plus limited token regexes, but not formatted traceback exception text. No actual secret disclosure was established. Minimal fix: include all active/configured credentials and redact exception formatting; test with synthetic markers only.

### F8 — P2: unbounded inactive-user state and startup supervision

`app/runtime/rate_limiter.py:prune_stale` has no caller in app/. Inactive user buckets remain until shutdown. FSM MemoryStorage has no demonstrated expiry. `app/main.py:run_app` waits on stop_event while Telegram polling is a separate task; polling failure is not concurrently awaited by the main loop, so a process can remain alive without a working bot. Minimal fixes: invoke existing pruning with bounded ownership, establish FSM cleanup semantics, and propagate polling failure into shutdown/nonzero termination. Verify churn and simulated getMe/polling failure.

### F9 — P2: regression gate is not reproducible offline

The exact fixture and execution evidence are documented above. Resolve test isolation and resource ownership before treating full-suite pass counts as release evidence.

### F10 — P3: documentation and operational assumptions diverge

README claims 235 tests (150 unit + 85 integration); current collection is 239 (154 + 85). Phase 16 headline says 211, later sections 224/235, and state JSON still 211. PROJECT_MEMORY heading says Phase 13 while later content includes Phase 16. Core architecture prose describes Gemma as primary while manager code supports Groq primary. StayTuned/Opportunity Scout naming differs. Immediate deletion claims conflict with pagination/FSM retention. Update evidence counts only after reproducible verification; distinguish historical reports from current guarantees.

## Other inspected controls and limits

- Category isolation: source selection and filter layers implement career/category restrictions; unit suite passes their tests. Arbitrary `cat:` values are accepted at the handler boundary; validate against the six supported categories in follow-up. All-category live quality is unverified.
- Deduplication: normalised URL/title matching and authority preference exist; matching titles across different editions and conflicting fields remain accuracy risks. Higher-authority URL replacement does not necessarily replace conflicting existing metadata. No new live deduplication failure demonstrated.
- Deterministic extraction: adapters and structured-data fallback are implemented and covered by unit tests. Live output quality across all categories is not established by those tests; see F3.
- Providers: sequential routing, breaker checks, 401 credential rotation and nonrotation on 429 exist and have passing unit coverage. Failover on quota errors is supported by code; this is not proof of compliance with the global five-hour-only agent policy. Rolling subscription quota availability is not observable from this audit, and no quota-pool guarantee is made.
- Resource cleanup: managed jobs cancel, service close delegates to browser/providers, and browser page/context close is in finally. Those positives do not cover custom-handler ownership or guarantee hard cleanup deadlines.
- Source policies: curated manual/sunset restrictions exist; no CAPTCHA/auth bypass introduced. Live robots/terms validity was not recertified.
- Stateless design remains: no database/Redis introduced. In-memory state still needs bounded retention and correct isolation.

## Manual verification and release gates

- [ ] Implement and verify F1–F4 before public release.
- [ ] Restore isolated, bounded unit and integration suites; all 239 currently collected cases must have explicit outcomes, without weakening assertions.
- [ ] Two real Telegram users exercise /start, every menu/category, filters, custom URL, retry and pagination; repeat in one group chat and with expired buttons.
- [ ] Verify cancellation/shutdown during fetch, browser navigation and provider wait; no owned tasks, browser processes, sockets or late requests remain.
- [ ] Saturate global concurrency and repeat user clicks; verify bounded queue time, rate limits, useful busy feedback and memory recovery.
- [ ] Check valid/closed/unknown/rolling opportunities against official evidence in all six categories, including event-date versus registration-deadline cases.
- [ ] Verify restricted custom URLs and redirect/subresource policy using controlled fixtures, never real internal targets.
- [ ] Exercise 401/403/429/503/timeouts with synthetic transports; separately record any authorised live provider acceptance and usage.
- [ ] Check synthetic secret redaction in normal logs and tracebacks.
- [ ] Confirm browser availability on intended host; either validate Obscura POC or explicitly release with the supported fallback. Current host/deployment availability and unattended uptime remain unknown.

Public release is NO-GO because input security, custom-request ownership, and evidence integrity are not yet adequate, and the integration gate is incomplete. Recommended next implementation task: a narrowly scoped Telegram release-blocker remediation covering F1–F4 and F9, followed by regression and manual acceptance; track F5–F8 explicitly before declaring production readiness. No Discord or AWS implementation is required by this audit.
