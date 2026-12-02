---
id: OS-012
title: Global Opportunity Source Discovery, Registry Expansion & Taxonomy Coverage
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
priority: critical
phase: global_opportunity_source_expansion
---

# OS-012: Global Opportunity Source Discovery, Registry Expansion & Taxonomy Coverage

## §1. Purpose & Architectural Constraints

### 1.1. Goals
Expand Opportunity Scout from its initial MVP source list into a comprehensive, policy-aware global opportunity discovery engine covering **49 discovered sources** (**48 enabled** + **1 sunset** `challenge_gov`) across developer-provided portals, international hackathons & competitions, startup pitching & accelerators, Indian government grants/challenges, international government innovation programs, and isolated internship/PPO job portals.

### 1.2. Ten No-Persistence Invariants
- All source catalog definitions reside exclusively in the immutable static baseline configuration (`app/sources/default_sources.yaml`).
- Zero databases (SQL, NoSQL, SQLite, Turso, MongoDB), zero Redis, zero ORM layers (`sqlalchemy`, `tortoise`, `peewee`), and zero disk caches are permitted.
- User-submitted custom URLs live strictly in volatile RAM inside `RequestContext.custom_urls` and are cleared immediately in `cleanup_request(context)`.

### 1.3. Google Gemma 4 Boundary & Ethical Crawling
- Extraction and classification strictly use `gemma-4-26b-a4b-it` via Google Gemini API (`AIClient` + `EvidenceValidator`).
- The AI layer **never** decides registration openness; `FreshnessChecker` deterministically computes `FreshnessStatus` from source text evidence.
- Automated crawling strictly respects `robots_tos_status`, `auth_required`, and `SourceAccessMethod`: auth-walled/restricted platforms (`MANUAL_LINK_ONLY`) and sunset domains (`challenge.gov`) are never auto-fetched, and WAF/CAPTCHA challenges are never bypassed.

---

## §2. Six Canonical Categories & Legacy Compatibility

Defined in `app/opportunities/enums.py`:
- **`OpportunityCategory` / `SIX_TELEGRAM_CATEGORIES`:**
  1. `hackathons`
  2. `competitions`
  3. `grants`
  4. `ideathons`
  5. `startup_opportunities`
  6. `internships_ppo`
- **Backward-Compatible Legacy Aliases (`LEGACY_CATEGORY_ALIASES`):**
  - `startup_pitching` -> `startup_opportunities`
  - `innovation_challenges` -> `competitions`
- **`CATEGORY_COMPATIBILITY_MAP`:** Maps each canonical category and legacy alias to compatible tag strings while enforcing strict career separation for `internships_ppo`.

---

## §3. Developer-Provided Sources

All **7 developer-provided baseline sources** must be present and active in `app/sources/default_sources.yaml`:

| ID | Name | URL | Primary Category | Access Method | Authority Level | Geographic Coverage |
|---|---|---|---|---|---|---|
| `devfolio` | Devfolio Hackathons | `https://devfolio.co/hackathons` | `hackathons` | `PUBLIC_HTML` | `official_platform` | Global |
| `hackculture` | HackCulture | `https://hackculture.io/` | `ideathons` | `PUBLIC_HTML` | `official_platform` | India |
| `hackindia` | HackIndia | `https://hackindia.org/` | `hackathons` | `PUBLIC_HTML` | `official_organiser` | India |
| `unstop` | Unstop Opportunities Hub | `https://unstop.com/hackathons` | `hackathons` | `PLAYWRIGHT_PUBLIC` | `official_platform` | India |
| `hack2skill` | Hack2Skill | `https://hack2skill.com/` | `hackathons` | `PLAYWRIGHT_PUBLIC` | `official_platform` | India |
| `naukri` | Naukri Internships & Graduate Hiring | `https://www.naukri.com/internship-jobs` | `internships_ppo` | `PLAYWRIGHT_PUBLIC` | `job_board` | India |
| `linkedin` | LinkedIn Jobs & Internships | `https://www.linkedin.com/jobs/` | `internships_ppo` | `MANUAL_LINK_ONLY` | `job_board` | Global |

**§3B Career Isolation Rule:** `naukri` and `linkedin` belong to `CAREER_ONLY_SOURCE_IDS` and are strictly locked to `internships_ppo` (never returned under `hackathons`, `competitions`, `grants`, `ideathons`, or `startup_opportunities`).

---

