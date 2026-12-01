# PROJECT MEMORY — OPPORTUNITY SCOUT

**Canonical Project Memory**  
*Last Updated: Architecture Reset & Stateless Reorganization Phase*

---

## 1. Project Identity & Scope

- **Project Name:** Opportunity Scout
- **Project Type:** Public, Multi-User, Multi-Platform AI-Powered Research Bot
- **Core Domain:** Discovery, classification, and freshness verification of:
  - Hackathons
  - Startup pitching competitions
  - Innovation challenges
  - Ideathons
  - Startup accelerators & incubation programs
  - Internship and PPO opportunities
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
- **Single Public Telegram Bot:** Configured with `TELEGRAM_BOT_TOKEN` as the single server-side credential.
- **Automatic Identity Verification via getMe:** No mandatory dependency on `TELEGRAM_BOT_USERNAME`. The bot automatically fetches, validates, and populates its public handle at startup via Telegram's `getMe` API.
- **Zero User Allowlist:** Strict absence of developer allowlists, admin gates, or user ID restrictions. Operates with `BOT_ACCESS_MODE=public`. Anyone on Telegram can discover and interact with the bot.
- **Strict Per-User & Per-Request Isolation:**
  - Ephemeral FSM storage isolates filter choices per user ID.
  - Research pagination cache is keyed strictly by `f"{chat_id}:{user_id}"`, preventing cross-user leakage in shared or parallel interactions.
  - In-memory rate limiting (`IN_MEMORY_RATE_LIMIT_PER_USER_PER_MINUTE`) enforces independent sliding windows per user without persistent profiles.
- **Ephemeral State:** No conversational memory is carried across separate user requests. Zero persistent user profiles.

### C. Dedicated AI Intelligence Layer — Google Gemma 4
- **Model:** Google Gemma 4 26B A4B (`gemma-4-26b-a4b-it`).
- **Provider:** Google Gemini API via Google AI Studio.
- **Hosting:** Fully hosted by Google. No model weights or checkpoints are downloaded or executed on AWS EC2 or local developer machines. AWS communicates with Google APIs strictly via outbound HTTPS.
- **Responsibilities:**
  - Opportunity classification (hackathons, pitching, innovation challenges, etc.)
  - Information extraction (dates, fees, prizes, eligibility, PPO/internship offers, participation mode)
  - Structured JSON generation
  - Deduplication reasoning across candidates
  - Evidence-based summarization
- **Strict Verification Boundary:** The AI layer never decides whether registration is currently open. Registration openness is verified strictly by the research engine's evidence validator based on real-time source evidence. Missing fields are explicitly categorized as `Unknown` rather than hallucinated.

### D. Research Engine & Dual Browser Architecture
- **Stateless Research Core:** Discovers, fetches, extracts, verifies, and formats opportunities on-demand.
- **Primary Browser:** Obscura (`https://github.com/h4ckf0r0day/obscura`), pending independent verification.
- **Fallback Browser:** Playwright (headless browser automation).
- **Static Source Catalog:** Default public sources are stored in a static configuration file (`app/sources/default_sources.yaml`).
- **Ephemeral Custom Sources:** User-submitted custom URLs are processed for that single request only and immediately discarded.

### E. Multi-Platform Architecture
- **Shared Research Engine:** The core domain logic (`app/services/research_service.py`) is decoupled from messaging platforms via `app/platforms/common/`.
- **Target 1 — Telegram:** Full interactive UI using `aiogram 3` (inline menus, category pickers, pagination, and progress updates).
- **Target 2 — Discord:** Prepared modular structure (`app/platforms/discord/`) to support slash commands and embeds in a future phase.

### F. AWS EC2 Deployment Model
- **Compute Only:** AWS EC2 hosts the application process, browser binaries, and background tasks.
- **No AWS Data Services:** No RDS, DynamoDB, ElastiCache, S3, or EFS dependencies.
- **Polling Connectivity:** The bot connects to Telegram using outbound long polling, requiring no inbound public ports or complex ingress configuration.

---

## 3. Directory Layout Blueprint

