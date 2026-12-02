# PROJECT MEMORY — OPPORTUNITY SCOUT

**Canonical Project Memory**  
*Last Updated: Phase 13 — OS-017 Evidence-Based Opportunity Metadata Enrichment + Groq Browser Search*

---

## 1. Project Identity & Scope

- **Project Name:** Opportunity Scout
- **Project Type:** Public, Multi-User, Multi-Platform AI-Powered Research Bot
- **Core Domain:** Discovery, classification, and freshness verification across 48 curated national, international, and government sources covering:
  - National and international hackathons (`hackathons`)
  - Coding competitions, AI/ML/data-science challenges & innovation challenges (`competitions`)
  - Ideathons (`ideathons`)
  - Startup pitching competitions, investor demo days, accelerators, incubators & fellowships (`startup_opportunities`)
  - Indian & international government innovation challenges, grants, seed/prototype/research funding & public procurement (`grants`)
  - Internship, graduate hiring, hiring challenges & Pre-Placement Offer (PPO) opportunities (`internships_ppo`)
- **Primary Interface (Phase 1):** Telegram Bot (public, unauthenticated access).
- **Secondary Interface (Phase 2):** Discord Bot (future integration using shared research core).
- **Hosting Environment:** AWS EC2 (virtual compute for application backend, research workers, and browser automation only).

---

## 2. Confirmed Core Architectural Decisions

### A. Fully Stateless Execution (Zero Persistent Storage)
- **Permanent Deprecation of Databases:** Completely removed SQLite, Turso Cloud (libSQL), and Redis Cloud.
- **No Database of Any Kind:** No SQL, NoSQL, vector, local, or cloud databases are provisioned or allowed.
- **No Redis:** No Redis caching, queues, pub/sub, or storage.
- **Zero Cross-Request Persistence:** The application never persists:
  - Telegram or Discord conversations
  - User messages, queries, or prompts
  - AI conversation history
  - Discovered opportunities or research results
  - Extracted webpage HTML or raw DOM snapshots
  - User preferences, custom filters, or saved opportunities
  - Historical research logs or session states
- **No Retention Policies:** The legacy 7-day (168-hour) retention policy is obsolete because no persistent data storage exists.
- **In-Memory Request Context:** Each research job executes in a temporary, isolated, in-memory `RequestContext`. All extracted content, intermediate data, and browser artifacts are freed immediately upon request completion, cancellation, or failure.

### B. Public Multi-User Access
- **Single Public Telegram Bot:** Configured via Telegram BotFather with a single public username.
- **No User Allowlist:** Deprecated `TELEGRAM_ALLOWED_USER_IDS`. The bot operates with `BOT_ACCESS_MODE=public`.
- **User Isolation:** Every user interacts with the bot independently. In-memory concurrency controls and rate limiting (`IN_MEMORY_RATE_LIMIT_PER_USER_PER_MINUTE`) prevent noisy neighbors without maintaining persistent profiles.
- **Ephemeral State:** No conversational memory is carried across separate user requests.

### C. Dedicated AI Intelligence Layer — Google Gemma 4
- **Model:** Google Gemma 4 26B A4B (`gemma-4-26b-a4b-it`).
- **Provider:** Google Gemini API via Google AI Studio.
- **Hosting:** Fully hosted by Google. No model weights or checkpoints are downloaded or executed on AWS EC2 or local developer machines. AWS communicates with Google APIs strictly via outbound HTTPS.
- **Responsibilities:**
  - Opportunity classification across the five taxonomy families (`HACKATHON`, `COMPETITION`, `STARTUP_OPPORTUNITY`, `GOVERNMENT_OPPORTUNITY`, `CAREER_OPPORTUNITY`) and 34 subtypes
  - Information extraction (registration start/end dates, event dates, timezones, fees, cash prizes, grant amounts, equity/investments, credits/perks, eligibility, geography, team size, PPO/internship offers, participation mode)
  - Structured JSON generation
  - Deduplication reasoning across candidates
  - Evidence-based summarization
- **Strict Verification Boundary:** The AI layer never decides whether registration is currently open. Registration openness (`OPEN` / `VERIFIED_OPEN`, `UPCOMING`, `ROLLING`, `CLOSED`, `EXPIRED`, `UNKNOWN` / `UNKNOWN_STATUS`) is verified strictly by `FreshnessChecker` based on real-time source evidence. Standing government schemes are never presented as active open applications without explicit open call evidence. Missing fields are explicitly categorized as `Unknown` rather than hallucinated.

