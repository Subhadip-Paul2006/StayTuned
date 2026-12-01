# Opportunity Scout — Multi-Platform AI-Powered Opportunity Research Bot

Opportunity Scout is a public, multi-user, multi-platform research automation bot designed to discover, extract, and verify high-value opportunities:

- **Hackathons**
- **Startup Pitching Competitions**
- **Innovation Challenges & Ideathons**
- **Startup Accelerators & Incubation Programs**
- **Internship & Pre-Placement Offer (PPO) Opportunities**

The application operates as a **fully stateless research engine** with no persistent database, executing user queries in volatile memory and delivering structured results in real time.

---

## 1. Confirmed Technology Architecture

| Component | Technology | Description |
|---|---|---|
| **Primary Platform** | Telegram Bot (`aiogram 3`) | Public Telegram bot accessible to all users via inline menus. |
| **Future Platform** | Discord Bot (`discord.py`) | Multi-platform expansion sharing the central research engine. |
| **AI Intelligence Layer** | Google Gemma 4 26B A4B | Hosted on Google Gemini API for extraction, classification, and reasoning. |
| **Primary Browser Engine** | Obscura | Stealth headless browser engine for modern web scraping. |
| **Fallback Browser Engine** | Playwright | Standard automated headless browser fallback. |
| **Runtime State** | In-Memory (`asyncio`) | Ephemeral task manager, in-memory rate limiting, zero persistent storage. |
| **Persistence Layer** | **None (Zero Database)** | Fully stateless. No SQL, NoSQL, Turso, SQLite, or Redis. |
| **Hosting Environment** | AWS EC2 (Compute only) | Linux virtual machine running the application process and browsers. |
| **Configuration** | Python Dotenv & YAML | `.env` for secrets; `app/sources/default_sources.yaml` for default catalog. |

---

## 2. Core Architecture Pillars

### Fully Stateless & Privacy-Preserving
- **No Database:** Completely eliminates databases, Redis queues, and retention sweeps.
- **Zero Cross-Request Persistence:** No conversations, queries, user profiles, or scraped HTML snapshots are saved to disk or cloud databases.
- **Isolated Lifecycles:** Each research request executes in an ephemeral, isolated `RequestContext` and cleans up immediately upon completion.
- See [docs/data_privacy.md](docs/data_privacy.md) for full compliance details.

### Public Multi-User Operation
- **Public Access Mode (`BOT_ACCESS_MODE=public`):** Open to anyone via Telegram BotFather username without personal ID allowlists.
- **Independent Sessions:** Multi-user concurrent execution with per-user in-memory rate limiting.

### AI Intelligence Layer (Google Gemma 4)
- **Model:** `gemma-4-26b-a4b-it` (Google Gemma 4 26B A4B) accessed via Google AI Studio Gemini API.
- **Hosted by Google:** Zero model checkpoints running on AWS EC2 or local systems.
- **Evidence-Based Extraction:** Strictly adheres to source evidence; missing fields are marked `Unknown`. Never hallucinates availability.

---

## 3. Directory Layout Overview

- **`app/ai/`**: Google Gemma 4 client, model configuration, extraction prompts, schemas, and evidence validators.
- **`app/platforms/common/`**: Cross-platform interfaces, request contexts, and response models.
- **`app/platforms/telegram/`**: Telegram bot client, handlers, keyboards, formatters, and middlewares.
- **`app/platforms/discord/`**: Scaffolded Discord integration structure for future phase implementation.
- **`app/research/`**: Orchestration pipeline, Obscura and Playwright browser clients, fetchers, and extractors.
- **`app/sources/`**: Static source catalog (`default_sources.yaml`) and source registry.
- **`app/opportunities/`**: Opportunity schemas, enums, and intra-run deduplication.
- **`app/filters/`**: In-memory multi-criteria opportunity filtering engine.
- **`app/freshness/`**: Current registration verification and evidence validation.
- **`app/services/`**: Domain services (`research_service`, `opportunity_service`, `source_service`).
- **`app/runtime/`**: Ephemeral task management, rate limiting, request context lifecycle, and cleanup.
- **`deploy/aws/`**: Deployment blueprints and architecture specifications for AWS EC2.
- **`docs/`**: Comprehensive guides for architecture, data privacy, setup, and source management.

---

## 4. Current Status

The application core, public Telegram bot layer, Google Gemma 4 intelligence engine, dual-browser research pipeline, in-memory filtering, and runtime lifecycle are fully implemented, integrated, and hardened against external provider failures (**108/108 tests passing** across unit and integration suites).

- **Implementation Phases & Tasks:**
  - Phase 00 (Inspection): Completed.
  - Phase 01 (Discovery): Completed.
  - Phase 02 (MVP Implementation OS-001..OS-006): Completed (57 unit tests).
  - Phase 03 (System Integration & E2E Validation OS-007): Completed (67 tests: 57 unit + 10 integration).
  - Phase 04 (Live Acceptance & External Service Validation OS-008): Completed with documented external blockers (72 tests: 57 unit + 15 integration).
  - Task 09 (Public Multi-User & Identity Verification): Completed (77 tests: 57 unit + 20 integration).
  - Task 10 / OS-009 (Telegram User Journey & Functional Validation): Completed (85 tests: 57 unit + 28 integration).
  - Task 11 / OS-010 (Callback Reliability & Clean Shutdown Fix): Completed (95 tests: 57 unit + 38 integration).
  - Task 12 / OS-011 (Research Pipeline Reliability & External Provider Resilience): Completed (108 tests: 57 unit + 51 integration).
- **Public Access & Bot Identity:** Verified live running bot `@Timepazz_Bot`. Public multi-user operation with zero user ID allowlists. All 5 main menu actions functional without callback interception. Clean Windows Ctrl+C termination without traceback.
- **Provider Resilience:** Actionable browser readiness diagnostics (`playwright install chromium`), robust HTTP 403 WAF classification, Gemma 4 token budgeting (12,000 char budget for 16k TPM limit), transient 503 exponential backoff, in-memory 429 circuit breaker, and HTML pre-filtering.
- **Persistence Policy:** 100% verified stateless in-memory execution. Zero local or cloud databases.
- **Test Command:** `python -m pytest tests/unit tests/integration -p no:cacheprovider -q` (108 passed in ~28s).
