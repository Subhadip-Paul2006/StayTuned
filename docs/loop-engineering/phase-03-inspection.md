# Phase 03 — Mandatory Pre-Flight Inspection Report

**Target Repository:** `D:\telegram_Automation_Bot` (Opportunity Scout)  
**Inspection Timestamp (UTC):** 2026-11-30T13:37:00Z  
**Workflow Phase:** Phase 03 Pre-Flight Inspection (`R1`) prior to `OS-007` System Integration & E2E Validation  

---

## 1. Executive Baseline Summary

An independent, direct verification of `D:\telegram_Automation_Bot` (without trusting prior Phase 00/01/02 or `EXECUTION_REPORT.md` claims unverified) confirms that **all 57 isolated unit tests pass**, **zero database or persistent storage imports exist**, and the **Obscura POC gate remains intact (`OBSCURA_UNVERIFIED_PENDING_POC`)**. However, **the six MVP PRDs (`OS-001`–`OS-006`) are NOT yet integrated into a runnable end-to-end Telegram application**:

- `app/main.py` (`ApplicationRuntime`) never instantiates, starts, or stops `TelegramBotClient`.
- `app/platforms/telegram/client.py` lacks `from typing import Any` (causing `F821` / mypy `[name-defined]`) and only registers `start`, `menu`, and `categories` routers — omitting `research`, `filters`, and `sources`.
- `categories.py` and `research.py` both register `F.data.startswith("cat:")`, so `categories.py` shadows `research.py`.
- `filters.py`, `sources.py`, `filter_menu.py`, and `middlewares/__init__.py` (along with 8 other domain/pipeline modules, 12 total excluding `discord/` and package-root `__init__.py` markers) remain 1-line docstring placeholders.
- `research.py` bypasses `ApplicationRuntime.rate_limiter` and `ApplicationRuntime.task_manager`, and lacks `page:` pagination callbacks, `menu:custom_url`, and invalid-callback fallback handling.
- `GoogleGemmaProvider.extract_opportunities` calls synchronous `client.models.generate_content(...)` inside `async def`, blocking the asyncio event loop despite `google-genai 2.28.0` exposing async `client.aio.models.generate_content`.
- `aiogram` and `playwright` (plus Playwright Chromium binaries) are not installed in Python `3.13.15`; `TELEGRAM_BOT_TOKEN` and `TELEGRAM_BOT_USERNAME` are absent; `GEMINI_API_KEY` is present in `.env`; and `tests/integration/` contains 0 test files.

---

## 2. Repository, Git, Test, Static Check & Environment Baseline

### 2.1 Git Status & Commit History
- **Command:** `git status` & `git log -n 5 --oneline`
- **Branch:** `On branch main` (`Your branch is up to date with 'origin/main'.`)
- **Working Tree:** `nothing to commit, working tree clean` (0 uncommitted changes)
- **Recent Commits:**
  - `de801d0 Merge branch 'main' of https://github.com/Subhadip-Paul2006/StayTuned`
  - `c984547 Second Commit`
  - `83cae34 Fix README rendering and privacy link`
  - `88e2f56 Second Commit`
  - `5a9dc0e first commit`

### 2.2 Unit Test Baseline
- **Command:** `python -m pytest tests/unit -p no:cacheprovider -v`
- **Exit Code:** `0`
- **Result:** `57 passed in 3.72s` across 17 unit test files under `tests/unit/` (`test_ai_client.py`, `test_ai_schemas.py`, `test_bootstrap.py`, `test_browser_research.py`, `test_deduplicator.py`, `test_evidence_validator.py`, `test_filter_engine.py`, `test_freshness_checker.py`, `test_logging_config.py`, `test_research_orchestrator.py`, `test_runtime.py`, `test_settings.py`, `test_sources_registry.py`, `test_telegram_client.py`, `test_telegram_handlers.py`, `test_telegram_keyboards.py`, `test_utils.py`).
- **Integration & Fixtures:** `tests/integration/` contains only `__init__.py` (0 test files); `tests/fixtures/` contains only `.gitkeep` (0 fixture files).