## §4. International Hackathons & Competitions

Expanded global hackathon, coding, AI/ML, and data-science sources (`10` sources):

| ID | Name | URL | Primary Category | Access Method | Authority Level |
|---|---|---|---|---|---|
| `devpost` | Devpost Hackathons | `https://devpost.com/hackathons` | `hackathons` | `PUBLIC_HTML` | `official_platform` |
| `mlh` | Major League Hacking (MLH) | `https://mlh.io/seasons/2026/events` | `hackathons` | `PUBLIC_HTML` | `official_organiser` |
| `hackerearth` | HackerEarth Hackathons & Coding Challenges | `https://www.hackerearth.com/challenges/hackathon/` | `hackathons` | `PUBLIC_HTML` | `official_platform` |
| `ethglobal` | ETHGlobal Web3 Hackathons | `https://ethglobal.com/events` | `hackathons` | `PUBLIC_HTML` | `official_organiser` |
| `dorahacks` | DoraHacks Global Hackathons & Grants | `https://dorahacks.io/hackathon` | `hackathons` | `PLAYWRIGHT_PUBLIC` | `official_platform` |
| `kaggle` | Kaggle Machine Learning & Data Science Competitions | `https://www.kaggle.com/competitions` | `competitions` | `PLAYWRIGHT_PUBLIC` | `official_platform` |
| `aicrowd` | AIcrowd AI & ML Challenges | `https://www.aicrowd.com/challenges` | `competitions` | `PUBLIC_HTML` | `official_platform` |
| `hackclub` | Hack Club High School Hackathons | `https://hackathons.hackclub.com/` | `hackathons` | `OFFICIAL_API` | `official_organiser` |
| `hackathonradar` | Hackathon Radar Aggregator | `https://www.hackathonradar.com/` | `hackathons` | `DISCOVERY_ONLY` | `aggregator` |
| `hackathons_fun` | Hackathons.fun Directory | `https://hackathons.fun/` | `hackathons` | `DISCOVERY_ONLY` | `aggregator` |

`hackathonradar` and `hackathons_fun` are classified as `DISCOVERY_ONLY` (`authority_level: aggregator`, `priority: 3`) so official organiser URLs supersede them during deduplication.

---

## §5. International Startup Pitching, Accelerators & Incubators

Global startup pitch competitions, deep-tech challenges, and accelerator cohorts (`7` sources):

| ID | Name | URL | Primary Category | Access Method | Authority Level |
|---|---|---|---|---|---|
| `f6s_programs` | F6S Startup Accelerator & Pitch Programs | `https://www.f6s.com/programs` | `startup_opportunities` | `PLAYWRIGHT_PUBLIC` | `official_platform` |
| `startup_world_cup` | Startup World Cup Global Pitch Competition | `https://www.startupworldcup.io/apply` | `startup_opportunities` | `PUBLIC_HTML` | `official_organiser` |
| `hello_tomorrow` | Hello Tomorrow Deep-Tech Global Challenge | `https://www.hello-tomorrow.org/challenge/hello-tomorrow-challenge` | `startup_opportunities` | `PUBLIC_HTML` | `official_organiser` |
| `techstars` | Techstars Global Accelerators | `https://www.techstars.com/accelerators` | `startup_opportunities` | `PLAYWRIGHT_PUBLIC` | `official_organiser` |
| `ycombinator` | Y Combinator Startup Accelerator Application | `https://www.ycombinator.com/apply` | `startup_opportunities` | `PUBLIC_HTML` | `official_organiser` |
| `masschallenge` | MassChallenge Zero-Equity Startup Accelerators | `https://masschallenge.org/programs/` | `startup_opportunities` | `PUBLIC_HTML` | `official_organiser` |
| `xprize` | XPRIZE Global Innovation Competitions | `https://www.xprize.org/prizes` | `competitions` | `PUBLIC_HTML` | `official_organiser` |

---

## §6. Indian Government Grants, Innovation Challenges & Fellowships

Official Indian public-sector startup, R&D, defence, and deep-tech funding portals (`8` sources, `authority_level: official_government`):

