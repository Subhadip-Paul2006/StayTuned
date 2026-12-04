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

### Hackathon pre-search preferences

Selecting **Hackathons** opens an inline preference menu; research starts only after **Start Research**.
Defaults are Any mode, Open applications and Any type. Online/Offline include verified Hybrid events;
Software/Hardware include verified mixed tracks. Closes Soon requires open applications and a verified
deadline within `HACKATHON_CLOSES_SOON_DAYS` (default 7). The interval includes its endpoints. Date-only
deadlines end at the end of the source's local day, using `APP_TIMEZONE` when the source omits a zone.
Unverified mandatory fields are excluded. A future deadline alone does not prove applications are open.

Menus expire after `HACKATHON_FILTER_TTL_SECONDS` (default 600), and Back, /start or navigation abandons
the current menu. Preferences are user/chat/message scoped and stored only in RAM. The other five
categories retain immediate research. See `docs/loop-engineering/PHASE-18-HACKATHON-PRESEARCH-FILTERS.md`.

The six category flows have historical and current offline verification. Current release status remains **NO-GO**: native browser rendering is fail-closed for both hostnames and numeric IPs until an enforceable all-protocol isolation boundary exists. Live Telegram/provider and interactive trust acceptance remain separate gates. See [Phase26](docs/loop-engineering/PHASE-26-EXECUTION-REPORT.md), [Phase27](docs/loop-engineering/PHASE-27-EXECUTION-REPORT.md), [operations and rollback](docs/engineering/operations.md), and [PROJECT_MEMORY.md](PROJECT_MEMORY.md) for current test evidence and limitations.

During research, send `/cancel` in the same chat to cancel your own active job. Other users and chats are unaffected. Active deadlines and full queues receive explicit retry feedback. Cancellation still awaiting cleanup is reported as requested rather than terminated; live Telegram acceptance remains pending.
