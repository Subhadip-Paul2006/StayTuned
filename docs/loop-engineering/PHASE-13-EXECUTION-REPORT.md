# Phase 13 Execution Report — OS-017 Evidence-Based Opportunity Metadata Enrichment & Groq Browser Search

**Phase:** Phase 13 (`OS-017`)  
**Status:** Completed (175/175 Mocked Automated Tests Passed + Live Devfolio Screenshot Examples & Before/After Enrichment Verified)  
**Date:** December 2, 2026

---

## 1. Summary of Changes

1. **Field-Level Provenance & Verification States:**
   - Added `FieldVerificationStatus` (`VERIFIED_VALUE`, `NOT_DISCLOSED`, `NOT_FOUND`, `CONFLICTING_EVIDENCE`, `SOURCE_BLOCKED`) in `app/opportunities/enums.py`.
   - Added `FieldEvidence` (`value`, `source_url`, `evidence_excerpt`, `retrieved_at`, `extraction_method`, `status`, `confidence`) to `Opportunity`, `ExtractedOpportunity`, and `OpportunityItem` (`app/opportunities/schemas.py`, `app/ai/schemas/opportunity_output.py`, `app/platforms/common/response_models.py`).
   - Added `make_field_evidence()` and `merge_field_evidence()` in `app/research/extractors/base.py` to detect conflicting values across multiple official sources without silent overwrites.

2. **Deterministic Official Detail-Page Extraction (`app/research/extractors/detail_page.py`, `app/research/extractors/adapters.py`):**
   - Extracts Devfolio `__NEXT_DATA__`, Schema.org JSON-LD, FAQs, and explicit plain-text aliases (`Happening:`, `Venue:`, `Where:`, `Available in Prizes:`, `Registration costs? Nada.`, etc.).
   - Never infers physical location from an organizer's institution name.
   - Marks checked-but-absent fields on successfully fetched official pages as `NOT_DISCLOSED`.

3. **Optional Bounded Groq Integration (`app/ai/providers/groq.py`, `app/config/settings.py`, `.env.example`):**
   - Implemented `GroqProvider` with strict separation of:
     - **Operation A (`browser_search`):** `tools=[{"type": "browser_search"}]` without `response_format`.
     - **Operation B (`extract_structured_metadata`):** `response_format={"type": "json_schema", "json_schema": ...}` without `tools`.
   - Protected by a dedicated `AICircuitBreaker`, bounded per-job limits (`groq_max_enrichment_items_per_job=5`, `groq_max_browser_search_calls_per_job=2`), and `asyncio.CancelledError` propagation.

4. **Post-Deduplication Enrichment Pipeline & Formatter (`app/research/enrichment.py`, `app/research/orchestrator.py`, `app/platforms/telegram/formatters/response_formatter.py`):**
   - Added `MetadataEnricher` running post-deduplication within remaining job budget; validates Groq-extracted values with `EvidenceValidator` against discovery text to strip hallucinations.
   - Preserves `SOURCE_BLOCKED` on HTTP 403 pages unless Groq proves access.
   - Updated Telegram formatter to render `Not disclosed` (`NOT_DISCLOSED`), `Not verified` (`SOURCE_BLOCKED` / `NOT_FOUND`), conflict markers (`CONFLICTING_EVIDENCE`), and hide `PPO/Internship` on non-internship cards when `Unknown`.

---

## 2. Verification Record

### Mocked Automated Tests (`[MOCKED]`)
- `tests/unit` (including `11` tests in `tests/unit/test_os017_metadata_and_groq.py`): **90 passed**
- `tests/integration` (including `3` tests in `tests/integration/test_os017_enrichment_pipeline.py`): **85 passed**
- **Total Mocked Suite:** **175 passed, 0 failed**

### Controlled Live Verification (`[LIVE]`, `.venv\Scripts\python.exe`)

#### A. Live Screenshot Examples (Official Devfolio Detail Pages)
| Opportunity | URL | HTTP | Mode | Location | Fee | Prize Pool | Evidence |
|---|---|---|---|---|---|---|---|
| **ABHYUDAYA 2026** | `https://abhyudaya.devfolio.co/overview` | `200` | `Offline` | `Challakere Rural, India` | `Free` | `Unknown` | `prize_pool=NOT_DISCLOSED`, others `VERIFIED_VALUE` |
| **Hack For Tomorrow 2026** | `https://hft2026.devfolio.co/overview` | `200` | `Offline` | `Ernakulam, India` | `Free` | `$313` | All `VERIFIED_VALUE` |
| **promptwaves** | `https://promptwaves.devfolio.co/` | `200` | `Online` | `Online` | `Free` | `INR 40,000` | All `VERIFIED_VALUE` |

#### B. Live Devfolio Listing (`28` Opportunities) Before vs. After `MetadataEnricher` (Top 5 Candidates Enriched)
| Field | Before Enrichment | After Enrichment | Delta |
|---|---|---|---|
| `location` | `5 / 28` (`17.9%`) | `9 / 28` (`32.1%`) | `+14.2pp` (`5/5` enriched candidates populated) |
| `prize_pool` | `0 / 28` (`0.0%`) | `4 / 28` (`14.3%`) | `+14.3pp` (`4/5` populated; 1 `NOT_DISCLOSED`) |
| `participation_fee` | `0 / 28` (`0.0%`) | `5 / 28` (`17.9%`) | `+17.9pp` (`5/5` enriched candidates populated) |
| `participation_mode` | `28 / 28` (`100.0%`) | `28 / 28` (`100.0%`) | `0.0pp` (already `100%`) |

- **Groq Live Calls:** `search=1`, `extract=1`; second Groq call hit upstream `429` TPM rate limit (`openai/gpt-oss-20b`), cleanly tripping Groq's `AICircuitBreaker` (`60.0s`) while preserving all deterministic detail-page enrichment results.

---

## 3. Known Limitations

- **Per-job enrichment cap (`groq_max_enrichment_items_per_job=5`):** Only the top 5 opportunities with missing fields are enriched per job to respect job deadlines and Groq TPM limits.
- **Groq TPM (`8000` TPM on `openai/gpt-oss-20b`):** Rapid consecutive `browser_search` + extraction calls can trigger HTTP `429`; the circuit breaker safely degrades to deterministic detail-page extraction.