| ID | Name | URL | Primary Category | Access Method | Standing Scheme |
|---|---|---|---|---|---|
| `startup_india` | Startup India Programs & Challenges | `https://www.startupindia.gov.in/content/sih/en/ams-application/challenge.html` | `startup_opportunities` | `PLAYWRIGHT_PUBLIC` | `false` |
| `ist_startup_funding` | India Science & Technology Startup Funding Portal | `https://www.indiascienceandtechnology.gov.in/funding-opportunities-startups` | `grants` | `PUBLIC_HTML` | `true` |
| `dst_nidhi` | DST NIDHI (National Initiative for Developing and Harnessing Innovations) | `https://nidhi.dst.gov.in/` | `grants` | `PUBLIC_HTML` | `true` |
| `aim_gov` | Atal Innovation Mission (AIM) NITI Aayog | `https://aim.gov.in/` | `grants` | `PUBLIC_HTML` | `true` |
| `idex_challenges` | iDEX (Innovations for Defence Excellence) Defence Challenges | `https://idex.gov.in/challenges` | `grants` | `PUBLIC_HTML` | `false` |
| `birac_cfp` | BIRAC Biotechnology Calls for Proposals & BIG Grant | `https://www.birac.nic.in/cfp.php` | `grants` | `PUBLIC_HTML` | `false` |
| `innovate_india_mygov` | Innovate India MyGov Challenges Portal | `https://innovateindia.mygov.in/` | `ideathons` | `PUBLIC_HTML` | `false` |
| `meity_startup_hub` | MeitY Startup Hub (MSH) Schemes & Challenges | `https://msh.meity.gov.in/` | `grants` | `PLAYWRIGHT_PUBLIC` | `true` |

---

## §7. International Government Innovation Challenges, Grants & Sunset Blocking

### 7.1. Active International Government Portals (`11` enabled sources)

| ID | Name | URL | Geography | Primary Category | Access Method | Standing Scheme |
|---|---|---|---|---|---|---|
| `usagov_challenges` | USA.gov Active Federal Challenges & Prize Competitions | `https://www.usa.gov/find-active-challenge` | United States | `competitions` | `PUBLIC_HTML` | `false` |
| `nasa_challenges` | NASA Prizes, Challenges, and Crowdsourcing | `https://www.nasa.gov/prizes-challenges-and-crowdsourcing/` | Global | `competitions` | `PUBLIC_HTML` | `false` |
| `eic_europe` | European Innovation Council (EIC) Accelerator & Pathfinder | `https://eic.ec.europa.eu/eic-funding-opportunities_en` | European Union | `grants` | `PUBLIC_HTML` | `true` |
| `ukri_innovate_uk` | UK Innovate UK Innovation Funding Service Competitions | `https://apply-for-innovation-funding.service.gov.uk/competition/search` | United Kingdom | `grants` | `PUBLIC_HTML` | `false` |
| `startup_sg` | Enterprise Singapore Startup SG Tech & Founder Grants | `https://www.startupsg.gov.sg/programmes/4897/startup-sg-tech` | Singapore | `grants` | `PLAYWRIGHT_PUBLIC` | `true` |
| `australia_business_grants` | Australia Business.gov.au Grants & Programs Finder | `https://business.gov.au/grants-and-programs` | Australia | `grants` | `PUBLIC_HTML` | `false` |
| `impact_canada` | Impact Canada Federal Innovation Challenges | `https://impact.canada.ca/en` | Canada | `competitions` | `PUBLIC_HTML` | `false` |
| `japan_nedo_dtsu` | Japan NEDO Deep-Tech Startups Support Program (DTSU) | `https://www.nedo.go.jp/english/activities/activities_ZZJP_100250.html` | Japan | `grants` | `PUBLIC_HTML` | `true` |
| `korea_kstartup` | South Korea K-Startup Grand Challenge (KISED) | `https://www.kised.or.kr/menu.es?mid=a20207060000` | South Korea | `startup_opportunities` | `PUBLIC_HTML` | `true` |
| `uae_hub71` | UAE Hub71 Abu Dhabi Global Tech Startup Programs | `https://www.hub71.com/i-am-a-startup` | UAE | `startup_opportunities` | `PUBLIC_HTML` | `false` |
| `uae_mbrif` | UAE Mohammed Bin Rashid Innovation Fund (MBRIF) Accelerator | `https://mbrif.ae/accelerator-2/` | UAE | `startup_opportunities` | `PUBLIC_HTML` | `true` |

