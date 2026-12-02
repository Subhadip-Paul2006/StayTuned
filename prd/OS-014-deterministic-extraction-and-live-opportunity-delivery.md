---
id: OS-014
title: Deterministic Source Extraction & First Successful Live Opportunity Delivery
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
  - OS-010
  - OS-011
  - OS-012
  - OS-013
priority: critical
phase: deterministic_extraction_and_live_delivery
---

# OS-014: Deterministic Source Extraction & First Successful Live Opportunity Delivery

## 1. Context & Problem Statement

OS-013 validated the Windows host, Playwright Chromium execution, Telegram Bot API identity (`@Timepazz_Bot`), and 43 automatically fetchable sources (`29` `ACCESSIBLE_AND_EXTRACTABLE`). However, live end-to-end opportunity delivery was **BLOCKED** because `ResearchOrchestrator` relied solely on Google Gemma 4 (`gemma-4-26b-a4b-it`), which returned upstream `503 UNAVAILABLE` under high demand.

OS-014 establishes the first successful end-to-end live opportunity discovery journey by introducing a **deterministic, evidence-based extraction layer** that operates independently of Gemma API availability while preserving Gemma 4 for optional enrichment and generic unstructured pages.

---

## 2. Evidence-Based Source Selection (From OS-013 Matrix)

Based on `docs/source-health/OS-013-SOURCE-HEALTH-MATRIX.md` and live DOM/payload inspection, 5 high-signal sources are selected:

1. **`devfolio`** (`https://devfolio.co/hackathons`, `hackathons`, `PUBLIC_HTML` / Next.js `__NEXT_DATA__`):
   - Embeds structured JSON in `<script id="__NEXT_DATA__">` (`dehydratedState.queries[0].state.data`) with explicit `open_hackathons`, `upcoming_hackathons`, `featured_hackathons`, and `past_hackathons`, including `slug`, `name`, `starts_at`, `ends_at`, `is_online`, `timezone`, and `settings.reg_starts_at` / `settings.reg_ends_at`.
2. **`hackindia`** (`https://hackindia.org/`, `hackathons`, `PUBLIC_HTML`):
   - Exposes semantic hackathon cards with official event URLs (`/2026/...`, `/2027/...`), status badges (`Live now`, `Registration open`), mode (`Virtual`), and date ranges.
3. **`unstop`** (`https://unstop.com/hackathons`, `hackathons`, `PLAYWRIGHT_PUBLIC`):
   - Exposes structured listing cards (`/hackathons/...`) after SPA hydration with title, organiser, team size, participation fee, mode/location, prize pool, PPO indicators, and remaining days.
4. **`hack2skill`** (`https://hack2skill.com/`, `hackathons`, `PLAYWRIGHT_PUBLIC`):
   - Exposes event cards (`/event/...`) after SPA hydration with title, fee (`FREE`), mode (`VIRTUAL` / `HYBRID` / `IN_PERSON`), explicit registration end date (`Registration Ends on ...`), and explicit CTA (`Register Now` vs `Registration closed`).
5. **`ukri_innovate_uk`** (`https://apply-for-innovation-funding.service.gov.uk/competition/search`, `grants`, `PUBLIC_HTML`, `OFFICIAL_GOVERNMENT`):
   - Official UK government funding portal exposing structured `<li>` competition records with `/competition/.../overview/...` URLs, eligibility, grant value, status (`Open now`), `Opened:`, and `Closes:` dates.

All 5 sources are public, unauthenticated (`auth_required: false`), and `allowed_public`.

---

## 3. Functional & Architectural Requirements

### 3.1 Reusable Deterministic Extraction Interface
- Define a `DeterministicExtractor` protocol in `app/research/extractors/` operating on `(SourceConfig, FetchedPage) -> List[ExtractedOpportunity]`.
- Extend `FetchedPage` with an in-memory-only `raw_html: str = ""` field (cleared immediately with `RequestContext`, zero persistence).
- Provide:
  - `SchemaOrgEventExtractor`: Generic JSON-LD (`application/ld+json`) `Event` extractor.
  - Source-specific deterministic adapters: `DevfolioExtractor`, `HackIndiaExtractor`, `UnstopExtractor`, `Hack2SkillExtractor`, `UKRIInnovateUKExtractor`.
  - `DeterministicExtractorRegistry`: Coordinates source-specific adapters and generic JSON-LD extraction.

### 3.2 Evidence & Freshness Discipline
- Extract only fields directly supported by page evidence (`title`, `description`, `official_source_url`, `category`, `opportunity_subtype`, `registration_start_date`, `registration_deadline`, `event_date`, `timezone_info`, `eligibility`, `geography`, `participation_mode`, `team_size_restrictions`, `participation_fee`, `prize_pool`, `grant_amount`, `ppo_or_internship`, `evidence_snippet`).
- Missing fields MUST remain `"Unknown"`.
- Resolve relative URLs against page/source base URL and validate every URL with `is_safe_url()` (SSRF protection) and sunset-domain checks.
- All deterministically extracted items MUST pass `EvidenceValidator.validate_all()` and `FreshnessChecker.evaluate_opportunity()`.
- Never infer `OPEN` without explicit current open CTA or future registration deadline; closed/past listings must be classified `EXPIRED`/`CLOSED`.

### 3.3 Gemma 4 Resilience
- Preserve configured model `gemma-4-26b-a4b-it`; never silently switch models.
- When deterministic extraction yields grounded candidates:
  - If Gemma is healthy and circuit breaker is closed, Gemma may enrich candidates.
  - If Gemma returns `503 UNAVAILABLE`, times out, or the circuit breaker is open, **deliver the grounded deterministic candidates** and attach a diagnostic warning noting AI enrichment was unavailable.
- When deterministic extraction yields no candidates, fall back to `AIClient.extract_and_validate()` as before.
- Preserve partial results when individual sources fail.

### 3.4 Architectural & Privacy Invariants
- Zero persistent storage (no SQL, NoSQL, Turso, SQLite, Redis, or saved HTML snapshots).
- Preserve public multi-user access, per-user rate limiting, and `RequestContext` isolation.
- Do not implement Discord, deploy to AWS, or enable Obscura without its independent POC.

---

## 4. Completion & Acceptance Criteria
1. Deterministic extraction interface and adapters implemented for JSON-LD and all 5 selected sources (`devfolio`, `hackindia`, `unstop`, `hack2skill`, `ukri_innovate_uk`).
2. `ResearchOrchestrator` integrates deterministic extraction with `EvidenceValidator`, `OpportunityDeduplicator`, `FreshnessChecker`, `FilterEngine`, and Gemma resilience.
3. Fixture-based unit and integration tests cover: successful extraction, missing fields, malformed HTML, relative URLs, duplicates, closed/expired events, unknown deadlines, official URL precedence, Gemma 503 resilience, no fabricated records, SSRF/URL safety, and category/multi-user isolation.
4. Full automated test suite passes with zero failures.
5. Live acceptance run demonstrates at least one genuine, current opportunity extracted deterministically, passing evidence and freshness validation, and formatted through the Telegram response pipeline (even if Gemma returns 503).
6. `docs/loop-engineering/PHASE-10-EXECUTION-REPORT.md`, `README.md`, `PROJECT_MEMORY.md`, and `.loop-engineering-state.json` updated accurately.