### D. Research Engine, Policy-Aware Registry & Dual Browser Architecture
- **Stateless Research Core:** Discovers, fetches, extracts, verifies, and formats opportunities on-demand.
- **Primary Browser:** Obscura (`https://github.com/h4ckf0r0day/obscura`), gated on verified POC evidence (`.test-artifacts/obscura/REPORT.md`).
- **Fallback Browser:** Playwright (headless browser automation) + lightweight HTTP fallback.
- **Expanded Static Source Catalog (`app/sources/default_sources.yaml`):** 48 curated national, international, and government sources with structured metadata (`canonical_base_url`, `url`, `geographic_coverage`, `category`, `supported_categories`, `opportunity_subtype`, `priority`, `authority_level`, `access_method`, `auth_required`, `robots_tos_status`, `health_status`, `is_standing_scheme`).
- **Policy-Aware Access Classifications:**
  - `OFFICIAL_API`, `PUBLIC_HTML`, `PLAYWRIGHT_PUBLIC`: Eligible for automated retrieval.
  - `DISCOVERY_ONLY`: Aggregators (`hackathonradar`, `hackathons_fun`) used for discovery but superseded by official organiser authority during deduplication.
  - `MANUAL_LINK_ONLY`: Auth-walled or bot-restricted platforms (`linkedin`, `linkedin_jobs`, `wellfound`) never auto-scraped.
  - `DISABLED_NEEDS_REVIEW` / `SUNSET_OR_EXCLUDED_DOMAINS`: Sunset platforms (`challenge.gov`, sunset 30 March 2026) blocked from active querying.
- **Strict Career Boundary:** Career/internship portals (`naukri`, `linkedin`, `linkedin_jobs`, `internshala`, `aicte_internship`, `niti_aayog_internship`, `wellfound`) are strictly isolated under `internships_ppo` and never mixed into hackathon or startup-pitch results.
- **Ephemeral Custom Sources:** User-submitted custom URLs are processed for that single request only and immediately discarded.

---

## 3. Loop Engineering Implementation Status

- **Phase 00 (Autonomous Project Inspection):** Completed ([docs/loop-engineering/phase-00-inspection.md](docs/loop-engineering/phase-00-inspection.md)).
- **Phase 01 (PRD Discovery & Dependency Queue):** Completed ([docs/loop-engineering/phase-01-discovery.md](docs/loop-engineering/phase-01-discovery.md), `prd/OS-001..OS-006`).
- **Phase 02 (MVP Implementation Loop):** Completed (`OS-001` through `OS-006`, 57/57 unit tests passed, [docs/loop-engineering/EXECUTION_REPORT.md](docs/loop-engineering/EXECUTION_REPORT.md)).
- **Phase 08 (OS-012 Global Source Discovery, Registry Expansion & Opportunity Coverage):** **COMPLETED & VERIFIED (127/127 FULL SUITE TESTS PASSED: 71 UNIT + 56 INTEGRATION)**
  - **PRD Created:** [prd/OS-012-global-opportunity-source-expansion.md](prd/OS-012-global-opportunity-source-expansion.md)
  - **Execution Report:** [docs/loop-engineering/PHASE-08-EXECUTION-REPORT.md](docs/loop-engineering/PHASE-08-EXECUTION-REPORT.md)
  - **Key Deliverables:**
    - `app/sources/default_sources.yaml`: Expanded to 49 discovered sources (48 enabled + 1 sunset `challenge_gov`) across developer-provided, international hackathon, international startup/accelerator, Indian government, international government (US, UK, EU, Singapore, Australia, Canada, Japan, South Korea, UAE), and internship/PPO categories.
    - `app/sources/registry.py`, `app/sources/manager.py`, `app/services/source_service.py`: Rich `SourceConfig` metadata, access-method gating, sunset domain blocking (`challenge.gov`), and strict career-source isolation.
    - `app/opportunities/enums.py` & `app/opportunities/schemas.py`: Common opportunity taxonomy (`OpportunityFamily`, `OpportunitySubtype`), six Telegram category mappings, financial/date fields, and Pydantic v1/v2 compatibility.
    - `app/freshness/checker.py` & `app/freshness/evidence.py`: Support for `OPEN`/`VERIFIED_OPEN`, `UPCOMING`, `ROLLING`, `CLOSED`, `EXPIRED`, `UNKNOWN`/`UNKNOWN_STATUS`, and standing-scheme protection.
    - `app/opportunities/deduplication.py`: Authority-ranked deduplication preferring official organiser URLs over aggregators.
    - `tests/unit/test_sources_registry.py`, `tests/unit/test_evidence_validator.py`, & `tests/integration/test_os012_source_expansion.py`: 17 OS-012 source-expansion tests (`12` unit + `5` integration) and 4 OS-012 validator tests within the full **127 passing tests** (`71` unit + `56` integration, advancing from the earlier 69-test MVP+OS-012 unit baseline).
