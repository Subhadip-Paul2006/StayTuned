---
id: OS-002
title: Public Telegram Bot Foundation
status: completed
dependencies:
  - OS-001
priority: critical
phase: mvp
---

# OS-002: Public Telegram Bot Foundation

## 1. Unique ID & Title
- **ID:** `OS-002`
- **Title:** Public Telegram Bot Foundation

## 2. Dependencies
- **Upstream Dependencies:** `["OS-001"]`
- **Downstream Dependents:** `["OS-006"]`

## 3. Goals
Build the public, multi-user Telegram Bot foundation using `aiogram 3` with outbound long polling, `/start` entry point, main inline keyboard, category selection flow, ephemeral per-user request isolation, in-memory per-user rate limiting, non-blocking concurrent request execution, safe error/cancellation handling, and zero persistent conversation state.

## 4. User Flows
1. **Public Discovery & `/start` Flow:**
   - Any Telegram user discovers the bot via its public `@username` (`TELEGRAM_BOT_USERNAME`) and sends `/start`.
   - No allowlist check is performed (`BOT_ACCESS_MODE=public`); the user immediately receives a welcome message and the main inline keyboard (`app/platforms/telegram/keyboards/main_menu.py`).
2. **Main Menu & Category Selection Flow:**
   - User taps a main menu button (e.g., browse opportunity categories, configure ephemeral filters, add an ephemeral custom URL, or start research).
   - `app/platforms/telegram/handlers/menu.py` and `categories.py` present the category selection inline keyboard (`app/platforms/telegram/keyboards/category_menu.py`) and record the choice solely inside an ephemeral in-memory context (`MemoryStorage` or request-scoped state) with zero DB/Redis persistence.
3. **Concurrent Multi-User & Rate-Limited Request Flow:**
   - User A and User B concurrently interact with the bot. Each interaction resolves into an isolated `RequestContext` via middleware/handler wiring (`app/platforms/telegram/middlewares/`).
   - If a single user exceeds `IN_MEMORY_RATE_LIMIT_PER_USER_PER_MINUTE` or global concurrency exceeds `IN_MEMORY_MAX_CONCURRENT_JOBS`, the bot replies politely without affecting other users.
4. **Error & Cancellation Flow:**
   - User cancels an active action or an unexpected runtime error occurs. The handler triggers `cleanup.py`, clears ephemeral user task state, and sends a safe generic message without stack traces or internal details.

## 5. Testable Acceptance Criteria
Every scope item maps directly to `PROJECT_MEMORY.md` §3 modules:
- **AC-002-1 (`aiogram 3` Client & Outbound Long Polling):** `app/platforms/telegram/client.py` initializes `aiogram.Bot` and `aiogram.Dispatcher` with `MemoryStorage` (never Redis/SQLite FSM storage), registers routers/middlewares, and runs outbound long polling (`dp.start_polling`) with clean shutdown support. Fails clearly with a categorized startup error if `TELEGRAM_BOT_TOKEN` is missing.
- **AC-002-2 (Public `/start` Command & No Allowlist):** `app/platforms/telegram/handlers/start.py` handles `/start` for any public Telegram user without checking `TELEGRAM_ALLOWED_USER_IDS` or any user allowlist, verifying `BOT_ACCESS_MODE=public`.
- **AC-002-3 (Main Inline Keyboard & Menu Handler):** `app/platforms/telegram/keyboards/main_menu.py` and `app/platforms/telegram/handlers/menu.py` render and handle main navigation callbacks using deterministic callback data schemas.
- **AC-002-4 (Category Selection):** `app/platforms/telegram/keyboards/category_menu.py`, `app/platforms/telegram/handlers/categories.py`, and `app/platforms/telegram/states.py` support selecting among the canonical categories (`hackathons`, `startup_pitching`, `innovation_challenges`, `startup_opportunities`) and returning to the main menu.
- **AC-002-5 (User Request Isolation):** `app/platforms/telegram/middlewares/` (and `app/platforms/common/request_context.py`) bind each incoming update/callback to an isolated request context keyed ephemerally by chat/user ID for the active request only, ensuring User A's selections or custom inputs cannot leak to User B.
- **AC-002-6 (Per-User In-Memory Rate Limiting):** Telegram middleware/handlers enforce `OS-001`'s `RateLimiter` (`IN_MEMORY_RATE_LIMIT_PER_USER_PER_MINUTE`) per Telegram user ID in volatile memory only, returning a non-intrusive cooldown message when throttled.
- **AC-002-7 (Concurrent Request Handling):** Handlers dispatch long-running work through `OS-001`'s `InMemoryTaskManager` so multiple users' updates execute concurrently without blocking the `aiogram` polling loop.
- **AC-002-8 (Error & Cancellation Handling):** Global/router error handlers and cancel callbacks catch exceptions, release `InMemoryTaskManager` slots, invoke `app/runtime/cleanup.py`, and respond with generic safe error messages (`REQUEST_FAILED`, `RATE_LIMITED`, `CANCELLED`).
- **AC-002-9 (No Persistent Conversations):** Zero conversation logs, user profiles, or FSM checkpoints are written to disk, SQLite, Redis, or external databases; `MemoryStorage` holds only transient UI state in RAM.