### 2.3 Static & Syntax Checks Baseline
- **AST Syntax Check (`app/`, `tests/`, `scripts/`):**
  - `AST_TOTAL=104`, `AST_OK=104`, `AST_BAD=[]` (100% syntactically valid Python).
- **Ruff Lint (`python -m ruff check --no-cache --statistics app tests scripts`):**
  - Exit Code: `1` — **163 findings** (`118` auto-fixable with `--fix`):
    - `52` `UP045` (`non-pep604-annotation-optional`)
    - `31` `UP006` (`non-pep585-annotation`)
    - `27` `F401` (`unused-import`)
    - `17` `UP035` (`deprecated-import`)
    - `16` `I001` (`unsorted-imports`)
    - `11` `BLE001` (`blind-except`)
    - `4` `SIM102` (`collapsible-if`)
    - `2` `F821` (`undefined-name` — `Any` in `app/platforms/telegram/client.py:26-27`)
    - `1` `DTZ007` (`call-datetime-strptime-without-zone` in `app/utils/dates.py:49`)
    - `1` `PLR1730` (`if-stmt-min-max`)
    - `1` `S110` (`try-except-pass`)
- **Mypy Type Check (`python -m mypy --no-incremental --cache-dir nul app`):**
  - Exit Code: `1` — **23 errors in 12 files** (checked 83 source files):
    - `app/platforms/telegram/client.py:26,27`: `Name "Any" is not defined [name-defined]`
    - `app/utils/dates.py:18`: `Incompatible types in assignment (expression has type "timezone", variable has type "ZoneInfo") [assignment]`
    - `app/sources/registry.py:9`: `Library stubs not installed for "yaml" [import-untyped]`
    - `19` `[import-not-found]` errors due to missing `aiogram` and `playwright` packages across `states.py`, `keyboards/*.py`, `handlers/*.py`, `client.py`, and `playwright_client.py`.

### 2.4 Python 3.13.15 Package Availability
- **Present:** `google.genai` (`2.28.0` — `c.models.generate_content` sync `iscoroutinefunction == False`, `c.aio.models.generate_content` async `iscoroutinefunction == True`), `dotenv`, `yaml`, `pydantic`, `bs4`, `lxml`, `pytest`, `pytest_asyncio`, `ruff`, `mypy`.
- **Missing:** `aiogram` (`False`), `playwright` (`False`), `flake8` (`False`), and Playwright Chromium browser cache `%LOCALAPPDATA%\ms-playwright` (`False`).

### 2.5 Credential Presence (Boolean Presence Only — Zero Secrets Exposed)
- **`.env` file on disk:** `True` (`D:\telegram_Automation_Bot\.env` exists and is gitignored).
- **Process Environment Variables:**
  - `TELEGRAM_BOT_TOKEN`: `False`
  - `TELEGRAM_BOT_USERNAME`: `False`
  - `GEMINI_API_KEY`: `False`
  - `DISCORD_BOT_TOKEN`: `False`
  - `OBSCURA_BINARY_PATH`: `False`
- **`.env` File Keys:**
  - `TELEGRAM_BOT_TOKEN`: `False` (missing/empty)
  - `TELEGRAM_BOT_USERNAME`: `False` (missing/empty)
  - `GEMINI_API_KEY`: **`True`** (non-empty value configured in `.env`)
  - `DISCORD_BOT_TOKEN`: `False`
  - `OBSCURA_BINARY_PATH`: `True`
- **Live Test Implication:** Live Telegram bot smoke tests are `BLOCKED pending credentials` (`TELEGRAM_BOT_TOKEN` and `TELEGRAM_BOT_USERNAME` absent, plus `aiogram` missing). Integration tests MUST mock Gemini API responses by default to avoid unnecessary paid API calls while preserving secret redaction.

