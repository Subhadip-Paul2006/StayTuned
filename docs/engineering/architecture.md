# Implemented Architecture

This document describes the observed repository implementation as of Phase 19. Product roadmaps, historical reports and unverified production assumptions are not implemented behavior. Confirm current source before relying on individual details.

## System shape

The app is a Python 3.13, asyncio service whose active platform is a public multi-user Telegram bot built with Aiogram 3. A single process owns volatile request contexts, admission/rate controls, managed tasks, source fetching, AI provider clients, and cleanup. There is no database, Redis, or durable per-user research store. The Discord tree is only a planned/scaffolded platform and is not a running interface. The AWS directory contains deployment documentation, not a verified deployed environment.

## Request path

`scripts/run_bot.py` enters `app/main.py`, which creates `ApplicationRuntime`, an `InMemoryTaskManager`, `RateLimiter`, `ResearchService`, and the Telegram client. Telegram handlers construct a `RequestContext` with user/chat scope and request-local filters/custom sources. The task manager runs a bounded research job and teardown closes providers/browser sessions, cancels child work, clears request data and rate-limiter state as appropriate.

For Hackathons, `hackathon_filters.py` owns a short-lived, user/chat/message-bound preference menu with TTL and single-use callback token. No research begins until confirmation. Preferences travel in `RequestContext`; the orchestrator applies early candidate filtering and final evidence-backed validation. The five other categories keep immediate research behavior.

## Research and source pipeline

`ResearchService` delegates to `ResearchOrchestrator`. The orchestrator selects category-compatible sources through `SourceRegistry`, applies static YAML access/authority policy, and researches sources under job deadlines and bounded concurrency. User URLs are request-local. `PageFetcher` uses policy-checked pinned HTTP transport; Playwright hostname requests fail closed where resolver pinning is unavailable. Dynamic browser acceptance is consequently limited/unverified. Obscura integration is gated by external POC evidence and is not verified as the active browser.

Deterministic extractors and structured-data adapters produce candidates first. The global evidence validator checks title/event scope, field facts, citations, dates and semantic cues. `FreshnessChecker` derives open/upcoming/rolling/expired/unknown from source evidence; a future deadline alone does not mean open. Deduplication prefers authoritative sources while retaining conflicting evidence. Telegram formatters expose the verified subset and paginate results.

## AI and extraction

`ProviderManager` routes optional enrichment sequentially (configured primary provider, configured fallback) with deterministic data preferred, bounded process/job budgets, provider circuit breakers and `CredentialManager`. Credential rotation is limited to authentication errors; quota/rate-limit failures do not rotate credentials. Groq browser enrichment is separate: each accepted field now requires a safe, policy-allowed URL actually present in the browser-access list, a title-bearing excerpt, and field-level validator acceptance. AI is optional; provider failure should degrade to deterministic results.

## Implemented versus planned

**Implemented and tested offline:** Telegram request flow, six-category taxonomy and source policy, stateless runtime, bounded/cancelable jobs, Hackathon confirmation filters, deterministic extraction, freshness/evidence validation, provider failover, per-user rate limits, deduplication and response formatting.

**Not established by repository tests:** production deployment, live Telegram UX, complete browser-rendered compatibility, all provider provenance combinations, universal native-network interception, and full taxonomy acceptance. See the Phase 19 NO-GO release report.

**Not implemented:** persistent data stores, a running Discord bot, AWS provisioning, Obscura production activation, or the future performance optimizations listed separately in `performance.md`.


## Phase 24/25 source-verified update

The orchestrator owns volatile public source discovery and fingerprint stores,
bounded shared tasks and bounded source observations. User filters and presentation
remain outside shared entries; custom/authenticated inputs are excluded. Current
configuration and ownership are in `reuse-and-optimization.md`. Provider tool URL
lists are not access proof: common Groq/Gemini mutation requires authorized fetched
documents. Deterministic JSON-LD references retain original node fields, hashes and
locations and are checked against accessed documents before trusted-domain use.
No database, saved profile, Redis, new provider or external service was introduced.
The Phase 19 descriptions above are historical where superseded here. Secure
rendered-browser isolation and human live acceptance remain unverified gates.

## Phase26/27 lifecycle update

Admission closes before runtime shutdown awaits external owners. Shared discovery and HTTP close are terminal; explicit clean restart creates fresh runtime owners, while failed cleanup denies restart and remains retryable. Platform/research cleanup tasks are retained after finite waits. Telegram active-job expiry gets bounded terminal feedback and `/cancel` is user/chat-owned; late cancelled progress/results do not populate presentation state. Stateless architecture and provider/source boundaries remain unchanged. No enforceable native-browser backend is provisioned.