## 6. Architecture Requirements
- Built strictly on `aiogram >=3.0.0,<4.0.0` using `Router`s, `CallbackData`/prefix callbacks, and `MemoryStorage`.
- Decoupled from research internals via `app/platforms/common/interfaces.py` and `app/platforms/common/response_models.py` so the shared core remains reusable for future platforms (`discord/` stays untouched placeholder).
- Outbound long polling only (AWS EC2 compute-only; no inbound webhook HTTP server required in MVP).

## 7. Privacy and Security Requirements
- **Public Multi-User Enforcement:** No `TELEGRAM_ALLOWED_USER_IDS` gating; anyone who finds the bot can run `/start`.
- **Ten No-Persistence Rules:** Never persist Telegram user IDs, usernames, chat histories, messages, or FSM state to disk or DB.
- **Privacy-Safe Logging:** Telegram handlers/middlewares must never log `message.from_user.id`, `username`, `first_name`, or `message.text` (`LOG_USER_IDENTIFIERS=false`, `LOG_REQUEST_CONTENT=false`). Log only generic event markers (e.g., `COMMAND_START_HANDLED`, `RATE_LIMIT_EXCEEDED`).
- **Token Protection:** `TELEGRAM_BOT_TOKEN` is accessed exclusively from `Settings` and never echoed in responses or logs.

## 8. Error Handling
- Missing `TELEGRAM_BOT_TOKEN` prevents live polling startup with a clear non-secret error (`MISSING_TELEGRAM_TOKEN`) while keeping unit tests and router/keyboard modules importable and testable offline.
- `TelegramRetryAfter` / `TelegramNetworkError` / expired callback query errors are caught gracefully without crashing the dispatcher loop.
- Concurrent limit exhaustion (`IN_MEMORY_MAX_CONCURRENT_JOBS`) notifies the requesting user politely to retry shortly.

## 9. Testing Requirements
- Unit and integration tests (with mocked `aiogram.Bot` / `Message` / `CallbackQuery` updates — no live `TELEGRAM_BOT_TOKEN` required):
  - `/start` accessible to arbitrary distinct user IDs with zero allowlist rejection.
  - Main menu and category keyboard generation and callback routing.
  - Concurrent updates from two distinct simulated users confirming state isolation (no cross-user leakage).
  - Rate limiter blocking excess requests from User A while allowing User B immediately.
  - Cancellation and exception paths verifying `cleanup.py` runs and logs contain no user IDs, message text, or tokens.
- Live bot connectivity test marked `BLOCKED` / skipped cleanly when `TELEGRAM_BOT_TOKEN` is unset.

## 10. Out-of-Scope Items
- Discord bot implementation (keep existing `app/platforms/discord/` placeholders only).
- AWS infrastructure provisioning or webhook ingress setup.
- Persistent conversation history, user profiles, or saved opportunities.
- Personal Telegram ID allowlists or authentication gates.
- Scheduled background notifications or push alerts.
- Web dashboard or external admin UI.