### 2.6 Obscura POC Artifact Status
- `.test-artifacts/` exists: `False`; `.test-artifacts/obscura/` exists: `False`.
- No `REPORT.md`, `summary.json`, or `obscura` executable exists on disk or `PATH`.
- `scripts/diagnostics/run_obscura_poc.ps1` exists as an unexecuted standalone PowerShell script.
- `ObscuraClient.is_available()` (`app/research/browser/obscura_client.py:26-43`) checks both `self.binary_path` (or `.exe`) and `.test-artifacts/obscura/<run>/{REPORT.md, summary.json}` and returns `False`; `fetch_page()` returns `error_code="OBSCURA_UNVERIFIED_PENDING_POC"`.
- **Gate Verdict:** **`OBSCURA_UNVERIFIED_PENDING_POC` MUST REMAIN ENFORCED.** Do not bypass this gate or claim Obscura readiness.

---

## 3. Verified Discrepancies Against Prior Reports & Documentation

| # | Claim in Prior Docs / Reports | Verified Repository Reality | Impact on `OS-007` |
|---|---|---|---|
| 1 | `EXECUTION_REPORT.md` & `PROJECT_MEMORY.md` mark `OS-001`–`OS-006` "COMPLETED & VERIFIED" | **12 functional modules under `app/`** (excluding `discord/` and package-root `__init__.py` markers) remain 1-line docstring placeholders: `app/filters/presets.py`, `app/freshness/evidence.py`, `app/platforms/telegram/handlers/filters.py`, `app/platforms/telegram/handlers/sources.py`, `app/platforms/telegram/keyboards/filter_menu.py`, `app/platforms/telegram/middlewares/__init__.py`, `app/research/discovery.py`, `app/research/extractors/__init__.py`, `app/research/validators/__init__.py`, `app/services/opportunity_service.py`, `app/services/source_service.py`, `app/sources/manager.py` | Filters UI, custom URL input flow, and middleware context/rate isolation are unimplemented |
| 2 | `PROJECT_MEMORY.md:217` claims `app/main.py` & `scripts/run_bot.py` provide a runnable bot bootstrap | `app/main.py` (`ApplicationRuntime`) never imports, creates, starts, or stops `TelegramBotClient` (`app/main.py:22-116`). With a token set, `run_app()` waits on `stop_event` without polling Telegram | R2 critical integration blocker |
| 3 | `EXECUTION_REPORT.md` lists `handlers/research.py` as integrated in `OS-006` | `TelegramBotClient.setup()` (`app/platforms/telegram/client.py:46-53`) only registers `start`, `menu`, `categories`; `research`, `filters`, `sources` are omitted, and `categories.py:43` + `research.py:79` both bind `F.data.startswith("cat:")` | R2 critical routing blocker |
| 4 | `EXECUTION_REPORT.md:17` & `OS-003` AC-003-8 claim non-blocking async Gemma 4 inference | `GoogleGemmaProvider.extract_opportunities` (`app/ai/providers/google_gemma.py:73`) calls synchronous `client.models.generate_content(...)` inside `async def`, blocking the event loop | R3 critical async/timeout blocker |
| 5 | `EXECUTION_REPORT.md:45` states `MAX_CONCURRENT_TASKS=5` | `app/config/settings.py:66`, `.env.example`, and `OS-001` define `IN_MEMORY_MAX_CONCURRENT_JOBS=3` | Doc discrepancy (`EXECUTION_REPORT.md`) |
| 6 | `EXECUTION_REPORT.md:50,65` cites `@OpportunityScoutBot` and categories `hackathon`, `startup_grant` | `TELEGRAM_BOT_USERNAME` is unset; category taxonomy diverges across `default_sources.yaml` (3 keys; 0 sources for `ideathons`, `startup_opportunities`, `internships_ppo`), `docs/source_management.md` (4 keys), `ExtractedOpportunity` docstring (4 keys), and `OpportunityCategory` / `category_menu.py` / `EvidenceValidator` (6 keys) | Category handling & docs reconciliation needed |
| 7 | `phase-00-inspection.md` & `.loop-engineering-state.json:111-115` report `.env` absent and `GEMINI_API_KEY` missing | `.env` exists and `GEMINI_API_KEY` is present (`has_value=True`); only `TELEGRAM_BOT_TOKEN` & `TELEGRAM_BOT_USERNAME` are missing | Update `.loop-engineering-state.json` & inspection docs accurately |
| 8 | `README.md:70` says repo is at "scaffolding alignment stage" | 41 `app/` modules and 57 unit tests exist, though integration wiring and 12 placeholder modules remain | Update `README.md` in R6 |
| 9 | `phase-00-inspection.md:19,143-145` reports unborn `master` branch; no `phase-02-*.md` exists | Repo is on `main` synced with `origin/main` (5 commits, clean tree); Phase 02 is recorded in `EXECUTION_REPORT.md` only | Updated baseline recorded |
| 10 | `EXECUTION_REPORT.md` omits `ruff` and `mypy` status | `ruff` fails with 163 findings (including 2 `F821` undefined `Any` errors); `mypy` fails with 23 errors across 12 files | R6 syntax/lint gate must address static checks |
| 11 | Prompt & pipeline completeness claims in `OS-003`/`OS-005`/`OS-006` | `google_gemma.py:60-69` uses an inline prompt instead of loading `app/ai/prompts/*.md`; `ResearchOrchestrator` does not enforce `RESEARCH_DELAY_BETWEEN_REQUESTS_SECONDS` or `RESEARCH_MAX_PAGES_PER_SOURCE`; `FreshnessChecker` lacks `announcement_date` / "just launched" check; `ResponseFormatter` lacks `<= 4096` char enforcement | Pipeline & UX hardening gaps for `OS-007` |

