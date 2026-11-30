---
id: OS-001
title: Application Foundation and Runtime
status: completed
dependencies: []
priority: critical
phase: mvp
---

# OS-001: Application Foundation and Runtime

## 1. Unique ID & Title
- **ID:** `OS-001`
- **Title:** Application Foundation and Runtime

## 2. Dependencies
- **Upstream Dependencies:** None (`[]`)
- **Downstream Dependents:** `OS-002`, `OS-003`, `OS-004`, `OS-005`, `OS-006`

## 3. Goals
Establish the strictly stateless, zero-database Python runtime foundation for Opportunity Scout, covering application bootstrap, environment configuration and validation, privacy-safe operational logging, in-memory request context lifecycle, bounded async task management, per-user in-memory rate limiting, guaranteed teardown cleanup, and shared cross-platform/utility primitives.

## 4. User Flows
1. **Application Startup Flow:**
   - Operator runs `python scripts/run_bot.py` (delegating to `app/main.py`).
   - Application loads environment settings via `app/config/settings.py`, validates required structural invariants (`BOT_ACCESS_MODE=public`, `PERSIST_*=false`, `LOG_*=false`), initializes privacy-safe logging via `app/utils/logging_config.py`, constructs the in-memory runtime components (`InMemoryTaskManager`, `RateLimiter`, cleanup hooks), and starts the configured platform runner cleanly without initializing any database or Redis connection.
2. **Ephemeral Request Lifecycle Flow:**
   - A platform adapter constructs an isolated in-memory `RequestContext` (`app/runtime/request_context.py`, `app/platforms/common/request_context.py`).
   - `RateLimiter` (`app/runtime/rate_limiter.py`) checks per-user request quota in volatile memory.
   - `InMemoryTaskManager` (`app/runtime/in_memory_task_manager.py`) schedules the async job within `IN_MEMORY_MAX_CONCURRENT_JOBS`.
   - On completion, failure, or cancellation, `cleanup.py` (`app/runtime/cleanup.py`) clears in-memory references, cancels any dangling child tasks, and removes any request-scoped temporary browser cache files.
3. **Graceful Shutdown Flow:**
   - On `SIGINT`/`SIGTERM` or runtime stop, `app/main.py` cancels active in-memory tasks, awaits bounded teardown, executes `cleanup.py` across active contexts, and exits cleanly with zero persisted user/session artifacts.

