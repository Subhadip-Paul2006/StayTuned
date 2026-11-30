---
id: OS-005
title: Opportunity Discovery, Verification and Filtering
status: completed
dependencies:
  - OS-001
  - OS-003
  - OS-004
priority: high
phase: mvp
---

# OS-005: Opportunity Discovery, Verification and Filtering

## 1. Unique ID & Title
- **ID:** `OS-005`
- **Title:** Opportunity Discovery, Verification and Filtering

## 2. Dependencies
- **Upstream Dependencies:** `["OS-001", "OS-003", "OS-004"]`
- **Downstream Dependents:** `["OS-006"]`

## 3. Goals
Implement the stateless domain core that loads the static public source catalog (`default_sources.yaml`) plus optional single-request ephemeral custom URLs, discovers opportunities across all target categories, extracts structured opportunity details via `OS-003` (Gemma 4), verifies real-time registration openness via strict evidence-based freshness rules (excluding expired events and never inventing dates/status), deduplicates within the current run only, and applies ephemeral user-configured filters.

## 4. User Flows
1. **Category Discovery & Ephemeral Custom URL Flow:**
   - Platform layer (`OS-006`) submits a `ResearchRequest` containing target categories, optional ephemeral filters, and optional ephemeral custom URLs inside a `RequestContext`.
   - `SourceService` (`app/services/source_service.py`) / `SourceManager` (`app/sources/manager.py`) / `SourceRegistry` (`app/sources/registry.py`) loads enabled sources from `app/sources/default_sources.yaml` matching requested categories and merges any validated ephemeral custom URLs for this single request only.
2. **Orchestration, Extraction & Freshness Verification Flow:**
   - `ResearchService` (`app/services/research_service.py`) invokes `ResearchOrchestrator` (`app/research/orchestrator.py`) and `discovery.py` (`app/research/discovery.py`) to fetch pages via `OS-004`, extract candidate text, and invoke `OS-003` structured extraction (`app/opportunities/schemas.py`, `app/opportunities/enums.py`).
   - `FreshnessChecker` (`app/freshness/checker.py`, `evidence.py`, `status.py`) and `app/research/validators/` evaluate explicit date/registration evidence against current `APP_TIMEZONE` time:
     - Confirmed expired opportunities are excluded from main results.
     - Main results require current evidence that registration is open.
     - Missing deadlines/status remain `Unknown` and are never assumed open.
     - "Newly discovered" applies only within the current execution; "just launched" requires supporting announcement-date evidence.
3. **Intra-Run Deduplication & Filtering Flow:**
   - `OpportunityService` (`app/services/opportunity_service.py`) deduplicates opportunities within the current run (`app/opportunities/deduplication.py`) and filters by user-supplied ephemeral criteria (`app/filters/engine.py`, `app/filters/presets.py`) before returning results to the platform layer.

## 5. Testable Acceptance Criteria
Every scope item maps directly to `PROJECT_MEMORY.md` §3 modules:
- **AC-005-1 (Static Source Catalog & Ephemeral Custom Sources):** `app/sources/registry.py`, `app/sources/manager.py`, and `app/services/source_service.py` load and validate `app/sources/default_sources.yaml` (respecting `enabled`, `category`, `parser_type`, `rate_limit_delay_seconds`), reconcile canonical category keys (`hackathons`, `startup_pitching`, `innovation_challenges`, `startup_opportunities`), and inject user-supplied custom URLs strictly into the current `RequestContext` without modifying `default_sources.yaml` or persisting URLs.
- **AC-005-2 (Discovery & Orchestration Across All Target Domains):** `app/research/discovery.py`, `app/research/orchestrator.py`, and `app/services/research_service.py` support discovery across hackathons, startup pitching competitions, innovation challenges/ideathons, and startup/incubation/internship/PPO opportunities, respecting `RESEARCH_MAX_CONCURRENT_SOURCES` and `RESEARCH_MAX_PAGES_PER_SOURCE`.
- **AC-005-3 (Structured Opportunity Schema & Categorization):** `app/opportunities/enums.py` and `app/opportunities/schemas.py` define typed models covering `title`, `category`, `participation_mode`, `participation_fee`, `ppo_internship_info`, `eligibility`, `location`, `prize_pool`, `registration_deadline`, `announcement_date`, `official_source_url`, `freshness_status`, `evidence_summary`, and `discovered_in_current_run`, representing any unverified/missing field explicitly as `"Unknown"`.
- **AC-005-4 (Strict Evidence-Based Freshness & Verification):** `app/freshness/status.py`, `app/freshness/evidence.py`, `app/freshness/checker.py`, and `app/research/validators/` enforce all documented freshness rules:
  1. Exclude confirmed expired opportunities (deadline in the past or explicit "registration closed" / "ended" evidence).
  2. Require explicit current evidence of registration being open for main results (e.g., future deadline or explicit open-registration CTA/status evidence).
  3. Never invent deadlines or infer dates not present in source evidence.
  4. Never assume missing/unknown deadline or missing status means registration is open (categorize as `UNKNOWN_STATUS` / excluded from verified-open main results).
  5. Distinguish newly discovered vs. previously known candidates strictly within the current execution run only (zero cross-run history).
  6. Never label an event as "just launched" unless its extracted `announcement_date` supports that claim within a defined recent window.