---

## 4. Exact File & Line Integration Gaps (R2–R6)

### R2. Application Startup & Telegram Router Integration
1. **`app/main.py:22-116`:** `ApplicationRuntime` does not instantiate `TelegramBotClient`, inject `Settings`/`task_manager`/`rate_limiter`/`research_service`, launch polling via an async task (`handle_signals=False` so `ApplicationRuntime` owns shutdown), or call `telegram_client.stop()` in `ApplicationRuntime.stop()`.
2. **`app/platforms/telegram/client.py:26-27`:** Uses `Any` without importing `from typing import Any` (flagged by both `ruff` `F821` and `mypy`).
3. **`app/platforms/telegram/client.py:46-53`:** Registers only `start.router`, `menu.router`, `categories.router`. Missing: `research.router`, `filters.router`, `sources.router`, plus an invalid/unknown callback fallback.
4. **`app/platforms/telegram/client.py:72-81`:** `stop()` does not wrap `bot.session.close()` in `try/finally` or reset `self.bot` / `self._is_polling` on partial failure.
5. **`app/platforms/telegram/handlers/categories.py:43` vs `research.py:79`:** Duplicate `F.data.startswith("cat:")` registration; `categories.py` intercepts category clicks with a static stub and blocks `research.py` from running.
6. **`app/platforms/telegram/handlers/filters.py:1` & `keyboards/filter_menu.py:1`:** 1-line placeholders; no filter menu or toggle callbacks exist.
7. **`app/platforms/telegram/handlers/sources.py:1` & `keyboards/main_menu.py:21,31`:** `menu:custom_url` callback has no handler; `ResearchDialogState.entering_custom_url` (`states.py:22`) is unused.
8. **`app/platforms/telegram/handlers/research.py` & `keyboards/pagination.py:21-24`:** No handler for `page:<category>:<page_num>` or `page:noop`; no volatile bounded in-memory pagination store.

