---
id: OS-016
title: Live Hackathon Research Reliability, Callback Responsiveness & Cancellation
status: completed
dependencies:
  - OS-015
priority: critical
phase: live_reliability_callback_cancellation
---

# OS-016: Live Hackathon Research Reliability, Callback Responsiveness & Cancellation

## 1. Context & Problem Statement

Live Telegram testing on December 2, 2026 after OS-015 revealed four critical production failures:
1. **Live Extraction Failures (12/13 failed, 0 verified):** `PageFetcher` launched a separate Playwright Chromium instance per source even for `PUBLIC_HTML` / `OFFICIAL_API` sources (`devfolio`, `hackindia`, `devpost`, etc.) and waited up to 30s/5s `networkidle`, blowing past the 15s per-source timeout.
2. **Inaccurate Source Telemetry:** `ResearchOrchestrator` incremented `sources_succeeded` whenever `_research_single_source` returned `[]` without throwing, counting handled HTTP 403/empty responses as succeeded.
3. **Slow Telegram Callback (48.44s):** `handle_trigger_research` awaited the full `execute_research()` call inline instead of spawning a tracked background task in `InMemoryTaskManager` and returning promptly.
4. **Post-Shutdown Gemini Requests:** Gemini HTTP requests completed after `ApplicationRuntime.stop()` reported shutdown complete because `handle_trigger_research` was untracked, `ResearchOrchestrator` did not cancel/await `source_tasks` on outer cancellation, `GoogleGemmaProvider` used non-cancellable `asyncio.to_thread` on Windows, and `genai.Client` used default SDK retries without bounded `HttpOptions`.

## 2. Requirements & Design

- **Efficient Fetching & Shared Browser (`app/research/fetchers/__init__.py`, `app/research/browser/playwright_client.py`):**
  - Route `PUBLIC_HTML` / `OFFICIAL_API` sources through fast lightweight HTTP first with Playwright fallback only when HTTP fails or returns an empty/SPA shell.
  - Share a single Chromium browser instance across fetches on `PlaywrightClient` with per-page `new_context()` and bounded timeouts, plus explicit `close()` teardown.
- **Granular Source Diagnostics (`app/platforms/common/response_models.py`, `app/research/orchestrator.py`):**
  - Record `SourceOutcome` (`FETCHED_WITH_CONTENT`, `FETCHED_EMPTY`, `EXTRACTED_WITH_RESULTS`, `EXTRACTED_WITHOUT_RESULTS`, `VERIFIED_WITH_RESULTS`, `BLOCKED_403`, `TIMEOUT`, `FAILED`) and `SourceDiagnostic` per source.
  - Distinguish `sources_selected`, `sources_fetched_with_content`, `sources_blocked_or_timed_out`, `sources_extracted`, `opportunities_extracted`, and `opportunities_verified`.
- **Responsive Telegram Callback (`app/platforms/telegram/handlers/research.py`):**
  - Acknowledge callback promptly, enforce per-user/chat duplicate job prevention (`_ACTIVE_USER_JOBS`), and spawn research in `InMemoryTaskManager` when available so the callback returns in milliseconds while progress and final results are delivered asynchronously.
- **Cancellation & Clean Shutdown (`app/ai/providers/google_gemma.py`, `app/ai/client.py`, `app/research/orchestrator.py`, `app/runtime/in_memory_task_manager.py`, `app/main.py`):**
  - Configure `HttpOptions(timeout=..., retry_options=HttpRetryOptions(attempts=1))` on `genai.Client`.
  - Prefer cancellable `client.aio.models.generate_content` whenever available (including Windows) and propagate `asyncio.CancelledError` without retries.
  - Cancel and await all `source_tasks` on outer cancellation; close AI and browser resources in `ApplicationRuntime.stop()` only after `task_manager.cancel_all()` completes.