- **Phase 09 (OS-013 Live Host Validation, Browser Readiness & Source Reliability):** **COMPLETED WITH EXTERNAL PROVIDER BLOCKERS (128/128 AUTOMATED TESTS PASSED)**
  - **PRD & Reports:** [prd/OS-013-live-host-validation-and-source-reliability.md](prd/OS-013-live-host-validation-and-source-reliability.md), [docs/source-health/OS-013-SOURCE-HEALTH-MATRIX.md](docs/source-health/OS-013-SOURCE-HEALTH-MATRIX.md), [docs/loop-engineering/PHASE-09-EXECUTION-REPORT.md](docs/loop-engineering/PHASE-09-EXECUTION-REPORT.md).
  - **Key Outcomes:**
    - Verified Windows `.venv` (Python 3.13.15, Playwright 1.65.2, Chromium `chrome.exe`), fixed `PlaywrightClient` tuple unpacking bug (`parse_html_page`), and fixed `SimpleHTMLParser` `<script>`/`<style>`/`<noscript>`/`<svg>` stripping.
    - Audited all 43 auto-fetchable sources live: `29` `ACCESSIBLE_AND_EXTRACTABLE`, `2` `ACCESSIBLE_BUT_NO_USEFUL_LISTING`, `6` `HTTP_403_BLOCKED`, `4` `TIMEOUT`, `2` `DNS_OR_NETWORK_ERROR`.
    - Verified Telegram `getMe` (`@Timepazz_Bot`, id `9231662901`) and Gemma 4 authentication/503 retry behavior; live end-to-end opportunity extraction blocked by upstream `503 UNAVAILABLE` high demand on `gemma-4-26b-a4b-it`.
    - Fixed `OpportunityDeduplicator` `seen_by_url` re-indexing after authority upgrades (+1 regression test) and eliminated the pre-existing `RuntimeWarning` in `tests/integration/test_callback_reliability_and_shutdown.py`.
- **Phase 10 (OS-014 Deterministic Source Extraction & First Successful Live Opportunity Delivery):** **COMPLETED & VERIFIED (138/138 AUTOMATED TESTS PASSED + LIVE EXTRACTION VERIFIED)**
  - **PRD & Report:** [prd/OS-014-deterministic-extraction-and-live-opportunity-delivery.md](prd/OS-014-deterministic-extraction-and-live-opportunity-delivery.md), [docs/loop-engineering/PHASE-10-EXECUTION-REPORT.md](docs/loop-engineering/PHASE-10-EXECUTION-REPORT.md).
  - **Key Outcomes:**
    - Added `DeterministicExtractor` protocol, `SchemaOrgEventExtractor` (JSON-LD), `DeterministicExtractorRegistry`, and 5 deterministic adapters (`devfolio`, `hackindia`, `unstop`, `hack2skill`, `ukri_innovate_uk`) in `app/research/extractors/`.
