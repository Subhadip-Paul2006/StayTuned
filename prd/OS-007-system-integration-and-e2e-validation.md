---
id: OS-007
title: System Integration and End-to-End Validation
status: completed
dependencies:
  - OS-001
  - OS-002
  - OS-003
  - OS-004
  - OS-005
  - OS-006
priority: critical
phase: integration
---

# OS-007: System Integration and End-to-End Validation

## 1. Unique ID & Title
- **ID:** `OS-007`
- **Title:** System Integration and End-to-End Validation

## 2. Dependencies
- **Upstream Dependencies:** `["OS-001", "OS-002", "OS-003", "OS-004", "OS-005", "OS-006"]`
- **Downstream Dependents:** `[]`

## 3. Goals
Integrate the six implemented Opportunity Scout MVP modules (`OS-001` through `OS-006`) into a genuinely wired, production-grade, stateless public Telegram bot application without rewriting from scratch, resolving all startup, router, async Gemma 4, browser lifecycle, runtime isolation, and pipeline handoff gaps, and validating the full end-to-end research lifecycle via automated integration tests, static checks, independent `loop-engineering-review`, optional live smoke testing (when credentials exist), and accurate documentation updates.

## 4. User Flows
1. **Application Startup & Graceful Shutdown Flow (`R2`):**
   - Operator launches `python scripts/run_bot.py` -> `app/main.py` (`ApplicationRuntime`).
   - Application loads and validates `Settings`, configures privacy-safe logging, initializes `InMemoryTaskManager`, `RateLimiter`, `ResearchService`, and `TelegramBotClient` (registering `start`, `menu`, `categories`, `research`, `filters`, `sources`, and unknown-callback fallback).
   - If `TELEGRAM_BOT_TOKEN` (or `aiogram`) is unavailable, the application logs clearly, never claims polling is running, and exits cleanly with zero hanging tasks.
   - When valid credentials exist, outbound long polling runs until `SIGINT`/`SIGTERM`, then stops polling, cancels active research tasks, clears ephemeral RAM state, and closes bot sessions cleanly.
2. **Interactive Telegram Discovery, Filtering & Custom URL Flow (`R2`, `R5`):**
   - Any public Telegram user (`BOT_ACCESS_MODE=public`) sends `/start`, navigates `menu:main` / `menu:categories` / `menu:about`, toggles ephemeral filters (`menu:filters`, `filter:toggle:*`, `filter:reset`), optionally submits a single-request custom URL (`menu:custom_url`), and triggers category or full research (`cat:*`, `menu:research_all`).
   - `research.py` enforces `RateLimiter` and `InMemoryTaskManager`, dispatches non-blocking async research, displays bounded paginated results (`<= 4096` chars, explicit `Unknown` fields, official URLs) supporting `page:*` / `page:noop`, and safely answers invalid callbacks.
3. **End-to-End Stateless Research Pipeline Flow (`R3`, `R4`, `R5`):**
   - `RequestContext` -> `RateLimiter` -> `InMemoryTaskManager` -> `ResearchService` -> `ResearchOrchestrator` -> `SourceRegistry` -> `PageFetcher` (SSRF guard, Obscura gated at `OBSCURA_UNVERIFIED_PENDING_POC`, headless `PlaywrightClient` with guaranteed `try/finally` cleanup, lightweight HTTP fallback) -> `SimpleHTMLParser` -> non-blocking async `AIClient` / `GoogleGemmaProvider` -> `EvidenceValidator` -> `FreshnessChecker` -> `OpportunityDeduplicator` -> `FilterEngine` -> `ResponseFormatter` -> Telegram response in requesting chat only -> `cleanup_request(context)`.
4. **Concurrent Multi-User Isolation & Failure Recovery Flow (`R5`, `R6`):**
   - Simultaneous users execute research across different categories and ephemeral custom URLs/filters; one source timeout/error or AI quota error does not crash sibling sources or other users; cancellation, completion, and failure all release RAM/temp files with zero persisted history.

## 5. Testable Acceptance Criteria
- **AC-007-1 (Application Startup & Conditional Polling — `R2`):**
  - `app/main.py` (`ApplicationRuntime`) initializes `Settings`, privacy-safe logging, `InMemoryTaskManager`, `RateLimiter`, `ResearchService`, and `TelegramBotClient`, injecting runtime dependencies into `Dispatcher` workflow data.
  - Polling starts ONLY when valid `TELEGRAM_BOT_TOKEN` and `aiogram` are available; when absent, the application exits cleanly without claiming the bot is running.