### 7.2. Sunset Source Blocking (`Challenge.gov` — Sunset 30 March 2026)
- `challenge_gov` (`https://www.challenge.gov/`) was sunset on **30 March 2026** and must **never** be active in automated queries.
- Catalog entry `challenge_gov` is retained for auditability with `enabled: false`, `access_method: DISABLED_NEEDS_REVIEW`, `health_status: sunset`, and `robots_tos_status: sunset_excluded`.
- `SUNSET_OR_EXCLUDED_DOMAINS = {"challenge.gov", "www.challenge.gov"}` and `_is_sunset_url()` in `app/sources/registry.py` block `challenge.gov` and all `*.challenge.gov` subdomains from:
  1. Enabled catalog loading in `SourceRegistry.load_all_sources()`
  2. Ephemeral custom URLs in `SourceRegistry.get_sources_for_request()`
  3. Extracted `official_source_url` fields in `EvidenceValidator._is_sunset_domain()`
- US federal innovation challenges are routed to `usagov_challenges` and `nasa_challenges`.

---

## §8. Internships, Graduate Hiring & PPO Isolation

Career and internship portals (`7` sources, strictly isolated to `internships_ppo`):

| ID | Name | URL | Access Method | Auth Required | Authority Level | Geography |
|---|---|---|---|---|---|---|
| `naukri` | Naukri Internships & Graduate Hiring | `https://www.naukri.com/internship-jobs` | `PLAYWRIGHT_PUBLIC` | `false` | `job_board` | India |
| `linkedin` | LinkedIn Jobs & Internships | `https://www.linkedin.com/jobs/` | `MANUAL_LINK_ONLY` | `true` | `job_board` | Global |
| `linkedin_jobs` | LinkedIn Internship & Graduate Opportunities | `https://www.linkedin.com/jobs/internship-jobs/` | `MANUAL_LINK_ONLY` | `true` | `job_board` | Global |
| `internshala` | Internshala Internships & PPO Opportunities | `https://internshala.com/internships/` | `PUBLIC_HTML` | `false` | `official_platform` | India |
| `aicte_internship` | AICTE National Internship Portal | `https://internship.aicte-india.org/` | `PUBLIC_HTML` | `false` | `official_government` | India |
| `niti_aayog_internship` | NITI Aayog Official Internship Scheme | `https://www.niti.gov.in/internship` | `PUBLIC_HTML` | `false` | `official_government` | India |
| `wellfound` | Wellfound (AngelList Talent) Startup Jobs & Internships | `https://wellfound.com/jobs` | `MANUAL_LINK_ONLY` | `false` | `job_board` | Global |

`CAREER_ONLY_SOURCE_IDS = {"naukri", "linkedin", "linkedin_jobs", "internshala", "aicte_internship", "niti_aayog_internship", "wellfound"}`.
`SourceConfig.__post_init__()` forces `category = "internships_ppo"` and `supported_categories = ["internships_ppo"]` for all IDs in `CAREER_ONLY_SOURCE_IDS`. `linkedin`, `linkedin_jobs`, and `wellfound` have `can_auto_fetch == False` and are surfaced only via `SourceService.get_manual_reference_sources()`.

---

## §9. Opportunity Taxonomy, Source Metadata & Access Policies

### 9.1. Opportunity Taxonomy (`app/opportunities/enums.py`)
- **`OpportunityFamily` (5 values):**
  - `HACKATHON`, `COMPETITION`, `STARTUP_OPPORTUNITY`, `GOVERNMENT_OPPORTUNITY`, `CAREER_OPPORTUNITY`
- **`OpportunitySubtype` (34 values):**
  - `HACKATHON` (6): `online_hackathon`, `offline_hackathon`, `hybrid_hackathon`, `corporate_hackathon`, `government_hackathon`, `university_hackathon`
  - `COMPETITION` (5): `coding_competition`, `ai_ml_competition`, `data_science_competition`, `ideathon`, `innovation_challenge`
  - `STARTUP_OPPORTUNITY` (8): `startup_pitch_competition`, `investor_pitch_event`, `demo_day`, `accelerator_application`, `incubator_application`, `founder_fellowship`, `business_plan_competition`, `startup_showcase`
  - `GOVERNMENT_OPPORTUNITY` (8): `government_innovation_challenge`, `grant`, `seed_funding`, `prototype_funding`, `research_funding`, `government_procurement`, `psu_innovation_challenge`, `startup_scheme`
  - `CAREER_OPPORTUNITY` (7): `internship`, `research_internship`, `graduate_programme`, `apprenticeship`, `hiring_challenge`, `ppo_opportunity`, `entry_level_startup_job`