- **Phase 11 (OS-015 Hackathon-Only Research Isolation & Bounded Job Completion):** **COMPLETED & VERIFIED (140/140 MOCKED AUTOMATED TESTS PASSED)**
  - **PRD & Report:** [prd/OS-015-hackathon-isolation-and-bounded-job-completion.md](prd/OS-015-hackathon-isolation-and-bounded-job-completion.md), [docs/loop-engineering/PHASE-11-EXECUTION-REPORT.md](docs/loop-engineering/PHASE-11-EXECUTION-REPORT.md).
  - **Key Outcomes:**
    - Excluded `DISCOVERY_ONLY` and `rejected` sources from automated fetching (`can_auto_fetch`); Hackathons research selects strictly 13 active hackathon sources and excludes 36 non-hackathon/discovery/manual/sunset sources.
    - Added configurable per-source timeout (`15.0s`), overall job deadline (`45.0s`), and terminal `JobStatus` states (`COMPLETED`, `PARTIAL`, `FAILED`, `CANCELLED`).
    - Eliminated nested 503 retries, added 503/timeout circuit breaker tripping (`ai_circuit_breaker_503_threshold=2`), and capped per-job Gemini requests (`ai_max_requests_per_job=3`).
    - Replaced indefinite Telegram progress text with throttled stage-based updates and guaranteed final-response replacement with a `Retry` keyboard.
    - Extended `FetchedPage` with in-memory `raw_html` and added Playwright `networkidle` SPA hydration wait + HTTP `>= 400` status handling.
    - Integrated deterministic extraction into `ResearchOrchestrator` with Gemma 4 `503`/circuit-breaker resilience diagnostics while preserving `EvidenceValidator`, `FreshnessChecker`, `OpportunityDeduplicator`, and `FilterEngine`.
    - Verified live deterministic delivery across all 5 sources (`devfolio`, `hackindia`, `unstop`, `hack2skill`, `ukri_innovate_uk`) and end-to-end `ResearchOrchestrator` -> Telegram formatting for `grants` (`10` open) and `hackathons` (`21` open) even during upstream Gemma 4 `503 UNAVAILABLE`.
- **Phase 12 (OS-016 Live Hackathon Research Reliability, Callback Responsiveness & Cancellation):** **COMPLETED & LIVE-VERIFIED (151/151 MOCKED TESTS PASSED + LIVE HACKATHONS VERIFIED)**
  - **PRD & Report:** [prd/OS-016-live-reliability-callback-cancellation.md](prd/OS-016-live-reliability-callback-cancellation.md), [docs/loop-engineering/PHASE-12-EXECUTION-REPORT.md](docs/loop-engineering/PHASE-12-EXECUTION-REPORT.md).
  - **Key Outcomes:**
    - Routed `PUBLIC_HTML`/`OFFICIAL_API` sources through lightweight HTTP first with Playwright fallback and shared a single Chromium browser instance across fetches (`PlaywrightClient`), cutting live `hackathons` duration from `47.25s` to `18.31s`.
    - Added `SourceOutcome` / `SourceDiagnostic` per-source telemetry and prevented HTTP 403/empty pages from being counted as `sources_succeeded`.
    - Bounded AI enrichment timeout (`5s`) so slow/503 Gemini responses never discard already-extracted deterministic results.
    - Made `handle_trigger_research()` return in `1.12ms` using `InMemoryTaskManager` + `_ACTIVE_USER_JOBS` duplicate-press prevention.
    - Configured `genai.Client` with `HttpOptions(timeout=..., retry_options=HttpRetryOptions(attempts=1))`, enabled cancellable `client.aio` on Windows, propagated `CancelledError` through `ResearchOrchestrator.source_tasks`, and closed AI/browser resources in `ApplicationRuntime.stop()` after `task_manager.cancel_all()`.
    - Live `cat:hackathons` verification: `13` selected, `12` fetched (`1` `BLOCKED_403`), `95` extracted, `41` verified (`devfolio`: 19, `unstop`: 18, `hackindia`: 2, `hack2skill`: 2), `3` Gemini requests, `active_tasks=0` after shutdown.
