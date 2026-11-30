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
- **Single Public Telegram Bot:** Configured via Telegram BotFather with a single public username.
- **No User Allowlist:** Deprecated `TELEGRAM_ALLOWED_USER_IDS`. The bot operates with `BOT_ACCESS_MODE=public`.
- **User Isolation:** Every user interacts with the bot independently. In-memory concurrency controls and rate limiting (`IN_MEMORY_RATE_LIMIT_PER_USER_PER_MINUTE`) prevent noisy neighbors without maintaining persistent profiles.
- **Ephemeral State:** No conversational memory is carried across separate user requests.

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

- **Full Test Suite Status:** 57 passed tests in 4.05s via `pytest tests/unit -p no:cacheprovider -v`.
- **Final Execution Report:** Generated at [docs/loop-engineering/EXECUTION_REPORT.md](file:///D:/telegram_Automation_Bot/docs/loop-engineering/EXECUTION_REPORT.md).