```
telegram_Automation_Bot/
├── .env.example
├── .gitignore
├── PROJECT_MEMORY.md
├── README.md
├── requirements.txt
├── app/
│   ├── __init__.py
│   ├── main.py
│   ├── ai/
│   │   ├── __init__.py
│   │   ├── client.py
│   │   ├── model_config.py
│   │   ├── prompts/
│   │   │   ├── __init__.py
│   │   │   ├── event_classification.md
│   │   │   ├── opportunity_extraction.md
│   │   │   └── research_reasoning.md
│   │   ├── providers/
│   │   │   ├── __init__.py
│   │   │   └── google_gemma.py
│   │   ├── schemas/
│   │   │   ├── __init__.py
│   │   │   └── opportunity_output.py
│   │   └── validators/
│   │       ├── __init__.py
│   │       └── evidence_validator.py
│   ├── config/
│   │   ├── __init__.py
│   │   └── settings.py
│   ├── filters/
│   │   ├── __init__.py
│   │   ├── engine.py
│   │   └── presets.py
│   ├── freshness/
│   │   ├── __init__.py
│   │   ├── checker.py
│   │   ├── evidence.py
│   │   └── status.py
│   ├── opportunities/
│   │   ├── __init__.py
│   │   ├── deduplication.py
│   │   ├── enums.py
│   │   └── schemas.py
│   ├── platforms/
│   │   ├── __init__.py
│   │   ├── common/
│   │   │   ├── __init__.py
│   │   │   ├── interfaces.py
│   │   │   ├── request_context.py
│   │   │   └── response_models.py
│   │   ├── discord/
│   │   │   ├── __init__.py
│   │   │   ├── client.py
│   │   │   ├── README.md
│   │   │   ├── commands/
│   │   │   ├── formatters/
│   │   │   └── interactions/
│   │   └── telegram/
│   │       ├── __init__.py
│   │       ├── client.py
│   │       ├── states.py
│   │       ├── formatters/
│   │       ├── handlers/
│   │       ├── keyboards/
│   │       └── middlewares/
│   ├── research/
│   │   ├── __init__.py
│   │   ├── discovery.py
│   │   ├── orchestrator.py
│   │   ├── browser/
│   │   │   ├── __init__.py
│   │   │   ├── obscura_client.py
│   │   │   └── playwright_client.py
│   │   ├── extractors/
│   │   ├── fetchers/
│   │   ├── parsers/
│   │   └── validators/
│   ├── runtime/
│   │   ├── __init__.py
│   │   ├── cleanup.py
│   │   ├── in_memory_task_manager.py
│   │   ├── rate_limiter.py
│   │   └── request_context.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── opportunity_service.py
│   │   ├── research_service.py
│   │   └── source_service.py
│   ├── sources/
│   │   ├── __init__.py
│   │   ├── default_sources.yaml
│   │   ├── manager.py
│   │   └── registry.py
│   └── utils/
│       ├── __init__.py
│       ├── dates.py
│       ├── logging_config.py
│       ├── text.py
│       └── urls.py
├── deploy/
│   └── aws/
│       ├── README.md
│       └── deployment_architecture.md
├── docs/
│   ├── architecture.md
│   ├── data_privacy.md
│   ├── setup.md
│   └── source_management.md
├── scripts/
│   └── run_bot.py
└── tests/
    ├── __init__.py
    ├── fixtures/
    ├── integration/
    └── unit/
```


---

## 5. Loop Engineering Implementation Status