- **Phase 13 (OS-017 Evidence-Based Opportunity Metadata Enrichment + Groq Browser Search):** **COMPLETED & LIVE-VERIFIED (175/175 MOCKED TESTS PASSED + LIVE DEVFOLIO ENRICHMENT VERIFIED)**
  - **PRD & Report:** [prd/OS-017-evidence-based-metadata-enrichment-and-groq-browser-search.md](prd/OS-017-evidence-based-metadata-enrichment-and-groq-browser-search.md), [docs/loop-engineering/PHASE-13-EXECUTION-REPORT.md](docs/loop-engineering/PHASE-13-EXECUTION-REPORT.md).
  - **Key Outcomes:**
    - Added `FieldVerificationStatus` (`VERIFIED_VALUE`, `NOT_DISCLOSED`, `NOT_FOUND`, `CONFLICTING_EVIDENCE`, `SOURCE_BLOCKED`), `FieldEvidence`, and `merge_field_evidence()` conflict detection across `app/opportunities/`, `app/ai/schemas/`, `app/platforms/common/`, and `app/research/extractors/base.py`.
    - Added deterministic official detail-page extractor (`app/research/extractors/detail_page.py`) covering `__NEXT_DATA__`, JSON-LD, FAQs, and explicit text aliases without inferring physical location from organizer names.
    - Added optional bounded `GroqProvider` (`app/ai/providers/groq.py`) with separate Operation A (`browser_search` without `response_format`) and Operation B (`json_schema` without `tools`), `AICircuitBreaker`, and `EvidenceValidator` hallucination stripping in `MetadataEnricher` (`app/research/enrichment.py`).
    - Updated Telegram formatter (`app/platforms/telegram/formatters/response_formatter.py`) to distinguish `Not disclosed` vs `Not verified` vs conflicts and hide `PPO/Internship` on non-internship cards when `Unknown`.
    - Live Devfolio verification: `ABHYUDAYA 2026`, `Hack For Tomorrow 2026`, and `promptwaves` extracted accurately; 28-item Devfolio listing enrichment improved `location` `17.9%` -> `32.1%`, `prize_pool` `0.0%` -> `14.3%`, and `participation_fee` `0.0%` -> `17.9%`.
- **Phase 14 (OS-018 Architecture Stabilisation, Category Reliability & Source Recovery):** **COMPLETED & LIVE-VERIFIED (190/190 AUTOMATED TESTS PASSED + 4 LIVE CATEGORIES VERIFIED)**
  - **PRD & Report:** [prd/OS-018-architecture-stabilisation-and-category-reliability.md](prd/OS-018-architecture-stabilisation-and-category-reliability.md), [docs/loop-engineering/PHASE-14-EXECUTION-REPORT.md](docs/loop-engineering/PHASE-14-EXECUTION-REPORT.md).
  - **Key Outcomes:**
    - Added volatile `GlobalAIBudget` (`app/ai/budget.py`) with `attempted`, `successful`, `failed`, `cancelled`, and `skipped` counters, default-off AI enrichment (`ai_enrichment_enabled=False`, `gemini_enrichment_enabled=False`, `groq_enrichment_enabled=False`), and `asyncio.wait_for(..., timeout=remaining_for_enrich)` bounding `MetadataEnricher` to the overall job deadline.
    - Added `SearchProvider` and `TavilySearchProvider` (`app/research/search/`) with Devpost 403 fallback discovery + permitted direct fetch.
    - Added per-host concurrency (`research_host_concurrency=2`), shared `aiohttp.ClientSession`, and `classify_fetch_error()` (`HTTP_403_BLOCKED`, `HTTP_404_STALE_URL`, `TLS_CERTIFICATE_ERROR`, `HTTP2_PROTOCOL_ERROR`, `NETWORK_TIMEOUT`, etc.) without disabling TLS verification.
    - Propagated `target_category` in `DeterministicExtractorRegistry`, added `SemanticListingExtractor` and `_sanitize_title_and_location()`, and added `VerificationDiagnostics` to `ResearchResponse`.
    - Live deterministic runs verified `23` hackathons, `4` ideathons, `11` startup opportunities, and `11` grants with `0` Gemini/Groq calls.
- **Phase 15 (OS-019 Devfolio Metadata Recovery, Compliant Source Resilience & Opportunity-Type-Aware Formatting):** **COMPLETED & LIVE-VERIFIED (198/198 AUTOMATED TESTS PASSED + LIVE DEVFOLIO & MULTI-CATEGORY VERIFIED)**
  - **PRD & Report:** [prd/OS-019-devfolio-metadata-recovery-and-type-aware-formatting.md](prd/OS-019-devfolio-metadata-recovery-and-type-aware-formatting.md), [docs/loop-engineering/PHASE-15-EXECUTION-REPORT.md](docs/loop-engineering/PHASE-15-EXECUTION-REPORT.md).
  - **Key Outcomes:**
    - Fixed Devfolio `Happening <City>, <Country>` extraction in `detail_page.py` (`ABHYUDAYA 2026` -> `Challakere Rural, India`; `Hack For Tomorrow 2026` -> `Ernakulam, India` / `INR 30,000`).
    - Added `FieldVerificationStatus.NOT_APPLICABLE`, grant/funding DTO fields (`grant_amount`, `eligibility`, `geography`, `application_channel`), and type-aware Telegram formatting (`Funding Available:` instead of `Prize Pool:` and omitting `Mode:` on grants).
    - Reclassified `devpost` and `ethglobal` as `DISCOVERY_ONLY` (`41` auto-fetchable, `4` discovery-only), added `PageFetcher` host-level 403 circuit breaker (never falling back to Playwright on 403) and 404 stale-URL guard, added `is_generic_cta_title()` in `FreshnessChecker`, and unified Gemini + Groq calls in `ai_requests_made`.
    - Live runs verified `40` hackathons (`32.71s`, zero 403s), `10` startup opportunities, and `10` grants with `0` AI calls.