- Mapping helpers: `SUBTYPE_TO_FAMILY`, `SUBTYPE_TO_TELEGRAM_CATEGORY`, `get_family_for_subtype()`, `map_subtype_to_telegram_category()`.

### 9.2. Access & Authority Classifications
- **`SourceAccessMethod` (6 values):** `OFFICIAL_API`, `PUBLIC_HTML`, `PLAYWRIGHT_PUBLIC`, `DISCOVERY_ONLY`, `MANUAL_LINK_ONLY`, `DISABLED_NEEDS_REVIEW`.
- **`AUTOMATED_FETCH_ACCESS_METHODS`:** `OFFICIAL_API`, `PUBLIC_HTML`, `PLAYWRIGHT_PUBLIC`, `DISCOVERY_ONLY`.
- **`SourceAuthorityLevel` (5 values):** `official_government`, `official_organiser`, `official_platform`, `job_board`, `aggregator`.
- **`SourceConfig` Metadata (`app/sources/registry.py`):** Includes `id`, `name`, `category`, `url`, `canonical_base_url`, `geographic_coverage`, `supported_categories`, `opportunity_subtype`, `priority`, `authority_level`, `access_method`, `auth_required`, `robots_tos_status`, `health_status`, `is_standing_scheme`, `last_verified_at`, plus `can_auto_fetch`, `is_discovery_only`, and `is_manual_link_only` properties.

---

## §10. Evidence-Grounded Freshness & Standing-Scheme Safeguards

Implemented in `app/freshness/checker.py`, `app/freshness/evidence.py`, and `app/ai/validators/evidence_validator.py`:
- **`FreshnessStatus` Values:**
  - `VERIFIED_OPEN` (alias `OPEN`)
  - `UPCOMING`
  - `ROLLING`
  - `CLOSED`
  - `EXPIRED`
  - `UNKNOWN_STATUS` (alias `UNKNOWN`)
- **Evaluation Rules (`FreshnessChecker.evaluate_opportunity()` & `inspect_evidence()`):**
  1. Explicit closed phrases (`CLOSED_EVIDENCE_PHRASES`) -> `EXPIRED`.
  2. Past registration deadline (`is_expired()`) -> `EXPIRED`.
  3. Future `registration_start_date` or `UPCOMING_EVIDENCE_PHRASES` without open CTA -> `UPCOMING`.
  4. `registration_deadline == "Rolling"` or `ROLLING_EVIDENCE_PHRASES` -> `ROLLING` (`is_verified_open == True`).
  5. Explicit future `registration_deadline` -> `VERIFIED_OPEN`.
  6. **Standing-Scheme Safeguard:** If `opportunity.is_standing_scheme` or `STANDING_SCHEME_PHRASES` matches without an explicit future deadline or `OPEN_EVIDENCE_PHRASES`, status **must** resolve to `UNKNOWN_STATUS` (`is_verified_open == False`) so static scheme overviews are never falsely presented as active open applications.
  7. Explicit `OPEN_EVIDENCE_PHRASES` -> `VERIFIED_OPEN`.
  8. Default fallback -> `UNKNOWN_STATUS`.
- **`EvidenceValidator` Grounding:** Validates `opportunity_subtype` against `VALID_SUBTYPES`, grounds comma-formatted currency/grant numbers (`prize_pool`, `cash_prize`, `grant_amount`), grounds `registration_start_date`/`registration_deadline`/`event_date` (including `"Rolling"`), and strips unsafe or sunset (`challenge.gov`) URLs.

---

## §11. Authority-Ranked Deduplication

Implemented in `app/opportunities/deduplication.py`:
- **`AUTHORITY_RANK`:**
  1. `official_government`: `1`
  2. `official_organiser`: `2`
  3. `official_platform`: `3`
  4. `job_board`: `4`
  5. `aggregator`: `5`
- **`OpportunityDeduplicator.deduplicate()`:** Matches intra-run candidates by normalized `official_source_url` or normalized `title`. When a duplicate is discovered across an aggregator (`DISCOVERY_ONLY`) and an official organiser/government portal, `_merge_details()` upgrades `official_source_url`, `source_authority`, `source_name`, and `source_id` to the higher-authority source while retaining the lower-authority URL in `discovery_source_url` and merging non-`Unknown` metadata fields.

---

## §12. Filtering & Career Isolation

