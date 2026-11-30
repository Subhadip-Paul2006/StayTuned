# Architecture Overview — Opportunity Scout

## 1. System Overview

Opportunity Scout is an AI-powered, multi-platform, public research automation bot hosted on AWS EC2. It features a **strictly stateless, zero-database architecture** designed for high security, zero user data retention, and horizontal extensibility.

---

## 2. Architectural Layers

### 2.1 Messaging Platforms (`app/platforms/`)
- **Common Platform Interface (`app/platforms/common/`):** Defines platform-agnostic request contracts, ephemeral context wrappers, and uniform response models.
- **Telegram Platform (`app/platforms/telegram/`):** Primary interactive user interface built on `aiogram 3`. Provides inline interactive menus, real-time research progress notifications, and paginated result delivery.
- **Discord Platform (`app/platforms/discord/`):** Structural foundation for future Discord slash commands and interactive components sharing the central research engine.

### 2.2 In-Memory Runtime & Ephemeral Execution (`app/runtime/`)
- **`in_memory_task_manager.py`:** Manages non-blocking asynchronous research jobs using `asyncio` tasks.
- **`rate_limiter.py`:** Ephemeral in-memory token-bucket rate limiter per user ID to prevent spam without persistence.
- **`request_context.py`:** Generates and isolates request-level state (user parameters, temporary source selections, search criteria).
- **`cleanup.py`:** Guaranteed teardown handler that cleans up in-memory buffers, releases task references, and deletes temporary browser cache files upon request completion or failure.

### 2.3 AI Intelligence Layer (`app/ai/`)
- **Model:** Google Gemma 4 26B A4B (`gemma-4-26b-a4b-it`) hosted by Google and accessed via the Google Gemini API (Google AI Studio).
- **Core Functions:**
  - Opportunity classification (e.g., hackathon vs. startup pitch competition vs. innovation challenge).
  - High-precision information extraction (dates, fees, prizes, participation mode, eligibility, PPO/stipend terms).
  - Candidate deduplication reasoning.
- **Evidence-Based Rule:** The AI layer operates strictly on supplied source text. It does not determine if registration is open (that is verified by the freshness engine) and returns `Unknown` for missing fields rather than inventing data.

### 2.4 Research & Browser Pipeline (`app/research/`)
- **Orchestration:** Coordinates concurrent fetching across target website sources with polite request pacing.
- **Primary Browser Engine (`browser/obscura_client.py`):** Obscura stealth browser integration.
- **Fallback Browser Engine (`browser/playwright_client.py`):** Headless Playwright browser automation when Obscura is unavailable or encountered anti-bot barriers.
- **Pipeline Components:** Fetchers, extractors, parsers, and evidence validators.

### 2.5 Static Sources & Domain Services (`app/sources/`, `app/services/`)
- **Static Catalog (`app/sources/default_sources.yaml`):** Default monitored sites maintained as a static YAML configuration.
- **Ephemeral Custom Sources:** Temporary URLs supplied by a user are ingested into the request context only and discarded when the run finishes.
- **Domain Services:**
  - `ResearchService`: Orchestrates the stateless research flow.
  - `OpportunityService`: In-memory deduplication and filtering.
  - `SourceService`: Loads and provides static source catalog entries.

---

## 3. Stateless Data Flow

```
1. User interacts with Telegram Bot (e.g., clicks "Find Hackathons").
2. Telegram handler constructs an ephemeral RequestContext in volatile memory.
3. In-memory RateLimiter verifies user request threshold.
4. InMemoryTaskManager spawns an async research job:
   a. SourceService provides active target sources from static YAML catalog.
   b. Research orchestrator fetches pages using Obscura (or Playwright fallback).
   c. Raw HTML is parsed in memory into candidate opportunity text snippets.
   d. Google Gemma 4 AI API extracts structured fields and validates evidence.
   e. FreshnessChecker confirms current registration availability against source dates.
   f. OpportunityService deduplicates candidates within the current run.
5. Formatter prepares paginated Telegram response with inline buttons.
6. Response is sent to user's chat.
7. Cleanup routine executes:
   - RequestContext is destroyed.
   - Browser temporary cache files and intermediate HTML are deleted.
   - Zero state is persisted to disk or external databases.
```

---

## 4. No-Database Policy

All persistence technologies (SQLite, Turso Cloud, libSQL, Redis Cloud, and seven-day retention sweepers) have been completely removed. Opportunity Scout runs zero database services.
