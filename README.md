# Opportunity Scout — Multi-Platform AI-Powered Opportunity Research Bot

Opportunity Scout is a public, multi-user, multi-platform research automation bot designed to discover, extract, and verify high-value opportunities across 48 curated national, international, and government sources:

- **Hackathons** (National, international, Web3, AI/ML, university, corporate)
- **Coding Competitions, AI/Data-Science Challenges & Ideathons**
- **Startup Pitching Competitions & Demo Days**
- **Startup Accelerators, Incubators & Founder Fellowships**
- **Indian & International Government Innovation Challenges, Grants & Seed Funding**
- **Internship, Graduate Hiring & Pre-Placement Offer (PPO) Opportunities**

The application operates as a **fully stateless research engine** with no persistent database, executing user queries in volatile memory and delivering structured results in real time.

---

## 1. Confirmed Technology Architecture

| Component | Technology | Description |
|---|---|---|
| **Primary Platform** | Telegram Bot (`aiogram 3`) | Public Telegram bot accessible to all users via inline menus across 6 canonical categories. |
| **Future Platform** | Discord Bot (`discord.py`) | Multi-platform expansion sharing the central research engine. |
| **AI Intelligence Layer** | Google Gemma 4 26B A4B | Hosted on Google Gemini API (`gemma-4-26b-a4b-it`) for extraction, classification, and reasoning. |
| **Primary Browser Engine** | Obscura | Stealth headless browser engine for modern web scraping (gated on verified POC evidence). |
| **Fallback Browser Engine** | Playwright | Standard automated headless browser fallback + lightweight HTTP parser. |
| **Source Ecosystem (`OS-012`)** | 48 Curated Global & Govt Sources | Policy-aware registry (`PUBLIC_HTML`, `PLAYWRIGHT_PUBLIC`, `OFFICIAL_API`, `DISCOVERY_ONLY`, `MANUAL_LINK_ONLY`). |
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
- **Evidence-Based Extraction & Freshness:** Strictly adheres to source evidence (`OPEN`, `UPCOMING`, `ROLLING`, `CLOSED`, `EXPIRED`, `UNKNOWN`); missing fields are marked `Unknown`. Standing government schemes are never reported as active open applications without explicit open call evidence.

### Global & Government Source Ecosystem (`OS-012`)
- **Six Canonical Telegram Categories:** `hackathons`, `competitions`, `grants`, `ideathons`, `startup_opportunities`, and `internships_ppo`.
- **Policy-Aware Access Classification:** Distinguishes automated public sources (`PUBLIC_HTML`, `PLAYWRIGHT_PUBLIC`, `OFFICIAL_API`) from secondary discovery aggregators (`DISCOVERY_ONLY`) and auth-restricted career platforms (`MANUAL_LINK_ONLY`, such as LinkedIn Jobs).
- **Strict Career Isolation:** Career and internship portals (`naukri`, `linkedin`, `linkedin_jobs`, `internshala`, `aicte_internship`, `niti_aayog_internship`, `wellfound`) are strictly scoped to `internships_ppo` and never mixed into hackathon or startup-pitch results.
- **Sunset Source Protection:** Explicitly blocks sunset platforms such as `Challenge.gov` (sunset 30 March 2026) and routes US federal challenges through `USA.gov` and agency portals.

---

## 3. Directory Layout Overview

- **`app/ai/`**: Google Gemma 4 client, model configuration, extraction prompts, schemas, and evidence validators.
- **`app/platforms/common/`**: Cross-platform interfaces, request contexts, and response models.
- **`app/platforms/telegram/`**: Telegram bot client, handlers, keyboards, formatters, and middlewares.
- **`app/platforms/discord/`**: Scaffolded Discord integration structure for future phase implementation.
- **`app/research/`**: Orchestration pipeline, Obscura and Playwright browser clients, fetchers, and extractors.
- **`app/sources/`**: Expanded static source catalog (`default_sources.yaml`), policy-aware `SourceRegistry`, and `SourceManager`.
- **`app/opportunities/`**: Common opportunity taxonomy (`OpportunityFamily`, `OpportunitySubtype`), rich schemas, and authority-aware intra-run deduplication.
- **`app/filters/`**: In-memory multi-criteria opportunity filtering engine.
- **`app/freshness/`**: Registration openness, rolling call, upcoming event, and standing-scheme verification.
- **`app/services/`**: Domain services (`research_service`, `opportunity_service`, `source_service`).
- **`app/runtime/`**: Ephemeral task management, rate limiting, request context lifecycle, and cleanup.
- **`deploy/aws/`**: Deployment blueprints and architecture specifications for AWS EC2.
- **`docs/`**: Comprehensive guides for architecture, data privacy, setup, source management, and Loop Engineering reports.
- **`prd/`**: Product Requirement Documents (`OS-001` through `OS-020`).

---

## 4. Current Status

All 6 MVP PRDs (`OS-001` through `OS-006`), System Integration & Live Acceptance (`OS-007` through `OS-010`), Research Pipeline Reliability (`OS-011`), Global Source Expansion (`OS-012`), Live Host Validation & Source Reliability (`OS-013`), Deterministic Source Extraction & Live Opportunity Delivery (`OS-014`), Hackathon-Only Research Isolation & Bounded Job Completion (`OS-015`), Live Hackathon Research Reliability, Callback Responsiveness & Cancellation (`OS-016`), Evidence-Based Opportunity Metadata Enrichment + Groq Browser Search (`OS-017`), Architecture Stabilisation, Category Reliability & Source Recovery (`OS-018`), Devfolio Metadata Recovery, Compliant Source Resilience & Opportunity-Type-Aware Formatting (`OS-019`), and Intelligent AI Provider Manager, Automatic Credential Recovery & Deterministic-First Failover (`OS-020`) are implemented. **235 mocked unit and integration tests** (`150` unit + `85` integration) pass (`0` failed, `0` skipped), including OS-020A ordered numbered credential pools (`GROQ_API_KEY_1..5` and `GEMINI_API_KEY_1..5`) and OS-020B runtime routing, Gemini `12s` minimum timeout enforcement, HTTP/2 & `RemoteDisconnected` classification, and source URL remediation. Live verification confirmed Groq `openai/gpt-oss-20b` (`2660` tokens), Gemini `12s` deadline compliance, and deterministic-only `hackathons` (`40` verified in `30.54s`, `ai_reqs=0`). See [docs/loop-engineering/PHASE-16-EXECUTION-REPORT.md](docs/loop-engineering/PHASE-16-EXECUTION-REPORT.md) for full details.