Implemented in `app/filters/engine.py`, `app/opportunities/schemas.py`, `app/sources/manager.py`, and `app/services/source_service.py`:
- **`Opportunity` Rich Schema (`app/opportunities/schemas.py`):** Includes financial breakdown (`prize_pool`, `cash_prize`, `grant_amount`, `investment_or_equity`, `cloud_credits_or_perks`, `non_cash_benefits`), date/timezone fields (`registration_start_date`, `registration_deadline`, `event_date`, `timezone_info`, `announcement_date`), and authority attribution (`official_source_url`, `discovery_source_url`, `source_id`, `source_name`, `source_authority`, `is_standing_scheme`).
- **`FilterCriteria` & `FilterEngine.apply()`:**
  - Supports `verified_only` (allowing `VERIFIED_OPEN`, plus `ROLLING` via `include_rolling` and `UPCOMING` via `include_upcoming`), `category`, `opportunity_subtype`, `participation_mode`, `geography`, `free_only`, `ppo_only`, and `keyword`.
  - Enforces **strict career isolation**: `internships_ppo` items are excluded from non-career queries, and non-career items are excluded from `internships_ppo`/`internships`/`ppo`/`jobs` queries.
- **`SourceService` & `SourceManager`:** Expose `get_sources_for_request()`, `get_fetchable_sources()`, `get_manual_reference_sources()`, `get_category_source_map()`, and `get_catalog_summary()`.

---

## §13. End-to-End Research Orchestrator & Acceptance Criteria

### 13.1. Orchestration Flow (`app/research/orchestrator.py`)
`ResearchOrchestrator.execute_research(context, filter_criteria)` executes:
1. Policy-aware source resolution (`fetchable_only=True`, excluding `MANUAL_LINK_ONLY` and sunset `challenge_gov`).
2. Concurrency-limited fetching with OS-011 anti-bot/keyword pre-filtering and AI extraction.
3. Subtype/family/category resolution, enforcing `resolved_category = "internships_ppo"` for career sources.
4. Authority-ranked intra-run deduplication (`OpportunityDeduplicator`).
5. Evidence-grounded freshness evaluation (`FreshnessChecker`).
6. In-memory filtering (`FilterEngine`) and DTO mapping (`OpportunityItem` -> `ResearchResponse`), followed by guaranteed `cleanup_request(context)` in `finally`.

### 13.2. Acceptance Criteria
- **AC-012-1 (Catalog Completeness & Telemetry):** `SourceService().get_catalog_summary()` reports `49` discovered (`48` enabled, `43` primary auto-fetchable [`32 PUBLIC_HTML`, `10 PLAYWRIGHT_PUBLIC`, `1 OFFICIAL_API`], `2` `DISCOVERY_ONLY`, `3` `MANUAL_LINK_ONLY`, `1` sunset, `45` `fetchable_including_discovery`), covering all 7 developer-provided sources and all 6 canonical Telegram categories (`hackathons: 15`, `competitions: 18`, `grants: 19`, `ideathons: 12`, `startup_opportunities: 22`, `internships_ppo: 7`).
- **AC-012-2 (Sunset Blocking):** `challenge.gov` and `*.challenge.gov` are blocked in catalog loading, `RequestContext.custom_urls`, and `EvidenceValidator`.
- **AC-012-3 (Strict Career Isolation):** `CAREER_ONLY_SOURCE_IDS` never appear in non-career queries at the registry, orchestrator, or filter layer.
- **AC-012-4 (Manual-Link Policy):** `linkedin`, `linkedin_jobs`, and `wellfound` have `can_auto_fetch == False` and are never passed to `PageFetcher`.
- **AC-012-5 (Taxonomy Coverage):** All 34 `OpportunitySubtype` values map cleanly to one of 5 `OpportunityFamily` values and one of 6 `SIX_TELEGRAM_CATEGORIES`.
- **AC-012-6 (Standing-Scheme & Rolling/Upcoming Freshness):** Standing schemes without an active open call evaluate to `UNKNOWN_STATUS`; `ROLLING` and `UPCOMING` evaluate distinctly.
- **AC-012-7 (Authority-Ranked Deduplication):** Official organiser/government URLs supersede aggregator URLs while preserving `discovery_source_url`.
- **AC-012-8 (Zero Persistence & Test Verification):** AST scan across `app/` finds zero persistence/ORM imports; all unit and integration tests pass.
