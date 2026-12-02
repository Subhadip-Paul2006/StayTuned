# OS-020B — Runtime Configuration Correction, Provider Routing Audit & Source Reliability Remediation

**Status:** Implemented & Verified  
**Date:** 2026-12-03

## 1. Root Causes Identified
1. **Legacy `AIClient` Bypassing `ProviderManager`:** `ResearchOrchestrator` and `MetadataEnricher` had paths calling `self.ai.extract_and_validate(...)` directly, invoking `google_genai.models` with `min(5.0, ...)` timeout instead of routing through `ProviderManager` (`AI_PRIMARY_PROVIDER=groq` -> `AI_FALLBACK_PROVIDER=gemini`).
2. **Gemini `< 10s` Deadline (`400 INVALID_ARGUMENT`):** `AI_REQUEST_TIMEOUT_SECONDS=5` / `GEMINI_REQUEST_TIMEOUT_SECONDS=5` was propagated to `google.genai.types.HttpOptions(timeout=5000)`, violating Google GenAI's 10-second minimum deadline, and HTTP 400 lacked an explicit non-retry/non-rotation handler.
3. **MassChallenge False `HTTP 200` on Failed Transport:** `FetchedPage.status_code` defaulted to `200`, and `PlaywrightClient.fetch_page` error returns omitted `status_code=0`, causing failed HTTP/2 or `RemoteDisconnected` navigations to be reported as `Server responded with HTTP 200`.
4. **Stale Startup World Cup URL:** `https://www.startupworldcup.io/apply` returned HTTP `404`, whereas `https://www.startupworldcup.io/` returns HTTP `200`.
5. **Slow Government Portal Blocking:** `https://www.indiascienceandtechnology.gov.in/funding-opportunities-startups` timed out, while `https://nidhi.dst.gov.in/` returned HTTP `200`.

## 2. Implemented Changes
- **`app/config/settings.py` & `.env.example`:** Added `gemini_request_timeout_seconds: int = 12`, updated `ai_request_timeout_seconds` default to `12` and `groq_request_timeout_seconds` default to `5`, validated `gemini_request_timeout_seconds >= 10` in `Settings.validate()`, and added safe runtime clamping (`< 10s -> 12s`) with actionable error logging in `load_settings_from_env()`.
- **`app/ai/providers/google_gemma.py`:** Enforced `< 10s` guard before GenAI client creation, propagated `gemini_request_timeout_seconds` to `types.HttpOptions`, and handled HTTP `400 INVALID_ARGUMENT` as `ProviderErrorCategory.INVALID_REQUEST` without retry or key rotation.
- **`app/ai/manager.py`:** Added secret-free `AI_ROUTING_START`, `AI_ROUTING_END`, `AI_ROUTING_FAIL`, and `AI_SKIPPED_INSUFFICIENT_DEADLINE` diagnostics (enforcing the `< 10s` remaining deadline skip rule for Gemini).
- **`app/research/orchestrator.py` & `app/research/enrichment.py`:** Routed non-injected AI extraction/enrichment through `ProviderManager` (`Groq -> Gemini -> Deterministic`) and restricted `Server responded with HTTP {status_code}` to `status_code >= 400`.
- **`app/research/browser/playwright_client.py` & `app/research/fetchers/__init__.py`:** Set `status_code=0` on all transport/navigation errors, added `HTTP2_PROTOCOL_ERROR`, `REMOTE_DISCONNECTED`, `PLAYWRIGHT_NAVIGATION_ERROR`, `HTTP_200_WITH_CONTENT`, `HTTP_200_EMPTY_CONTENT`, and `HTTP_5XX` classifications, bounded single HTTP/1.1 (`Connection: close`) fallback after Playwright failure, and prevented Playwright fallback after HTTP `404` or `NETWORK_TIMEOUT` on `PUBLIC_HTML` sources.
- **`app/sources/default_sources.yaml`:** Updated `startup_world_cup` URL to `https://www.startupworldcup.io/` and marked `ist_startup_funding` as `health_status: degraded`.

## 3. Verification
- **Automated Suite:** `python -m pytest tests/unit tests/integration -p no:cacheprovider -v` — **235/235 passed** (`0` failed, `0` skipped in `33.29s`), including 11 new tests in `tests/unit/test_os020b_reliability_remediation.py`.
- **Controlled Live Verification:** Verified live Groq primary (`2660` tokens), simulated Groq 503 -> live Gemini `12.0s` timeout fallback (no `400 INVALID_ARGUMENT`), `< 10s` deadline skip (`AI_SKIPPED_INSUFFICIENT_DEADLINE`), MassChallenge `0 False REMOTE_DISCONNECTED`, Startup World Cup `200 True HTTP_200_WITH_CONTENT`, NIDHI `200 True HTTP_200_WITH_CONTENT`, and IST `0 False NETWORK_TIMEOUT`.
