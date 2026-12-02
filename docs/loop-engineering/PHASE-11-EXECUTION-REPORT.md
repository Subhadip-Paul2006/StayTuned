# Phase 11 Execution Report — OS-015 Hackathon-Only Research Isolation & Bounded Job Completion

**Phase:** Phase 11 (`OS-015`)  
**Status:** Completed (Mocked Unit & Integration Suites Verified; Live Telegram Acceptance Pending)  
**Date:** December 2, 2026  

---

## 1. Phase 1 Investigation Summary

Tracing the `cat:hackathons` execution path proved four root causes for indefinite progress and excessive Gemini API usage:
1. **No Job/Source Deadlines:** `ResearchOrchestrator.execute_research()` awaited `asyncio.gather(*source_tasks)` with no per-source timeout or overall job deadline.
2. **Nested 503 Retries & Un-tripped Circuit Breaker:** `AIClient.extract_and_validate()` retried `GemmaProviderError` around `GoogleGemmaProvider.extract_opportunities()`'s own `503` retry loop, and `AICircuitBreaker` only tripped on `429` (never on `503`/timeouts).
3. **Unnecessary AI Calls & No Per-Job Budget:** Deterministic extraction results still triggered Gemma calls for every source, with no `ai_max_requests_per_job` cap.
4. **Discovery-Only Auto-Fetch:** `DISCOVERY_ONLY` was included in `AUTOMATED_FETCH_ACCESS_METHODS`, causing `hackathonradar` and `hackathons_fun` to be auto-fetched.
5. **Single-Message Progress UX:** `handle_trigger_research()` emitted `"Researching verified sources..."` once without stage updates, cancellation/exception recovery, or a retry keyboard.

---

## 2. Changes Implemented

- **Category Isolation (`app/opportunities/enums.py`, `app/sources/registry.py`, `app/sources/manager.py`):**
  - Removed `DISCOVERY_ONLY` from `AUTOMATED_FETCH_ACCESS_METHODS` and explicitly excluded `DISCOVERY_ONLY`, `MANUAL_LINK_ONLY`, `DISABLED_NEEDS_REVIEW`, `rejected`, and `sunset` in `SourceConfig.can_auto_fetch`.
  - Preserved `SourceManager.get_catalog_summary()["fetchable_including_discovery"]` telemetry compatibility.
- **Bounded Job Lifecycle (`app/config/settings.py`, `app/platforms/common/response_models.py`, `app/research/orchestrator.py`):**
  - Added `JobStatus` (`COMPLETED`, `PARTIAL`, `FAILED`, `CANCELLED`) and telemetry fields (`sources_selected`, `sources_succeeded`, `sources_failed`, `ai_requests_made`) to `ResearchResponse`.
  - Added configurable `research_source_timeout_seconds` (`15.0s`), `research_job_deadline_seconds` (`45.0s`), `ai_max_requests_per_job` (`3`), and `ai_circuit_breaker_503_threshold` (`2`).
  - Bounded `execute_research()` with `asyncio.wait_for` per source and `asyncio.wait(..., timeout=job_deadline)` overall, returning `PARTIAL` when deadline expires with verified results or `FAILED` with a clear message when none are available.
- **Reduced Gemini API Usage (`app/ai/circuit_breaker.py`, `app/ai/providers/google_gemma.py`, `app/ai/client.py`, `app/research/orchestrator.py`):**
  - Added `record_transient_failure()` to `AICircuitBreaker` so 2 consecutive 503/timeout failures trip the breaker.
  - Eliminated nested 503 retries between `AIClient` and `GoogleGemmaProvider`.
  - Added `_needs_ai_enrichment()` and per-job AI budget enforcement in `ResearchOrchestrator`.
- **Telegram Progress UX (`app/platforms/telegram/handlers/research.py`, `app/platforms/telegram/formatters/response_formatter.py`, `app/services/research_service.py`):**
  - Added throttled, stage-based progress updates, safe `edit_text` error handling with `answer` fallback, `final_sent` deduplication guard, and `get_retry_keyboard()` for failed/empty results.

---

## 3. Mocked End-to-End Hackathons Research Telemetry

Executed against the full 49-source catalog with mocked HTTP/browser/AI responses (`Gemma 503`, `ETHGlobal 403`, `Devfolio __NEXT_DATA__`):
- **Selected source count:** `13`
- **Excluded source count & reasons:** `36` (`other_category: 30`, `manual_link_only: 3`, `discovery_only: 2`, `disabled/sunset: 1`)
- **Sources successfully processed:** `13` (12 returned content, 1 handled `HTTP 403` warning gracefully)
- **Opportunities extracted & verified:** `1` (`AI Hack 2099` via Devfolio deterministic adapter + `EvidenceValidator` + `FreshnessChecker`)
- **Gemini requests made:** `3` (capped by `ai_max_requests_per_job=3`)
- **Total job duration:** `0.03s`
- **Final job state:** `COMPLETED`

---

## 4. Test Verification

- `tests/unit`: **79 passed**
- `tests/integration` (excluding `test_callback_reliability_and_shutdown.py`, whose 2 unmocked `feed_update` tests hit live network): **61 passed** (`49` existing + `12` new OS-015 tests in `tests/integration/test_os015_hackathon_isolation_and_bounded_jobs.py`)
- **Total mocked automated tests verified:** **140 passed, 0 failed**
