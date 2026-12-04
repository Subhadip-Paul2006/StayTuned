---
id: OS-015
title: Hackathon-Only Research Isolation & Bounded Job Completion
status: completed
dependencies:
  - OS-014
priority: critical
phase: hackathon_isolation_and_bounded_jobs
---

# OS-015: Hackathon-Only Research Isolation & Bounded Job Completion

## 1. Context & Problem Statement

Live Telegram testing on December 2, 2026 revealed that selecting **Hackathons** caused excessive Gemini API activity (`283` requests, `417,883` input tokens, `333,548` output tokens) and an indefinite `"Researching verified sources..."` progress message when Gemma 4 (`gemma-4-26b-a4b-it`) returned `503 UNAVAILABLE` / timeouts and ETHGlobal returned `HTTP 403`.

Root cause investigation identified:
1. **Unbounded job execution:** `ResearchOrchestrator.execute_research()` had no per-source timeout or overall job deadline.
2. **Nested AI retries & missing 503 circuit breaking:** `AIClient` retried `GemmaProviderError` while `GoogleGemmaProvider` also retried `503` internally, and `AICircuitBreaker` only tripped on `429` (not repeated `503`/timeouts).
3. **Redundant AI calls:** `ResearchOrchestrator` called Gemma even when deterministic extraction already succeeded, with no per-job AI request budget.
4. **Discovery-only leakage:** `DISCOVERY_ONLY` sources (`hackathonradar`, `hackathons_fun`) were included in `AUTOMATED_FETCH_ACCESS_METHODS`.
5. **Static progress UX:** The Telegram research handler displayed a single `"Researching verified sources..."` message with no stage updates or guaranteed replacement on timeout/cancellation.

## 2. Requirements & Design

- **Strict Category Isolation:** Exclude `DISCOVERY_ONLY`, `MANUAL_LINK_ONLY`, `DISABLED_NEEDS_REVIEW`, `rejected`, and `sunset` sources from automated fetching (`can_auto_fetch`). Hackathons queries fetch only active, approved hackathon sources (`13` selected, `36` excluded).
- **Bounded Job Lifecycle:** Every job reaches exactly one terminal state (`COMPLETED`, `PARTIAL`, `FAILED`, `CANCELLED`) within configurable `research_source_timeout_seconds` (`15.0s`) and `research_job_deadline_seconds` (`45.0s`).
- **Bounded AI Usage:** Eliminate nested 503 retries, trip `AICircuitBreaker` after `ai_circuit_breaker_503_threshold` (`2`) consecutive 503/timeout failures, enforce `ai_max_requests_per_job` (`3`), and skip AI enrichment when deterministic extraction already provides key fields.
- **Stage-Based Telegram Progress UX:** Replace indefinite progress text with throttled stage updates (`Selecting hackathon sources`, `Fetching selected sources`, `Extracting opportunities`, `Verifying eligibility and deadlines`, `Preparing results`) and guarantee a single final response with a `Retry` keyboard on empty/failed results.

## Phase26/27 execution clarification (2026-12-04)

Existing bounded-job acceptance now includes explicit active-deadline Telegram feedback, early shutdown admission closure, retained cleanup ownership/retry and user/chat-owned `/cancel`. Cancellation suppresses late progress/results; pending cleanup is reported honestly. This is offline verified behavior, not real Telegram or native-browser release acceptance. Phase26/27 reports contain current evidence; no stateless/source/evidence requirement is relaxed.
