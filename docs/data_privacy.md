# Data Privacy and No-Persistence Architecture

## 1. Core Principles

Opportunity Scout is engineered strictly as a **stateless, ephemeral research application**. It does not maintain any persistent storage layer, database, or cross-request memory.

## 2. The Ten No-Persistence Rules

1. **No SQL or NoSQL Database:** The application provisions zero relational or document databases (no SQLite, MySQL, PostgreSQL, DynamoDB, MongoDB, or Turso).
2. **No Redis or Cache Stores:** No Redis Cloud, local Redis, Memcached, or ElastiCache is provisioned or utilized.
3. **No Cloud or Local Conversation Database:** Conversations, dialog trees, and chat logs are never stored locally or in cloud persistence.
4. **No Research-Result Persistence:** Research findings, discovered opportunities, and extracted records exist solely in volatile process memory during request lifecycle.
5. **No Saved Opportunities:** There is no facility or database to store "saved" or "bookmarked" opportunities across sessions.
6. **No Persistent User Profiles:** The bot does not store user profiles, account details, contact records, or metadata.
7. **No Persistent User Preferences:** User-selected category filters or options are ephemeral request contexts and do not survive past the current session.
8. **No Request-Content Logging:** User query texts, custom input prompts, message bodies, and sensitive payloads are never written to log files.
9. **No Persistent HTML Snapshots:** Raw HTML pages and DOM snapshots fetched by Obscura or Playwright are processed in memory and deleted immediately.
10. **No Persistent Research History:** Historical runs, prior crawl timelines, and past search records are never archived.

## 3. Ephemeral In-Memory Lifecycle

All request data is contained within an in-memory `RequestContext`:
- Generated on user request initiation.
- Maintained in volatile RAM during scraping, classification, and formatting.
- Released immediately when the request completes, fails, or is cancelled.
- Any temporary working files or browser cache artifacts are pruned immediately via `app/runtime/cleanup.py`.

## 4. Privacy-Safe Operational Logging

Logging is restricted to non-sensitive operational telemetry:
- Event milestone markers (e.g., `Research job started`, `Research job completed`).
- Aggregate operational metrics (e.g., `Sources queried: 3`, `Execution duration: 4.2s`).
- Generic categorized error codes (e.g., `FETCH_TIMEOUT`, `SOURCE_UNAVAILABLE`).

**Explicit Logging Prohibitions:**
- Never log Telegram/Discord user IDs, usernames, or phone numbers.
- Never log message bodies, user queries, or prompt contents.
- Never log API keys, bot tokens, or authentication credentials.
- Never log full research result payloads or extracted listing text.
- Never stream logs to external persistent sinks (e.g., CloudWatch Logs, S3, Datadog) in this phase.

## 5. Third-Party Platform and API Boundaries

Opportunity Scout enforces strict zero-persistence within its own application boundaries on AWS EC2. However, interactions with external services are governed by their respective platforms:
- **Telegram / Discord:** Messaging platforms maintain server-side chat logs according to their own platform terms of service and user privacy settings. Opportunity Scout cannot delete or alter records residing on Telegram or Discord servers.
- **Google Gemini API (Google AI Studio):** HTTPS requests sent to the Google Gemini API for Gemma 4 model inference are subject to Google's API data processing and privacy terms. Opportunity Scout cannot modify Google Cloud server logs.