- **AC-007-2 (Complete 6-Router Registration & Collision-Free Callbacks — `R2`):**
  - `TelegramBotClient.setup()` defines `typing.Any` cleanly and registers all 6 routers (`start`, `menu`, `categories`, `research`, `filters`, `sources`) plus an unknown-callback fallback handler with zero duplicate handlers and zero overlapping `cat:` callback patterns, ensuring `research.router` executes on category triggers.
- **AC-007-3 (Graceful Shutdown & Interactive UX Flows — `R2`):**
  - Shutdown stops Telegram polling, cancels all active research tasks via `InMemoryTaskManager.cancel_all()`, resets transient runtime buckets, closes `bot.session` in `try/finally`, and clears request-scoped memory.
  - `/start`, `menu:main`, `menu:categories`, `menu:about`, `cat:<category>`, `menu:research_all`, `menu:filters`/`filter:*`, `menu:custom_url` (with SSRF validation), `page:<category>:<page_num>` / `page:noop`, and invalid callback queries are all handled safely.
- **AC-007-4 (Non-Blocking Async Gemma 4 Integration — `R3`):**
  - `GoogleGemmaProvider.extract_opportunities` executes model inference asynchronously (`await client.aio.models.generate_content(...)`, or `asyncio.to_thread` fallback only for sync injected mock clients) without blocking the asyncio event loop.
  - Preserves `AI_REQUEST_TIMEOUT_SECONDS`, `AI_MAX_RETRIES`, `AI_MAX_CONCURRENT_REQUESTS`, and honors `settings.ai_model` / `ai_thinking_level`.
  - Isolates HTTP 429 / `quota` / `resource_exhausted` errors without crashing other users' requests, validates structured JSON output (coercing missing/unverified fields to `"Unknown"` and never trusting AI-claimed openness), and executes all tests with mocked responses when avoiding live paid calls.
- **AC-007-5 (Obscura POC Gate & Playwright Headless Lifecycle — `R4`):**
  - Obscura stays strictly gated at `OBSCURA_UNVERIFIED_PENDING_POC` unless an independent POC report with actual passing evidence (`.test-artifacts/obscura/<run>/{REPORT.md, summary.json}` and binary) exists; fallback routing to Playwright / HTTP remains intact without bypassing the gate.
  - `PlaywrightClient` guarantees `page.close()`, `context.close()`, and `browser.close()` in `try/finally` on success, error, timeout, or cancellation, extracts clean text (stripping `<script>`/`<style>` via `parse_html_page`) and `is_safe_url`-validated links, enforces timeouts, and cleans temporary artifacts; verified against controlled HTML fixtures / local test server + mocked tests (and a controlled public test site if network access is available, without bypassing CAPTCHA/auth/security).
- **AC-007-6 (End-to-End Pipeline Handoffs & Quality Guarantees — `R5`):**
  - Full pipeline handoffs (`Telegram callback -> RequestContext -> RateLimiter -> InMemoryTaskManager -> SourceRegistry -> PageFetcher -> HTML extraction -> Gemma 4 -> EvidenceValidator -> FreshnessChecker -> OpportunityDeduplicator -> FilterEngine -> ResponseFormatter -> Telegram result`) execute cleanly.
  - Source failures are isolated per source, concurrent source fetches obey `RESEARCH_MAX_CONCURRENT_SOURCES`, intra-run duplicates are merged/removed, expired deadlines/closed notices are rejected, unverified status is never shown as open, evidence summaries & validated official URLs are preserved (no raw header CTA false positives, escaped safe URLs, `<= 4096` char Telegram limit), and results are delivered only to the requesting `chat_id`.
- **AC-007-7 (Ten No-Persistence & Multi-User Isolation Invariants — `R5`):**
  - Verified across simultaneous users and categories: (1) no SQL/NoSQL DB, (2) no Redis/cache store, (3) no conversation DB, (4) no persisted research results, (5) no saved opportunities, (6) no persistent user profiles, (7) no persistent preferences/filters, (8) no tokens, user IDs, or complete user queries/request content in logs, (9) no persistent HTML/DOM snapshots, (10) no persistent research history; plus isolated per-user cancellation, per-user rate limits, completion cleanup, and failure cleanup.
