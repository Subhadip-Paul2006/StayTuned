# Phase 14 Execution Report — OS-018 Architecture Stabilisation, Category Reliability & Source Recovery

**Phase:** Phase 14 (`OS-018`)  
**Status:** Completed (`190/190` Automated Tests Passed + Controlled Live Category Verification Across 4 Categories)  
**Date:** December 2, 2026

---

## 1. Phase 1 Architecture Audit Findings

1. **Global Deadline Escape (`63.16s` vs `45s`):** `MetadataEnricher.enrich_opportunities()` ran after `asyncio.wait(source_tasks, timeout=job_deadline)` without an outer `asyncio.wait_for(..., timeout=remaining_for_enrich)`, allowing detail-page fetches and Groq `20s` timeouts to exceed `45s`.
2. **Ideathons (`67 -> 0`) & Startup Opportunities (`10 -> 0`) Rejections:**
   - `UKRIInnovateUKExtractor` hardcoded `category="grants"` even when `ukri_innovate_uk` was queried under `startup_opportunities`, causing `FilterEngine` to reject all 10 records on category mismatch.
   - Multi-category sources (`unstop`, `hack2skill`, `hackindia`) emitted `source.category = "hackathons"` when queried under `ideathons`, causing `FilterEngine` to reject all 67 records on category mismatch.
3. **Title/Location Contamination (`BeachHack`):** Card anchor/title text containing venue/address suffixes (`| Nidhi Cottage Homestay, ... Kerala, India`) was not separated from the event title.

---

## 2. Changes Implemented

- **Global AI Budget & Default-Off Enrichment ([app/ai/budget.py](../../app/ai/budget.py), [app/config/settings.py](../../app/config/settings.py), [.env.example](../../.env.example)):** Added volatile `GlobalAIBudget` (`attempted`, `successful`, `failed`, `cancelled`, `skipped`), `ai_enrichment_enabled=False`, `gemini_enrichment_enabled=False`, `groq_enrichment_enabled=False`, `ai_max_requests_per_job=0`, `ai_max_requests_per_process=3`, and `research_host_concurrency=2`.
- **Tavily SearchProvider ([app/research/search/](../../app/research/search/__init__.py)):** Added `SearchProvider` protocol and `TavilySearchProvider` (`https://api.tavily.com/search`) with `build_category_queries()`, SSRF filtering, and Devpost 403 fallback discovery in `ResearchOrchestrator`.
- **Host Concurrency & Error Classification ([app/research/fetchers/__init__.py](../../app/research/fetchers/__init__.py)):** Added per-host `asyncio.Semaphore`, shared `aiohttp.ClientSession` lifecycle, and `classify_fetch_error()` (preserving TLS verification).
- **Category Propagation, Title Parsing & Semantic Extractor ([app/research/extractors/__init__.py](../../app/research/extractors/__init__.py), [app/research/extractors/adapters.py](../../app/research/extractors/adapters.py)):** Propagated `target_category` for multi-category sources, added `_sanitize_title_and_location()`, and added `SemanticListingExtractor` for official government/startup/ideathon portals.
- **Bounded Enrichment & Verification Diagnostics ([app/research/enrichment.py](../../app/research/enrichment.py), [app/research/orchestrator.py](../../app/research/orchestrator.py), [app/platforms/common/response_models.py](../../app/platforms/common/response_models.py)):** Wrapped `enrich_opportunities()` in `asyncio.wait_for(..., timeout=remaining_for_enrich)` and added `VerificationDiagnostics` + `tavily_requests_made` + `ai_budget_snapshot` to `ResearchResponse`.

---

## 3. Verification Results

### A. Automated Test Suite (`[MOCKED]`)
- `python -m pytest tests/unit tests/integration -p no:cacheprovider -v`: **190 passed, 0 failed in `78.13s`** (including 15 new tests in `tests/unit/test_os018_architecture_stabilisation.py`).

### B. Controlled Live Category Acceptance (`[LIVE]`, `.venv\Scripts\python.exe`, Deterministic Mode)
| Category | Status | Duration | Selected | Fetched | Blocked/TO | Parsed | Verified Open | Rejections (`cat / stale / past / ambig`) | Tavily / Gemini / Groq |
|---|---|---:|---:|---:|---:|---:|---:|---|---|
| `hackathons` | `COMPLETED` | `45.27s` | `13` | `9` | `4` | `78` | **`23`** | `0 / 0 / 36 / 19` | `0 / 0 / 0` |
| `ideathons` | `COMPLETED` | `32.99s` | `12` | `11` | `1` | `84` | **`4`** | `42 / 0 / 31 / 48` | `0 / 0 / 0` |
| `startup_opportunities` | `COMPLETED` | `46.25s` | `22` | `17` | `3` | `120` | **`11`** | `0 / 42 / 0 / 67` | `0 / 0 / 0` |
| `grants` | `COMPLETED` | `41.47s` | `19` | `17` | `2` | `123` | **`11`** | `0 / 42 / 0 / 70` | `0 / 0 / 0` |

- Observed real-world errors classified accurately without crashes or SSL bypass: `HTTP 403` (`devpost`, `ethglobal`), `HTTP 404` (`startupworldcup.io/apply`), `ERR_HTTP2_PROTOCOL_ERROR` (`masschallenge.org`), `TLS_CERTIFICATE_ERROR` (`kised.or.kr`), and `NETWORK_TIMEOUT` (`indiascienceandtechnology.gov.in`, `meity_startup_hub`).
- `TAVILY_API_KEY` is unset in `.env`, so Tavily live queries were `0` (mocked tests verified Tavily parsing and Devpost 403 fallback). Interactive Telegram UI remains `NOT TESTED` from CLI.
