---
id: OS-006
title: Telegram Research Experience
status: completed
dependencies:
  - OS-001
  - OS-002
  - OS-005
priority: high
phase: mvp
---

# OS-006: Telegram Research Experience

## 1. Unique ID & Title
- **ID:** `OS-006`
- **Title:** Telegram Research Experience

## 2. Dependencies
- **Upstream Dependencies:** `["OS-001", "OS-002", "OS-005"]`
- **Downstream Dependents:** `[]`

## 3. Goals
Deliver the complete interactive Telegram research user experience on top of `OS-002` and `OS-005`: category-based research triggers, ephemeral custom URL and filter controls, live non-persistent progress updates, structured Telegram opportunity cards with `Unknown`-field clarity and official source links, in-memory pagination, safe error/empty-result messaging, strict multi-user concurrency isolation, and guaranteed temporary execution cleanup.

## 4. User Flows

**Hackathon amendment (2026-12-03):** `cat:hackathons` opens a user/chat/message-scoped preference
menu, default Any/Open/Any, and MUST NOT run research until Start Research. Mode choices are
Online/Offline/Any; status Open/Closes Soon; type Software/Hardware/Any. Reset restores defaults;
Back abandons the menu. Menus expire, consumed callbacks cannot be replayed, and mandatory unknown
fields cannot appear as confirmed matches. The other five category flows retain immediate execution.
1. **Category Research & Ephemeral Filter/Source Flow:**
   - User selects a category from the Telegram category menu (`categories.py`, `category_menu.py`), optionally toggles ephemeral request filters (`filters.py`, `filter_menu.py`) or supplies an ephemeral custom URL for this run (`sources.py`), and initiates research (`research.py`).
2. **Progress Update & Async Execution Flow:**
   - `research.py` acquires an in-memory slot via `InMemoryTaskManager` and `RateLimiter`, displays an initial status message (e.g., querying sources / verifying registration openness), updates progress safely without flooding Telegram rate limits, and invokes `OS-005` `ResearchService` + `OpportunityService`.
3. **Structured Paginated Result Flow:**
   - `response_formatter.py` (`app/platforms/telegram/formatters/response_formatter.py`) formats verified opportunities into Telegram-safe messages (`<= 4096` chars) showing title, category, registration deadline, participation mode, fee, prize pool, PPO/internship info, eligibility, location, explicit `Unknown` for missing fields, and clickable official source links.
   - `pagination.py` (`app/platforms/telegram/keyboards/pagination.py`) renders Previous/Next inline buttons backed strictly by transient in-memory request state (no database/Redis storage), handling expired/cleared page states gracefully.
4. **Error, Cancellation & Cleanup Flow:**
   - If the run is cancelled, timed out, rate-limited, or yields zero verified-open opportunities, the user receives a clear, honest message; `app/runtime/cleanup.py` immediately releases in-memory buffers, custom URLs, pagination state, and any temporary browser files.