- **AC-007-8 (Integration Suite, Static Checks, Live Smoke Gate, Review & Docs — `R6`, `R7`):**
  - `tests/integration/` + `tests/fixtures/` pass all mock E2E success, failure, concurrency, and invariant scenarios (`python -m pytest tests/integration -p no:cacheprovider -v`), and all existing unit tests pass (`python -m pytest tests/unit -p no:cacheprovider -v`).
  - Python AST syntax checks and installed lint checks (`ruff check --no-cache`) pass without claiming unverified live Telegram/Gemma/browser runs.
  - Optional live smoke test passes with non-secret evidence only if valid Telegram + Gemini credentials and runtime packages exist; otherwise explicitly recorded `BLOCKED pending credentials`.
  - Independent `loop-engineering-review` completes with zero unresolved critical/high findings (max 3 repair attempts per root failure), and `PROJECT_MEMORY.md`, `README.md`, `docs/architecture.md`, `docs/setup.md`, `docs/loop-engineering/EXECUTION_REPORT.md`, and `docs/loop-engineering/PHASE-03-EXECUTION-REPORT.md` accurately reflect verified reality (`OS-007` marked `COMPLETED` only if all criteria pass, else `BLOCKED`).

## 6. Architecture Requirements
- Strictly preserves stateless, zero-database, zero-Redis, compute-only architecture (`BOT_ACCESS_MODE=public`, `PERSIST_*=false`, `LOG_*=false`).
- Follows Ponytail minimal-code philosophy: repair and wire existing `OS-001`–`OS-006` modules without rewriting from scratch or adding speculative frameworks.
- Respects all `R7` out-of-scope boundaries (no Discord implementation, no AWS/EC2 provisioning, no `git push`, no DB/Redis, no Obscura plugin install, no paid AI providers).

## 7. Privacy and Security Requirements
- Zero secrets (`TELEGRAM_BOT_TOKEN`, `GEMINI_API_KEY`, `DISCORD_BOT_TOKEN`) ever logged, committed, or written to `.loop-engineering-state.json` or reports.
- Escapes all scraped text and `href` URLs in Telegram HTML cards (`html.escape(..., quote=True)` + `is_safe_url()`), preventing markup injection or unsafe schemes.
- Scopes custom URLs, filter choices, and pagination buffers strictly to the requesting user/chat in volatile memory with bounded eviction and guaranteed teardown.

## 8. Error Handling
- Missing `TELEGRAM_BOT_TOKEN` or `aiogram` causes clean exit on startup without false "running" claims.
- Per-source fetch timeouts, HTTP errors, AI parse errors, and quota errors isolate cleanly without aborting sibling sources or crashing other users' requests.
- Telegram API delivery/edit errors (`TelegramBadRequest`, `TelegramRetryAfter`) and expired/cross-user pagination callbacks are handled gracefully with user-safe messages.

## 9. Testing Requirements
- `python -m pytest tests/unit -p no:cacheprovider -v` (existing 57+ unit tests pass).
- `python -m pytest tests/integration -p no:cacheprovider -v` (mock Telegram + mock Gemma + mock/local-server Playwright + HTML fixtures covering R2–R5 & all 10 invariants).
- Controlled local HTTP server Playwright lifecycle test (and public site test only if Playwright + network are available) without bypassing CAPTCHA/auth.
- Python AST syntax check and `ruff check --no-cache app tests scripts`.
- Live smoke test executed ONLY when valid credentials & packages exist; otherwise explicitly marked `BLOCKED pending credentials`.

## 10. Out-of-Scope Items
- Implementing Discord bot commands/runtime (`app/platforms/discord/` remains structural placeholder only).
- Provisioning AWS infrastructure or deploying to EC2.
- Pushing changes to remote Git (`git push`).
- Introducing any database, Redis, or persistent conversation/opportunity storage.
- Installing the Obscura Antigravity plugin or bypassing the `OBSCURA_UNVERIFIED_PENDING_POC` gate.
- Adding paid AI providers or speculative features beyond `OS-007`.