- **Phase 16 (OS-020 Intelligent AI Provider Manager, Automatic Credential Recovery & Deterministic-First Failover):** **COMPLETED & LIVE-VERIFIED (211/211 AUTOMATED TESTS PASSED + LIVE GROQ & DETERMINISTIC MODE VERIFIED)**
  - **PRD & Report:** [prd/OS-020-intelligent-ai-provider-manager-and-failover.md](prd/OS-020-intelligent-ai-provider-manager-and-failover.md), [docs/loop-engineering/PHASE-16-EXECUTION-REPORT.md](docs/loop-engineering/PHASE-16-EXECUTION-REPORT.md).
  - **Key Outcomes:**
    - Added unified `AIProvider` interface (`app/ai/providers/base.py`), auth-only `CredentialManager` (`app/ai/credentials.py`, never rotating on `429`/`403`), provider-specific `AICircuitBreaker` with `half_open` recovery (`app/ai/circuit_breaker.py`), atomic process-wide `GlobalAIBudget` (`app/ai/budget.py`), and sequential `ProviderManager` (`app/ai/manager.py`: Groq `openai/gpt-oss-20b` -> Gemini `gemma-4-26b-a4b-it` -> Deterministic fallback).
    - Live verification: Groq primary succeeded in `2.62s` (`1218` in / `1772` out tokens); deterministic-only `hackathons` returned `40` verified opportunities in `30.54s` (`ai_reqs=0`).
- **Phase 16A (OS-020A Ordered Numbered Credential Pool Integration):** **COMPLETED (224/224 AUTOMATED TESTS PASSED)**
  - Added ordered numbered credential pool support (`GROQ_API_KEY_1..5`, `GEMINI_API_KEY_1..5`) in `app/config/settings.py`, `app/ai/credentials.py`, `app/ai/providers/groq.py`, `app/ai/providers/google_gemma.py`, `app/ai/client.py`, `.env.example`, and safe startup diagnostics in `app/main.py`, preserving backward compatibility with legacy `*_API_KEY` / `*_API_KEY_FALLBACK` variables.
  - Added 13 unit/integration tests in `tests/unit/test_os020a_credential_pool.py`; full suite `tests/unit tests/integration` passed `224/224` (`19.43s`).
- **Phase 16B (OS-020B Runtime Configuration, Provider Routing & Source Reliability Remediation):** **COMPLETED & LIVE-VERIFIED (235/235 AUTOMATED TESTS PASSED)**
  - **PRD & Report:** [prd/OS-020B-runtime-config-routing-and-source-reliability.md](prd/OS-020B-runtime-config-routing-and-source-reliability.md), [docs/loop-engineering/PHASE-16-EXECUTION-REPORT.md](docs/loop-engineering/PHASE-16-EXECUTION-REPORT.md).
  - Enforced `GEMINI_REQUEST_TIMEOUT_SECONDS=12` (>= 10s minimum), non-retry/non-rotation on HTTP `400 INVALID_ARGUMENT`, `ProviderManager` routing across `ResearchOrchestrator` and `MetadataEnricher` with `< 10s` Gemini skip (`AI_SKIPPED_INSUFFICIENT_DEADLINE`), `status_code=0` on failed browser/HTTP transports, Startup World Cup URL fix (`https://www.startupworldcup.io/`), and `ist_startup_funding` `degraded` marking.
  - Full suite `tests/unit tests/integration` passed `235/235` (`33.29s`); controlled live checks verified Groq primary, Gemini `12s` fallback, `< 10s` skip, MassChallenge `REMOTE_DISCONNECTED`, Startup World Cup `200`, NIDHI `200`, and IST `NETWORK_TIMEOUT`.
