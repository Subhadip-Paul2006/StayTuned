---
id: OS-011
title: Research Pipeline Reliability & External Provider Resilience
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
priority: critical
phase: research_pipeline_reliability_and_provider_resilience
---

# OS-011: Research Pipeline Reliability & External Provider Resilience

## 1. Unique ID & Title
- **ID:** `OS-011`
- **Title:** Research Pipeline Reliability & External Provider Resilience

## 2. Dependencies
- **Upstream Dependencies:** `["OS-001", "OS-002", "OS-003", "OS-004", "OS-005", "OS-006", "OS-007", "OS-008", "OS-009", "OS-010"]`
- **Downstream Dependents:** `[]`

## 3. Goals
Resolve critical live external provider and pipeline reliability blockers discovered during public bot acceptance testing:
1. **Playwright Runtime Readiness & Diagnostics (R1):**
   - Provide independent browser readiness verification (`check_browser_readiness()`).
   - Deliver clear, actionable diagnostics and the exact Windows setup command (`playwright install chromium`) when Chromium binaries are missing.
   - Accurately categorize missing browser errors (`PLAYWRIGHT_BROWSER_NOT_INSTALLED`) and cleanly fall back to lightweight HTTP fetching.
   - Do not claim that browser presence guarantees access to protected websites.

2. **Source Fetching Reliability & Anti-Bot Classification (R2):**
   - Independently test and record status for Devpost, MLH, Unstop, and Startup India.
   - Differentiate between website anti-bot protection (HTTP 403 Forbidden), rate limiting (HTTP 429), server errors (5xx), connection timeouts, and browser execution failures.
   - Strictly respect website restrictions: never attempt to bypass CAPTCHAs, bot challenges, or anti-bot protections.
   - Zero fabrication: never invent opportunities when fetching or extraction fails.

3. **Gemma 4 Quota & Availability Resilience (R3):**
   - Strictly preserve model `gemma-4-26b-a4b-it`.
   - Distinguish between HTTP 503 (transient service unavailability) and HTTP 429 (quota exhaustion).
   - Implement exponential backoff with jitter for 503 transient errors up to `ai_max_retries`.
   - Implement an in-memory circuit breaker (`AICircuitBreaker`) for HTTP 429 quota exhaustion that suppresses immediate downstream requests during cooldown (default 60s) to prevent quota exhaustion loops and API bans.
   - Implement strict input-token budgeting and content pruning (`ai_max_input_chars: 12000`, ~3,000 tokens) to guarantee each request remains well within the 16,000 TPM free-tier limit.

4. **Partial Results & Transparent Telegram Reporting (R4):**
   - Ensure healthy sources continue processing when one or more sources fail or are blocked.
   - Populate structured provider diagnostic warnings in `ResearchResponse.warnings` (e.g. anti-bot block, rate limit, missing browser).
   - Display transparent diagnostic notices in Telegram responses when opportunities cannot be extracted due to provider limitations.
   - Strictly ensure opportunities are only marked `Verified Open` when grounded in verified evidence.

5. **Cost & Token Efficiency Pre-filtering (R5):**
   - Pre-filter scraped HTML: reject pages with zero opportunity keywords or clear bot-challenge/access-denied text before calling Gemma 4, saving 100% of token quota on blocked or blank pages.
   - Strictly adhere to the Ten No-Persistence Invariants: volatile RAM only, zero databases, zero Redis, zero disk caches.

6. **Comprehensive Automated Verification (R6):**
   - Maintain 100% pass rate across existing unit and integration tests.
   - Add comprehensive regression tests covering browser readiness diagnostics, HTTP 403 classification, 503 exponential backoff, 429 circuit breaker tripping and cooldown suppression, content truncation budgeting, and partial result resilience.

## 4. Acceptance Criteria
- **AC-011-1 (Browser Readiness Diagnostic):** `PlaywrightClient.check_browser_readiness()` checks executable presence and returns actionable instructions (`playwright install chromium`) when missing.
- **AC-011-2 (Anti-bot 403 & Error Classification):** HTTP fetcher classifies HTTP 403 errors distinctly as anti-bot/WAF protected and records clear warnings without raising unhandled exceptions or fabricating data.
- **AC-011-3 (Gemma 503 Backoff):** Transient 503 errors trigger exponential backoff retries with jitter up to configured retry limit.
- **AC-011-4 (Gemma 429 Circuit Breaker):** HTTP 429 trips the in-memory `AICircuitBreaker`, immediately suppressing subsequent requests during the cooldown window and returning structured warnings.
- **AC-011-5 (Input Token Budgeting & Pre-filtering):** Input text sent to Gemma is capped to `ai_max_input_chars` (default 12,000 chars / ~3,000 tokens), and pages matching bot-challenge / access-denied patterns skip AI extraction entirely.
- **AC-011-6 (Partial Result Preservation):** If one source fails (e.g. 403 blocked), other valid sources succeed and their opportunities are delivered with provider warning notes.
- **AC-011-7 (Zero Persistence):** Circuit breaker and token budgeting are strictly volatile in-memory RAM constructs; no persistence layer is introduced.
- **AC-011-8 (Test Suite Verification):** All existing and new integration tests pass cleanly.

## 5. Out-of-Scope Items
- Bypassing Cloudflare, CAPTCHAs, or anti-bot security controls.
- Installing databases (Postgres, SQLite, MongoDB), Redis, or persistent disk caches.
- Switching to non-Gemma models.
- Deploying to cloud infrastructure (AWS/GCP).