### R3. Gemma Asynchronous Integration
1. **`app/ai/providers/google_gemma.py:73`:** Calls synchronous `client.models.generate_content(...)` inside `async def extract_opportunities()`, blocking the event loop and defeating `asyncio.wait_for` (`app/ai/client.py:53-56`). Must use `await client.aio.models.generate_content(...)` (with `asyncio.to_thread` fallback only for sync injected mock clients).
2. **`app/ai/providers/google_gemma.py:30,74`:** Uses `DEFAULT_GEMMA_CONFIG` instead of honoring `self.settings.ai_model` / `self.settings.ai_thinking_level`.
3. **`app/ai/providers/google_gemma.py:84-92`:** Does not strip JSON markdown fences if returned and converts `pydantic.ValidationError` into `GemmaProviderError` (triggering retries).
4. **`app/ai/client.py:71-76`:** Quota check looks for `"429"` or `"quota"`; should also isolate `"resource_exhausted"` / `"rate limit"` without retrying.
5. **`app/ai/validators/evidence_validator.py:31-70`:** Does not validate `item.official_source_url` with `is_safe_url()` and only logs a warning on ungrounded titles.

### R4. Browser Integration Gate (Obscura & Playwright)
1. **`app/research/browser/obscura_client.py:26-56`:** Gate verified intact (`OBSCURA_UNVERIFIED_PENDING_POC` when `.test-artifacts/obscura/` or binary is absent). Must NOT be bypassed.
2. **`app/research/browser/playwright_client.py:56-75`:** `await browser.close()` at line 74 is inside `try:` rather than `try/finally:`; `page.close()`, `context.close()`, and `browser.close()` are skipped if `page.goto` or extraction raises/times out.
3. **`app/research/browser/playwright_client.py:66,72`:** Uses regex-only `strip_html_tags(content)` (which preserves `<script>`/`<style>` contents) instead of `parse_html_page(content, base_url=url)`, and filters `valid_links` with `h.startswith("http")` instead of `is_safe_url(h)`.
4. **`app/research/fetchers/__init__.py:44,61-67`:** Outer `research_request_timeout_seconds` (30s) equals `playwright_timeout_ms` (30000ms), racing `asyncio.wait_for`; when Playwright is installed and fails (`FETCH_ERROR`), line 63 returns failure instead of attempting lightweight HTTP fallback if appropriate.

### R5. Complete Research Pipeline & Ten No-Persistence / Multi-User Invariants
1. **`app/platforms/telegram/handlers/research.py:24-31, 60-61`:** Uses standalone `_GLOBAL_RESEARCH_SERVICE` and bypasses `ApplicationRuntime.rate_limiter`, `ApplicationRuntime.task_manager`, and handler-level `cleanup_request` / error recovery.
2. **`app/research/orchestrator.py:177`:** `evidence_summary=item.evidence_snippet or page.text[:400]` falls back to arbitrary leading page text; header CTAs like `"Register now"` can trigger false `VERIFIED_OPEN` in `FreshnessChecker` (`app/freshness/checker.py:68-70`).
3. **`app/research/orchestrator.py:118,161`:** Discards `FetchedPage.links` and never populates `Opportunity.description`; does not enforce `RESEARCH_DELAY_BETWEEN_REQUESTS_SECONDS` / `SourceConfig.rate_limit_delay_seconds` or `RESEARCH_MAX_PAGES_PER_SOURCE`.
4. **`app/freshness/checker.py:42-74`:** Does not evaluate `Opportunity.announcement_date` or the "just launched" rule.
5. **`app/filters/engine.py:36-39`:** `free_only=True` only rejects `"paid" in fee_lower`, allowing `"Unknown"` through.
6. **`app/platforms/telegram/formatters/response_formatter.py:14,32,42-68`:** Does not `html.escape(url, quote=True)` or validate `is_safe_url(url)` inside `<a href='{url}'>`, and does not clamp/truncate messages to Telegram's `<= 4096` character limit.
7. **`app/sources/default_sources.yaml`:** Contains 0 sources for `ideathons`, `startup_opportunities`, and `internships_ppo` (3 of 6 category buttons in `category_menu.py`).

