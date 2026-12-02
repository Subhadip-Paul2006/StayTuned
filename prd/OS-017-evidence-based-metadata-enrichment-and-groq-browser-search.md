---
id: OS-017
title: Evidence-Based Opportunity Metadata Enrichment + Groq Browser Search
status: completed
dependencies:
  - OS-016
priority: high
phase: evidence_based_metadata_enrichment
---

# OS-017: Evidence-Based Opportunity Metadata Enrichment + Groq Browser Search

## 1. Context & Problem Statement

After OS-016 stabilized live hackathon discovery and callback responsiveness, live Devfolio cards still exhibited sparse metadata on listing pages (`location`: 17.9%, `prize_pool`: 0.0%, `participation_fee`: 0.0%), causing many cards to display `Unknown` for key fields that were actually present on official event detail pages (e.g., `ABHYUDAYA 2026`, `Hack For Tomorrow 2026`, `promptwaves`), or conflating undisclosed fields with unverified/blocked sources.

## 2. Requirements & Design

- **Field-Level Provenance & Verification States (`app/opportunities/enums.py`, `app/opportunities/schemas.py`, `app/ai/schemas/opportunity_output.py`, `app/platforms/common/response_models.py`):**
  - Introduce `FieldVerificationStatus`: `VERIFIED_VALUE`, `NOT_DISCLOSED`, `NOT_FOUND`, `CONFLICTING_EVIDENCE`, `SOURCE_BLOCKED`.
  - Introduce `FieldEvidence` (`value`, `source_url`, `evidence_excerpt`, `retrieved_at`, `extraction_method`, `status`, `confidence`).
  - Support conflict detection (`merge_field_evidence`) across multiple official sources without silent overwrites.
- **Deterministic Official Detail-Page Extraction (`app/research/extractors/detail_page.py`, `app/research/extractors/adapters.py`):**
  - Extract structured `__NEXT_DATA__` fields, Schema.org JSON-LD, FAQs, and explicit plain-text aliases (`Happening:`, `Venue:`, `Where:`, `Available in Prizes:`, `Registration costs? Nada.`, etc.) while never inferring physical location from an organizer's institution name.
  - Mark checked-but-absent fields on successfully fetched official pages as `NOT_DISCLOSED`.
- **Optional Bounded Groq Integration (`app/ai/providers/groq.py`, `app/config/settings.py`, `.env.example`):**
  - Implement `GroqProvider` with two separate operations:
    - **Operation A (`browser_search`):** `tools=[{"type": "browser_search"}]` without `response_format` for web discovery.
    - **Operation B (`extract_structured_metadata`):** `response_format={"type": "json_schema", "json_schema": ...}` without `tools` for strict structured JSON extraction.
  - Bound per-job usage (`groq_max_enrichment_items_per_job=5`, `groq_max_browser_search_calls_per_job=2`), protect with a dedicated `AICircuitBreaker`, propagate `asyncio.CancelledError`, and validate all Groq-extracted values through `EvidenceValidator` against discovery text so hallucinations are stripped.
  - Preserve `SOURCE_BLOCKED` on HTTP 403 pages unless Groq proves it accessed the blocked URL.
- **Post-Deduplication Enrichment Pipeline & Formatter (`app/research/enrichment.py`, `app/research/orchestrator.py`, `app/platforms/telegram/formatters/response_formatter.py`):**
  - Run `MetadataEnricher` post-deduplication within remaining job budget, never dropping or failing deterministic results if Groq is unconfigured, rate-limited (`429`), or unavailable.
  - Update Telegram formatter to render `Not disclosed` for `NOT_DISCLOSED`, `Not verified` for `SOURCE_BLOCKED` / `NOT_FOUND`, surface `CONFLICTING_EVIDENCE`, and hide `PPO/Internship` on non-internship cards when `Unknown`.