## 5. Testable Acceptance Criteria
Every scope item maps directly to `PROJECT_MEMORY.md` §3 modules:
- **AC-006-1 (Category-Based Research Buttons):** `app/platforms/telegram/keyboards/category_menu.py`, `app/platforms/telegram/handlers/categories.py`, `app/platforms/telegram/handlers/filters.py`, `app/platforms/telegram/keyboards/filter_menu.py`, `app/platforms/telegram/handlers/sources.py`, and `app/platforms/telegram/handlers/research.py` wire category selection, optional ephemeral filters, and optional ephemeral custom URL input into `OS-005` research execution.
- **AC-006-2 (Research Progress Updates):** `app/platforms/telegram/handlers/research.py` sends non-persistent milestone progress updates (e.g., started, fetching sources, verifying freshness) by editing a status message gracefully while respecting Telegram message/edit limits.
- **AC-006-3 (Structured Opportunity Result Messages):** `app/platforms/telegram/formatters/response_formatter.py` and `app/platforms/common/response_models.py` render structured, readable Telegram messages conforming to Telegram message length limits (`<= 4096` characters) with proper escaping so HTML/Markdown special characters in scraped titles never break Telegram API delivery.
- **AC-006-4 (In-Memory Pagination):** `app/platforms/telegram/keyboards/pagination.py` and `app/platforms/telegram/handlers/research.py` support multi-page browsing of a single run's verified results via inline keyboard callbacks using volatile in-memory state only (with bounded TTL/LRU eviction so RAM never leaks), returning a polite re-run prompt if ephemeral pagination state has expired/cleaned up.
- **AC-006-5 (Official Source Links):** Formatted opportunity cards always include the verified official source URL (`official_source_url`) without link fabrication.
- **AC-006-6 (`Unknown`-Field Handling):** Formatter explicitly renders `"Unknown"` for any unverified/missing fields (deadline, fee, prize, eligibility, PPO/internship, mode, location) rather than omitting ambiguously or assuming defaults.
- **AC-006-7 (Error & Empty-Result Responses):** Handles rate limits, concurrency saturation, missing AI/browser configuration, source timeouts, and zero verified-open results with clear, non-technical Telegram messages that never expose stack traces, API keys, bot tokens, or internal paths.
- **AC-006-8 (Concurrent User Request Isolation):** Concurrent research runs from multiple Telegram users maintain completely separate `RequestContext`s, custom URLs, filter choices, progress messages, and pagination buffers with zero cross-user data leakage.
- **AC-006-9 (Temporary Execution Cleanup):** Completion, cancellation, or failure of any Telegram research job invokes `app/runtime/cleanup.py` immediately for the request context (clearing raw HTML, intermediate candidates, custom URLs, and temporary browser files) while keeping zero persistent user/research data.

## 6. Architecture Requirements
- Uses `app/platforms/common/` interfaces and `app/services/` (`ResearchService`, `OpportunityService`, `SourceService`) rather than embedding scraping or AI logic inside Telegram handlers.
- Strictly zero-DB / zero-Redis: pagination cache and progress state live exclusively in volatile process memory with bounded retention/cleanup.
- Public multi-user (`BOT_ACCESS_MODE=public`), no allowlist.

## 7. Privacy and Security Requirements
- Adheres to all **Ten No-Persistence Rules**: zero saved opportunities, zero search history, zero custom URL persistence, zero user profile storage, zero message/query logging.
- Escapes/sanitizes untrusted scraped text before formatting Telegram messages (`parse_mode="HTML"` or `"MarkdownV2"` safe escaping) to prevent markup injection or Telegram `BadRequest` failures.
- Pagination callback verification ensures User B cannot trigger or view User A's ephemeral pagination pages even if callback IDs are guessed.

## 8. Error Handling
- Telegram `TelegramBadRequest` (e.g., "message is not modified", message too long) and `TelegramRetryAfter` during progress updates are caught cleanly without failing the underlying research job.
- When `OS-003` AI or `OS-004` browsers are unavailable (e.g., missing credentials or unverified Obscura + missing Playwright), user receives an honest availability notice rather than fabricated opportunities.

## 9. Testing Requirements
- Unit and end-to-end integration tests (using mocked `aiogram` transport, mocked `OS-004` browser fetchers, and mocked `OS-003` Gemma 4 responses):
  - Category button -> research execution -> progress updates -> formatted paginated results end-to-end flow.
  - Special character escaping and `<= 4096` character boundary enforcement in `response_formatter.py`.
  - Explicit `"Unknown"` rendering for missing fields and official source link presence.
  - Pagination Next/Prev navigation, cross-user callback isolation, and expired-page handling.
  - Concurrent User A (with custom URL + filters) and User B runs proving zero cross-contamination and full `cleanup.py` execution after completion/cancellation/failure.

## 10. Out-of-Scope Items
- Discord slash commands, embeds, or interactions (`app/platforms/discord/` stays placeholder only).
- Persistent "Saved Opportunities", bookmarking, or cross-session user preference storage.
- Scheduled background opportunity alerts or subscription notifications.
- Web dashboard or AWS deployment scripts.
- Paid APIs or local LLM deployment.
