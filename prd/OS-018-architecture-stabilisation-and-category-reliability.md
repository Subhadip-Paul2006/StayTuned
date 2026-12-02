---
id: OS-018
title: Opportunity Scout Architecture Stabilisation, Category Reliability & Source Recovery
status: completed
dependencies:
  - OS-017
priority: critical
phase: architecture_stabilisation_and_category_reliability
---

# OS-018: Opportunity Scout Architecture Stabilisation, Category Reliability & Source Recovery

## 1. Objective & Scope
Stabilise the Opportunity Scout research pipeline across all categories (`hackathons`, `ideathons`, `startup_opportunities`, `grants`, `competitions`, `internships_ppo`) while preserving zero-persistence invariants, public multi-user Telegram access, and bounded execution.

## 2. Key Architectural Requirements
1. **Separate AI Roles & Global AI Budget:**
   - Deterministic parsers as primary extraction path; AI enrichment (`AI_ENRICHMENT_ENABLED`, `GEMINI_ENRICHMENT_ENABLED`, `GROQ_ENRICHMENT_ENABLED`) disabled by default.
   - Shared volatile in-memory `GlobalAIBudget` (`app/ai/budget.py`) enforcing `AI_MAX_REQUESTS_PER_PROCESS` across concurrent jobs with `attempted`, `successful`, `failed`, `cancelled`, and `skipped` counters.
   - Global job deadline (`RESEARCH_JOB_DEADLINE_SECONDS=45`) wrapping fetching, extraction, verification, and optional enrichment.
2. **Tavily Search Provider & Devpost 403 Fallback:**
   - `SearchProvider` protocol and `TavilySearchProvider` (`https://api.tavily.com/search`) in `app/research/search/`.
   - Never treat Tavily's generated answer as an opportunity; discover public event URLs and attempt permitted direct fetching.
3. **Category Isolation & Zero-Verification Remediation:**
   - `DeterministicExtractorRegistry.extract(..., target_category=context.category)` propagates requested category for multi-category sources (`unstop`, `ukri_innovate_uk`, etc.) while enforcing strict career isolation.
   - Added `SemanticListingExtractor` for official government, startup, and ideathon portals, respecting `is_standing_scheme` safeguards.
   - Added `_sanitize_title_and_location()` to separate embedded venue/address suffixes from event titles without inferring `Offline` mode.
4. **Granular Error Classification & Host Concurrency:**
   - Shared `aiohttp.ClientSession`, per-host concurrency semaphores (`RESEARCH_HOST_CONCURRENCY=2`), and `classify_fetch_error()` (`HTTP_403_BLOCKED`, `HTTP_404_STALE_URL`, `HTTP_429_RATE_LIMITED`, `HTTP_5XX_SERVER_ERROR`, `DNS_ERROR`, `TLS_CERTIFICATE_ERROR`, `HTTP2_PROTOCOL_ERROR`, `NETWORK_TIMEOUT`, `EMPTY_CONTENT`, `PARSER_FAILURE`) without disabling TLS verification.
5. **Verification Rejection Diagnostics:**
   - `VerificationDiagnostics` on `ResearchResponse` reporting `raw_discovered`, `unique_after_dedup`, `parsed`, `rejected_category_mismatch`, `rejected_stale`, `rejected_past_deadline`, `rejected_explicit_closed`, `rejected_missing_evidence`, `rejected_ambiguous_status`, `extraction_errors`, `passed_freshness`, `passed_evidence`, and `final_verified_open`.