#### Verification of the Ten No-Persistence & Multi-User Invariants
- **AST Import Scan (`app/`):** Zero prohibited DB/cache imports (`sqlite3`, `aiosqlite`, `redis`, `psycopg2`, `asyncpg`, `pymongo`, `boto3`, `sqlalchemy`, `tortoise`, `peewee`, `libsql`, `turso`).
- **Logger Audit (`app/`):** 56 `logger.*` calls verified; none log `user_id`, `chat_id`, `TELEGRAM_BOT_TOKEN`, or `GEMINI_API_KEY`. Note: `obscura_client.py:59`, `playwright_client.py:87`, and `fetchers/__init__.py:37,49,58,91` log `url`, so user-supplied custom URLs should avoid leaking raw query strings when `LOG_REQUEST_CONTENT=false`.
- **Multi-User / Chat Isolation Status:** `RequestContext` and `research.py` reply only to the invoking `callback_query.message.chat.id` — **however**, per-user rate limiting, bounded concurrency, and per-user task cancellation are NOT enforced until `research.py` is wired to `ApplicationRuntime.rate_limiter` and `ApplicationRuntime.task_manager` (R2/R5).

### R6. Testing, Linting, Live Smoke Test & Documentation Gaps
- `tests/integration/` has **0** integration tests; `tests/fixtures/` has **0** HTML fixtures.
- `ruff` has 163 findings (including 2 `F821` undefined-name bugs); `mypy` has 23 errors.
- Live Telegram smoke test is currently `BLOCKED pending credentials` (`TELEGRAM_BOT_TOKEN` & `TELEGRAM_BOT_USERNAME` missing; `aiogram` not installed).
- `PROJECT_MEMORY.md`, `README.md`, `docs/architecture.md`, `docs/setup.md`, and `docs/loop-engineering/EXECUTION_REPORT.md` contain stale claims and must be updated after integration; `docs/loop-engineering/PHASE-03-EXECUTION-REPORT.md` must be created after `OS-007` completes.

---

## 5. Recommended Integration Milestones & Dependency Order (`OS-007` Scope)

`prd/OS-007-system-integration-and-e2e-validation.md` depends on `OS-001` through `OS-006` and executes across these milestones:
1. **M1 (Current — Pre-Flight & PRD, R1):** Produce `docs/loop-engineering/phase-03-inspection.md`, `prd/OS-007-system-integration-and-e2e-validation.md`, and update `.loop-engineering-state.json`.
2. **M2 (Startup, Runtime & Telegram Routers, R2 + R5 runtime isolation):** Wire `TelegramBotClient` into `ApplicationRuntime`, fix `client.py` `Any` & shutdown, resolve `cat:` router collision, implement `filters`/`sources`/pagination/fallback handlers, wire `RateLimiter`/`InMemoryTaskManager`/`cleanup_request`, and harden `ResponseFormatter` (`<= 4096` chars + escaped safe URLs).
3. **M3 (Async Gemma 4 & Pipeline Hardening, R3 + R5 domain logic):** Switch `GoogleGemmaProvider` to non-blocking async `client.aio.models.generate_content`, isolate quota/validation errors, fix `evidence_summary` fallback, validate official URLs, enforce pacing/freshness/`free_only` rules.
4. **M4 (Browser Gate & Playwright Lifecycle, R4):** Retain `OBSCURA_UNVERIFIED_PENDING_POC` gate, fix `PlaywrightClient` `try/finally` close + `parse_html_page` + `is_safe_url` link filtering, and harden `PageFetcher` timeout/fallback.
5. **E2E_TRACK & M5_FINAL (E2E Suite, Verification, Review & Docs, R5–R7):** Create `tests/fixtures/` + `tests/integration/`, run unit + integration suites (`-p no:cacheprovider`) + syntax/ruff checks, execute or mark `BLOCKED pending credentials` for live smoke test, run `loop-engineering-review`, and update all project docs and execution reports.