- **AC-005-5 (Intra-Run Deduplication):** `app/opportunities/deduplication.py` and `app/services/opportunity_service.py` merge/deduplicate repeated candidates across pages/sources within the same research run (by normalized URL, title+date similarity, and optional `OS-003` reasoning when needed) while keeping zero cross-run state.
- **AC-005-6 (Configurable Ephemeral User Filters):** `app/filters/presets.py`, `app/filters/engine.py`, and `app/services/opportunity_service.py` filter in-memory results by category, participation mode (e.g., online/in-person/hybrid), fee (free/paid/`Unknown` inclusion toggle), PPO/internship relevance, location, and eligibility without persisting filter preferences across requests.

## 6. Architecture Requirements
- Decoupled from Telegram/Discord UI via `app/platforms/common/` interfaces and `app/services/`.
- Strictly in-memory execution inside `RequestContext`; zero databases, zero Redis, zero cross-run caching.
- Reuses `OS-001` date/URL/text utilities, `OS-003` AI client/validator, and `OS-004` browser fetchers/parsers.
- Preserves awareness of `default_sources.yaml` baseline (Note: Phase 00 observed `startup_opportunities` currently has 0 default entries in `default_sources.yaml`; `SourceService` must handle empty category catalogs gracefully, e.g., when only custom URLs or empty YAML categories are queried).

## 7. Privacy and Security Requirements
- Custom URLs submitted by User A are scoped strictly to User A's `RequestContext` and discarded immediately upon completion (`docs/source_management.md`).
- Zero persistence of discovered opportunities, extracted HTML, or filter selections (`PERSIST_RESEARCH_RESULTS=false`).
- Official source URLs returned in output are validated HTTP(S) URLs only.

## 8. Error Handling
- Empty category results or all-source failures return a structured empty/partial research outcome with per-source error summary codes (e.g., `NO_VERIFIED_OPEN_OPPORTUNITIES`, `SOURCE_UNAVAILABLE`) rather than fabricating listings.
- If `OS-003` AI layer is unavailable (`AI_NOT_CONFIGURED` / `AI_QUOTA_EXCEEDED`), orchestrator surfaces a clear degraded/unavailable error status without crashing or falling back to fake data.
- Invalid filter parameters or malformed custom URLs are rejected cleanly with validation feedback.

## 9. Testing Requirements
- Unit and integration tests under `tests/unit/` and `tests/integration/` (with mocked browser responses and mocked Gemma 4 outputs):
  - YAML catalog loading, category lookup, empty-category handling, and ephemeral custom URL scoping (no disk mutation, no cross-request leakage).
  - Freshness boundary tests: past deadline excluded; explicit "closed" text excluded; missing deadline/status NOT treated as open; future deadline + open evidence included; "just launched" rejected when announcement date is missing or old; intra-run "newly discovered" tracking.
  - Intra-run deduplication across multiple sources (canonical URL + normalized title).
  - Filter engine & presets matching and `Unknown`-field filter behavior.
  - Partial source failure isolation (1 failing source + 1 succeeding source still returns verified results).

## 10. Out-of-Scope Items
- Cross-run deduplication, persistent "seen opportunities" storage, or 7-day retention sweeps.
- Saved bookmarks, user profiles, or persistent filter presets.
- Scheduled background crawls or email/push digests.
- Discord command handlers or AWS deployment automation.
- Hardcoding fake/fallback opportunity listings when live sources or AI are unavailable.