## 5. Testable Acceptance Criteria
Every scope item maps directly to existing scaffolded modules in `PROJECT_MEMORY.md` §3:
- **AC-001-1 (Application Bootstrap):** `scripts/run_bot.py` and `app/main.py` provide the runnable entry point that initializes settings, logging, and runtime services and supports clean async startup and graceful shutdown without requiring any database, Redis, or migration step.
- **AC-001-2 (Configuration & Environment Validation):** `app/config/settings.py` loads configuration from process environment / `.env` (via `python-dotenv`) matching all keys defined in `.env.example` (`APP_ENV`, `APP_TIMEZONE`, `LOG_LEVEL`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME`, `BOT_ACCESS_MODE`, `AI_ENABLED`, `AI_PROVIDER`, `GEMINI_API_KEY`, `AI_MODEL`, `AI_THINKING_LEVEL`, `AI_REQUEST_TIMEOUT_SECONDS`, `AI_MAX_RETRIES`, `AI_MAX_CONCURRENT_REQUESTS`, `RESEARCH_*`, `OBSCURA_*`, `PLAYWRIGHT_*`, `IN_MEMORY_*`, `PERSIST_*`, `LOG_*`), validates numeric bounds and enum/boolean values, rejects conflicting persistence flags (`PERSIST_CONVERSATIONS`, `PERSIST_RESEARCH_RESULTS`, `PERSIST_USER_DATA` must remain `false`) or non-public access modes, and never logs or repr-prints secret values (`TELEGRAM_BOT_TOKEN`, `GEMINI_API_KEY`, `DISCORD_BOT_TOKEN`).
- **AC-001-3 (Privacy-Safe Logging Configuration):** `app/utils/logging_config.py` configures structured operational logging honoring `LOG_LEVEL`, `LOG_REQUEST_CONTENT=false`, `LOG_USER_IDENTIFIERS=false`, and `LOG_PERSIST_TO_FILE=false` (stdout/stderr only, no log file persistence in MVP), redacting tokens/API keys and preventing user IDs, usernames, query text, or scraped payloads from appearing in logs.
- **AC-001-4 (Stateless Request Context):** `app/runtime/request_context.py` and `app/platforms/common/request_context.py` generate unique, isolated per-request in-memory contexts (`request_id`, ephemeral user/chat key scoped only for the request lifetime, custom URLs, filter options, temporary scratch paths) that never write to disk or share mutable state across concurrent requests.
- **AC-001-5 (In-Memory Task Manager & Concurrency):** `app/runtime/in_memory_task_manager.py` tracks active `asyncio` tasks strictly in memory, enforces `IN_MEMORY_MAX_CONCURRENT_JOBS` (default `3`), supports per-request cancellation, and removes task references immediately upon completion or error.
- **AC-001-6 (In-Memory Per-User Rate Limiter):** `app/runtime/rate_limiter.py` implements an ephemeral sliding-window or token-bucket rate limiter keyed in memory using `IN_MEMORY_RATE_LIMIT_PER_USER_PER_MINUTE` (default `5`), pruning stale in-memory buckets automatically so memory does not grow unbounded over long uptimes.
- **AC-001-7 (Guaranteed Teardown & Cleanup):** `app/runtime/cleanup.py` clears in-memory request buffers/ephemeral URLs/DOM strings and deletes any temporary request directory or browser cache files in `finally` blocks on completion, error, timeout, or cancellation.
- **AC-001-8 (Shared Platform Contracts & Utilities):** `app/platforms/common/interfaces.py`, `app/platforms/common/response_models.py`, `app/utils/dates.py`, `app/utils/text.py`, and `app/utils/urls.py` provide minimal, reusable cross-cutting primitives (platform adapter protocols, response DTOs, timezone-aware date parsing/comparison using `APP_TIMEZONE`, text normalization, safe URL validation/normalization) reused by downstream PRDs without speculative abstractions.

## 6. Architecture Requirements
- **Strictly Stateless / Zero-Database:** Zero SQLite, Turso/libSQL, PostgreSQL, MySQL, MongoDB, DynamoDB, Redis, S3, or EFS usage anywhere in runtime, config, or dependencies.
- **Public Multi-User Ready:** Enforces `BOT_ACCESS_MODE=public` and does not implement `TELEGRAM_ALLOWED_USER_IDS` allowlists.
- **Compute-Only AWS EC2 Target:** Outbound-only runtime model; handles Linux (`/usr/local/bin/obscura`) and Windows development paths cleanly via config.
- **Ponytail / YAGNI Reuse:** Keep modules minimal, cohesive, and directly aligned with `PROJECT_MEMORY.md` §3; reuse `python-dotenv`, `pydantic` (or stdlib `dataclasses`), and standard `asyncio`/`logging` without adding heavy DI frameworks or extra runtime dependencies.

## 7. Privacy and Security Requirements
- Enforces all **Ten No-Persistence Rules** from `docs/data_privacy.md`: no DBs, no Redis, no conversation storage, no result persistence, no saved opportunities, no user profiles, no persistent preferences, no request-content logging, no persistent HTML snapshots, and no persistent research history.
- Logging redaction filter strips `GEMINI_API_KEY`, `TELEGRAM_BOT_TOKEN`, and bearer/query-param tokens if accidentally passed in exception messages.
- Secret values in `Settings` must be masked in `__repr__`/`__str__` and never serialized to disk or logs.
- URL validation in `app/utils/urls.py` rejects non-HTTP(S) schemes (`file://`, `javascript:`, `data:`) and private/loopback SSRF targets where applicable for user-submitted URLs.

## 8. Error Handling
- Missing optional/external credentials (`TELEGRAM_BOT_TOKEN`, `GEMINI_API_KEY`) must produce clear, categorized configuration/startup status errors (without printing secret values or crashing unit imports) so modules remain testable independently.
- Invalid configuration values (e.g., `PERSIST_USER_DATA=true`, negative concurrency/rate limits, malformed `APP_TIMEZONE`) raise an explicit `ConfigurationError` at validation time.
- Cleanup failures in `cleanup.py` are caught, logged via generic error codes (e.g., `CLEANUP_WARNING`), and never mask the primary task exception or leave dangling task references.

## 9. Testing Requirements
- Unit tests under `tests/unit/` covering:
  - Settings loading, defaults, validation failures (invalid `PERSIST_*`, invalid `BOT_ACCESS_MODE`, invalid numeric bounds), and secret masking in `repr`/`str` and logs.
  - Privacy-safe logging verifying no secret values, user IDs, or request content appear in captured log records, and no log files are created when `LOG_PERSIST_TO_FILE=false`.
  - `RateLimiter` enforcement (`IN_MEMORY_RATE_LIMIT_PER_USER_PER_MINUTE`), multi-user isolation, and expired-bucket pruning.
  - `InMemoryTaskManager` concurrency cap (`IN_MEMORY_MAX_CONCURRENT_JOBS`), cancellation, and post-completion reference removal.
  - `cleanup.py` guaranteed temporary file/directory removal and buffer clearing on normal exit, exception, and task cancellation.
  - `app/utils/{dates,text,urls}.py` edge cases (empty inputs, malformed dates, invalid URL schemes).
- All tests must run without `.env`, Telegram credentials, Gemini API keys, or Obscura binaries.

## 10. Out-of-Scope Items
- Discord bot runtime implementation (keep `app/platforms/discord/` structure only).
- AWS infrastructure provisioning or deployment automation.
- Installing the third-party Obscura Antigravity plugin.
- Any database (SQLite, PostgreSQL, Turso, MongoDB, DynamoDB) or Redis integration.
- Persistent conversation, profile, or research result storage.
- Scheduled background opportunity scans.
- Paid API providers or local model deployment.
- Web dashboard development.