- **Phase 00 (Autonomous Project Inspection):** Completed ([docs/loop-engineering/phase-00-inspection.md](file:///D:/telegram_Automation_Bot/docs/loop-engineering/phase-00-inspection.md)).
- **Phase 01 (PRD Discovery & Dependency Queue):** Completed ([docs/loop-engineering/phase-01-discovery.md](file:///D:/telegram_Automation_Bot/docs/loop-engineering/phase-01-discovery.md), `prd/OS-001..OS-006`, `.loop-engineering-state.json`).
- **Phase 02 (Implementation Loop):** **ALL 6 MVP PRDS COMPLETED & VERIFIED (57/57 UNIT TESTS PASSED)**
  - **OS-001: Application Foundation and Runtime:** **COMPLETED** (18/18 unit tests passed).
    - `app/config/settings.py`: Strongly-typed configuration, bounds validation, zero-persistence invariants, secret masking.
    - `app/utils/logging_config.py`: Privacy-safe logging, token/credential redaction filter.
    - `app/runtime/request_context.py`: Isolated in-memory `RequestContext` with zero cross-user leakage.
    - `app/runtime/in_memory_task_manager.py`: Bounded concurrency task manager with Semaphore and cancellation.
    - `app/runtime/rate_limiter.py`: In-memory sliding-window rate limiter with automated stale bucket pruning.
    - `app/runtime/cleanup.py`: Guaranteed scratch directory and in-memory buffer cleanup.
    - `app/platforms/common/`: Common protocols (`interfaces.py`), response DTOs (`response_models.py`), and context re-export.
    - `app/utils/`: Timezone-aware date parsing (`dates.py`), whitespace/HTML normalization (`text.py`), SSRF-safe URL validation (`urls.py`).
    - `app/main.py` & `scripts/run_bot.py`: Runnable application bootstrap and graceful shutdown.
  - **OS-002: Public Telegram Bot Foundation:** **COMPLETED** (12/12 unit tests passed).
    - `app/platforms/telegram/client.py`: Public aiogram 3 Telegram client with fallback/mock protocol support.
    - `app/platforms/telegram/handlers/`: Start, menu navigation, and category selection handlers.
    - `app/platforms/telegram/keyboards/`: Inline keyboards for main menu, category browser, and pagination.
    - `app/platforms/telegram/formatters/response_formatter.py`: MarkdownV2 response card generator with unknown-field clarity.
  - **OS-003: Google Gemma 4 Intelligence Layer:** **COMPLETED** (8/8 unit tests passed).
    - `app/ai/model_config.py` & `app/ai/client.py`: Google-hosted `gemma-4-26b-a4b-it` client with retry and error boundaries.
    - `app/ai/schemas/opportunity_output.py`: Strongly typed Pydantic models with Unknown field defaults.
    - `app/ai/validators/evidence_validator.py`: Grounding validation stripping hallucinated dates and normalizing categories.
    - `app/ai/prompts/`: System extraction, event classification, and deduplication reasoning prompts.
  - **OS-004: Browser Research Integration:** **COMPLETED** (5/5 unit tests passed).
    - `app/research/browser/obscura_client.py`: Gated Obscura browser client requiring `.test-artifacts/obscura/REPORT.md`.
    - `app/research/browser/playwright_client.py`: Headless Playwright fallback and mock transport.
    - `app/research/fetchers/__init__.py`: Safe `PageFetcher` enforcing SSRF guards and browser routing.
    - `app/research/parsers/__init__.py`: HTML text parser and link extractor.
  - **OS-005: Opportunity Discovery, Verification & Filtering:** **COMPLETED** (11/11 unit tests passed).
    - `app/sources/registry.py`: Static source catalog loader (`default_sources.yaml`) with ephemeral custom URL support.
    - `app/freshness/checker.py` & `app/freshness/status.py`: Strict evidence-based openness verification without hallucinated dates.
    - `app/opportunities/deduplication.py`: In-memory intra-request deduplicator by normalized URL and title similarity.
    - `app/filters/engine.py`: Ephemeral filter engine for categories, free-only, online/offline mode, and verified-only.
    - `app/services/research_service.py` & `app/research/orchestrator.py`: Multi-source concurrent research orchestrator.
  - **OS-006: Telegram Research Experience:** **COMPLETED** (3/3 unit tests passed).
    - `app/platforms/telegram/handlers/research.py`: Interactive research trigger with non-flooding progress indicators.
    - Integration of category research, pagination, and multi-user concurrency protection.

- **Full Test Suite Status (Phase 02 Baseline):** 57 passed tests in 4.05s via `pytest tests/unit -p no:cacheprovider -v`.
- **Phase 03 (System Integration & E2E Validation — OS-007):** **COMPLETED & VERIFIED (67/67 TESTS PASSED — 57 UNIT + 10 INTEGRATION)**
  - `docs/loop-engineering/phase-03-inspection.md`: Pre-flight inspection identified and resolved 13 integration gaps across startup, routing, async Gemma 4, browser lifecycle, and multi-user isolation.
  - `prd/OS-007-system-integration-and-e2e-validation.md`: Defined measurable acceptance criteria for application integration; registered and completed.
  - `app/main.py`: Full startup lifecycle wired to `TelegramBotClient` with conditional polling and graceful teardown.
  - `app/platforms/telegram/`: Registered all 6 routers (`start`, `menu`, `categories`, `research`, `filters`, `sources`), resolved `cat:*` callback collision, implemented ephemeral filters UI, custom URL research with SSRF safety, in-memory pagination, and unhandled callback fallback.
  - `app/ai/providers/google_gemma.py`: Non-blocking async inference via `client.aio.models.generate_content`, markdown fence stripping, and fast failure on quota exhaustion without burning retries.
  - `app/research/browser/playwright_client.py`: Enforced `try/finally` resource cleanup, HTML parser script/style stripping, and safe link filtering.
  - `tests/fixtures/`: Created HTML fixtures for open hackathons, closed/concluded events, and startup pitch competitions.
  - `tests/integration/`: Created 10 automated integration tests covering end-to-end pipeline, source failure isolation, SSRF rejection, concurrent multi-user isolation, Telegram client startup, ephemeral filters, custom URLs, and pagination.
  - **Full Test Suite Status (Phase 03):** 67 passed tests in 3.56s via `python -m pytest tests/unit tests/integration -p no:cacheprovider -v`.
  - **Phase 03 Execution Report:** Generated at [docs/loop-engineering/PHASE-03-EXECUTION-REPORT.md](file:///D:/telegram_Automation_Bot/docs/loop-engineering/PHASE-03-EXECUTION-REPORT.md).
- **Phase 04 (Live Acceptance Testing & External Service Validation — OS-008):** **COMPLETED & VERIFIED (72/72 TESTS PASSED — 57 UNIT + 15 INTEGRATION)**
  - `prd/OS-008-live-acceptance-and-provider-validation.md`: Defined acceptance criteria for external services validation, provider checks, and dependency audit.
  - `docs/loop-engineering/PHASE-04-EXECUTION-REPORT.md`: Comprehensive execution report strictly categorizing outcomes into PASS, BLOCKED, FAIL, and NOT TESTED.
  - **Host Environment Audit:** Validated Python 3.13.15 on Windows. Discovered and resolved Windows `aiodns` ProactorEventLoop collision in `app/ai/providers/google_gemma.py` by dynamically routing through `asyncio.to_thread` on Windows while keeping `client.aio` on POSIX systems.
  - **Live Google Gemma 4 Validation:** Verified API endpoint connection to `generativelanguage.googleapis.com` for model `gemma-4-26b-a4b-it`. API returned HTTP 403 Forbidden ("not allowed by policy"), accurately diagnosing GCP project key restrictions. Added fast-fail handling in `app/ai/client.py` and `app/ai/providers/google_gemma.py` to prevent retry churn on policy denials.
  - **Public Source Catalog & Scraping Reality:** Verified all 6 categories populated in `app/sources/default_sources.yaml`. Live probes of Devpost, MLH, and Unstop returned HTTP 403 Forbidden due to Cloudflare anti-bot mechanisms, confirming full browser automation (Playwright/Obscura) is strictly required in production.
  - **SSRF Hardening:** Hardened `app/utils/urls.py` `is_safe_url()` against `.internal`, `.local`, `metadata.google.internal`, and `instance-data`.
  - **Obscura Gate Enforcement:** Confirmed `.test-artifacts/` absence keeps Obscura gated under `OBSCURA_UNVERIFIED_PENDING_POC` with Playwright fallback.
  - **Ten No-Persistence Invariants:** Re-verified 100% adherence (zero disk databases, zero Redis, zero saved user state).
  - **Full Test Suite Status (Phase 04 Baseline):** 72 passed tests in 4.24s via `python -m pytest tests/unit tests/integration -p no:cacheprovider -v`.
- **Task 09 (Public Multi-User Telegram Bot & Strict Isolation):** **COMPLETED & VERIFIED (77/77 TESTS PASSED — 57 UNIT + 20 INTEGRATION)**
  - Removed mandatory dependency on `TELEGRAM_BOT_USERNAME`. `TELEGRAM_BOT_TOKEN` is the single server-side bot credential.
  - Added `verify_identity()` in `app/platforms/telegram/client.py` using Telegram `getMe` API to automatically retrieve and verify bot identity.
  - Verified complete absence of hardcoded developer allowlists, admin gates, or user ID blocks.
  - Implemented strict multi-user pagination cache isolation in `app/platforms/telegram/handlers/research.py` keyed by `f"{chat_id}:{user_id}"`.
  - Added `tests/integration/test_public_multi_user.py` validating independent multi-user `/start`, FSM filter isolation, pagination isolation, independent rate-limiting, and startup without `TELEGRAM_BOT_USERNAME`.
  - **Full Test Suite Status (Current):** 77 passed tests in 3.86s via `python -m pytest tests/unit tests/integration -p no:cacheprovider -v`.
- **Task 10 (Telegram User Journey & Functional Validation — OS-009):** **COMPLETED & VERIFIED (85/85 TESTS PASSED — 57 UNIT + 28 INTEGRATION)**
  - `prd/OS-009-telegram-user-journey-validation.md`: Defined functional criteria for all 5 main menu buttons and live research pipeline.
  - `docs/loop-engineering/PHASE-05-EXECUTION-REPORT.md`: Comprehensive execution report with manual checklist for verified bot `@Timepazz_Bot`.
  - **Browse Categories:** Verified all 6 categories initiate research (`cat:<category>`) and produce formatted cards or diagnostics.
  - **Quick Research All:** Verified broad multi-source research across all categories without filtering.
  - **Custom URL Research:** Hardened `app/utils/urls.py` `is_safe_url()` with DNS resolution SSRF validation; added filter inheritance, memory cleanup, and pagination.
  - **Ephemeral Filters Wire-Up:** Repaired disconnect by connecting `RequestContext.filters` to `ResearchOrchestrator.execute_research`; added online/offline/hybrid mode cycling.
  - **Transparent Error & Diagnostic Reporting:** Enhanced `format_research_response` and `ResearchResponse.warnings` to surface provider WAF/policy errors honestly.
  - **About & Privacy:** Updated to accurately reflect stateless in-memory execution and external processing boundaries.
  - **Full Test Suite Status (Current):** 85 passed tests in 3.74s via `python -m pytest tests/unit tests/integration -p no:cacheprovider -v`.
- **Task 11 (Telegram Callback Reliability & Clean Shutdown — OS-010):** **COMPLETED & VERIFIED (95/95 TESTS PASSED — 57 UNIT + 38 INTEGRATION)**
  - `prd/OS-010-telegram-callback-reliability-and-clean-shutdown.md`: Diagnosed and resolved inline button expiration warnings and Windows Ctrl+C tracebacks.
  - `docs/loop-engineering/PHASE-06-EXECUTION-REPORT.md`: Comprehensive execution report detailing root cause analysis and verification.
  - **Fallback Router Isolation:** Resolved root dispatcher priority collision by encapsulating `fallback_callback` inside a dedicated `Router(name="fallback")` included last. Valid functional routers (`start`, `menu`, `filters`, `sources`, `research`, `categories`) now evaluate first; unknown actions trigger a polite alert.
  - **Callback Diagnostics Middleware:** Added `CallbackDiagnosticsMiddleware` to log action identifier, handler, outcome, and duration in ms without leaking secrets.
  - **Prompt Acknowledgements:** Verified immediate `answer()` calls to dismiss button loading spinners before asynchronous operations.
  - **Clean Windows / Python 3.13 Shutdown:** Handled `KeyboardInterrupt` in `app/main.py` and `scripts/run_bot.py`. Graceful termination cancels active tasks, stops polling, closes sessions, and returns code 0 with zero traceback.
  - **Full Test Suite Status (Phase 06):** 95 passed tests in 20.25s via `python -m pytest tests/unit tests/integration -p no:cacheprovider -v`.
- **Task 12 (Research Pipeline Reliability & External Provider Resilience — OS-011):** **COMPLETED & VERIFIED (108/108 TESTS PASSED — 57 UNIT + 51 INTEGRATION)**
  - `prd/OS-011-research-pipeline-reliability-and-provider-resilience.md`: Defined criteria for Playwright runtime readiness, anti-bot source classification, Gemma 4 token budgeting, 503 backoff, and 429 circuit breaker.
  - `docs/loop-engineering/PHASE-07-EXECUTION-REPORT.md`: Comprehensive execution report detailing browser diagnostics, source probes, and quota resilience.
  - **Playwright Runtime Readiness & Diagnostics (R1):** Implemented `check_browser_readiness()` in `app/research/browser/playwright_client.py`. When Chromium is missing, returns actionable error code `PLAYWRIGHT_BROWSER_NOT_INSTALLED` and guidance: `playwright install chromium`. Configured modern desktop browser user-agent and viewport.
  - **Source Fetching Reliability & Error Classification (R2):** Probed Devpost, MLH, Unstop, and Startup India. Differentiated WAF 403 blocks from upstream server errors; zero CAPTCHA bypasses; zero fabricated data.
  - **Gemma 4 Quota Management & Availability (R3):** Preserved `gemma-4-26b-a4b-it`. Enforced strict input-token budgeting (`ai_max_input_chars: 12000`, ~3,000 tokens) in `GoogleGemmaProvider` to comfortably fit the 16,000 TPM limit. Handled transient 503 with exponential backoff retries. Implemented volatile in-memory `AICircuitBreaker` in `app/ai/circuit_breaker.py` that immediately trips on 429 quota exhaustion and fast-fails downstream requests during cooldown (default 60s).
  - **Pre-Filtering & Partial Results (R4 & R5):** In `ResearchOrchestrator`, scanned pages for bot challenges and opportunity keywords prior to AI invocation, saving 100% of token quota on blocked/irrelevant pages. Healthy sources continue when one fails, surfacing honest provider notices in Telegram without fabricating data.
  - **Ten No-Persistence Invariants:** Confirmed 100% volatile RAM execution (zero disk databases, zero Redis).
  - **Full Test Suite Status (Current):** 108 passed tests in 27.98s via `python -m pytest tests/unit tests/integration -p no:cacheprovider -q`.
