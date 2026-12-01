---
id: OS-010
title: Telegram Callback Reliability & Clean Shutdown Fix
status: completed
dependencies:
  - OS-001
  - OS-002
  - OS-003
  - OS-004
  - OS-005
  - OS-006
  - OS-007
  - OS-008
  - OS-009
priority: critical
phase: callback_reliability_and_shutdown
---

# OS-010: Telegram Callback Reliability & Clean Shutdown Fix

## 1. Unique ID & Title
- **ID:** `OS-010`
- **Title:** Telegram Callback Reliability & Clean Shutdown Fix

## 2. Dependencies
- **Upstream Dependencies:** `["OS-001", "OS-002", "OS-003", "OS-004", "OS-005", "OS-006", "OS-007", "OS-008", "OS-009"]`
- **Downstream Dependents:** `[]`

## 3. Goals
Resolve critical live acceptance defects discovered during manual Telegram testing:
1. **Callback Interception Resolution:** Fix the issue where clicking inline keyboard buttons resulted in "⚠️ Action expired or unavailable." The root cause was that `fallback_callback` was registered directly on the root `Dispatcher` rather than on a dedicated sub-router included after all functional routers. In aiogram 3, root dispatcher handlers always evaluate before sub-routers, causing all valid button clicks to be intercepted by the fallback handler.
2. **Dedicated Fallback Sub-Router:** Encapsulate the fallback handler in a dedicated `Router(name="fallback")` included as the very last router in the dispatcher pipeline. Valid functional routers (`start`, `menu`, `filters`, `sources`, `research`, `categories`) evaluate first in priority order; only genuinely unhandled or expired callbacks reach the fallback.
3. **Structured Callback Diagnostics:** Implement `CallbackDiagnosticsMiddleware` to record the callback action ID, target handler name, outcome status, and execution duration in milliseconds without leaking sensitive data or tokens.
4. **Prompt Callback Acknowledgement:** Ensure all callback queries are answered promptly, preventing Telegram UI button loading spinners from hanging.
5. **Clean Windows / Python 3.13 Shutdown:** Catch `KeyboardInterrupt` and `CancelledError` in `app/main.py` and `scripts/run_bot.py` so that pressing Ctrl+C gracefully stops polling, cancels active tasks, closes bot HTTP sessions, and exits cleanly with code 0 without displaying a Python traceback.

## 4. Acceptance Criteria
- **AC-010-1 (Fallback Router Isolation):** `fallback_callback` is registered on a dedicated fallback sub-router included last; valid keyboard callbacks (`menu:categories`, `menu:research_all`, `cat:*`, `filter:*`, `page:*`) are never intercepted.
- **AC-010-2 (Callback Routing Correctness):** Every inline keyboard button maps directly to its intended functional handler and executes successfully.
- **AC-010-3 (Structured Diagnostics Middleware):** `CallbackDiagnosticsMiddleware` logs `CALLBACK_DIAGNOSTIC` entries with action, handler, outcome, and duration.
- **AC-010-4 (Ctrl+C Graceful Termination):** Stopping the application with Ctrl+C performs complete runtime cleanup and terminates cleanly with exit code 0 and zero traceback.
- **AC-010-5 (Automated Test Suite):** Comprehensive regression tests verify callback routing, fallback handling, and clean shutdown. All tests pass cleanly.

## 5. Out-of-Scope Items
- Adding persistent databases or Redis.
- Modifying underlying research scraping parsers.
- Deploying to AWS.
