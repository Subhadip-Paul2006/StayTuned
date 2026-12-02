---
id: OS-013
title: Live Host Validation, Browser Readiness & Source Reliability
status: in_progress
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
  - OS-011
  - OS-012
priority: critical
phase: live_host_validation_and_source_reliability
---

# OS-013: Live Host Validation, Browser Readiness & Source Reliability

## 1. Context & Objective

Opportunity Scout has completed OS-001 through OS-012 with 127/127 automated offline tests passing, 48 enabled sources (43 automatically fetchable), public multi-user Telegram architecture, Google Gemma 4 integration (`gemma-4-26b-a4b-it`), Playwright fallback integration, and zero-persistence invariants.

OS-013 is an **operational validation and engineering hardening phase** (not a new feature-development phase) on the actual Windows host (`D:\telegram_Automation_Bot`) using the project's `.venv` environment. Its primary objective is to prove that Opportunity Scout can deliver at least one genuine, current, evidence-backed opportunity through the complete live pipeline.

## 2. Scope & Validation Pillars

### 2.1 Windows Host & Browser Readiness
- Verify Python version, `.venv` dependencies, `.env` key presence (without exposing secrets), Playwright package, and Chromium executable availability.
- Install Chromium via `python -m playwright install chromium` if missing.
- Verify live Chromium launch, simple public HTML rendering, JS-rendered page extraction, and clean browser/context/page teardown.
- Keep Obscura gated until its documented independent POC (`.test-artifacts/obscura/REPORT.md`) passes.

### 2.2 Live Source Health Audit (43 Auto-Fetchable Sources)
- Independently test all 43 automatically fetchable sources in `app/sources/default_sources.yaml`.
- Classify each source using:
  - `ACCESSIBLE_AND_EXTRACTABLE`
  - `ACCESSIBLE_BUT_NO_USEFUL_LISTING`
  - `JAVASCRIPT_RENDERING_REQUIRED`
  - `HTTP_403_BLOCKED`
  - `HTTP_429_RATE_LIMITED`
  - `HTTP_5XX_UNAVAILABLE`
  - `TIMEOUT`
  - `DNS_OR_NETWORK_ERROR`
  - `INVALID_OR_REDIRECTED_URL`
  - `NOT_TESTED`
- Record Source ID, Category, Access Classification, HTTP/browser result, useful content extraction, official application/organiser link identification, and main limitation in `docs/source-health/OS-013-SOURCE-HEALTH-MATRIX.md`.
- Respect `robots.txt`, terms of service, rate limits, and anti-bot protections; never bypass CAPTCHAs or auth walls, and never permanently disable a source due to a single transient error.

### 2.3 Live Gemma 4 Validation
- Validate `gemma-4-26b-a4b-it` via Google Gemini API: authentication, generation, structured JSON output parsing, token-budget enforcement, 503 retry behavior, 429 circuit-breaker suppression, cooldown recovery, and timeout handling.
- Respect the 5-hour rolling quota policy; never switch models silently or expose API keys.

### 2.4 Complete Live Research Pipeline Verification
- Execute live research in priority order: (1) Developer-provided hackathon sources, (2) International hackathon sources, (3) Official government portals, (4) Official startup programmes.
- Verify end-to-end flow: Request -> Category/Source Mapping -> Page Fetching -> HTML Extraction -> Deduplication -> Gemma Extraction -> Evidence Validation -> Freshness Validation -> Filtering -> Telegram Formatting.
- Never fabricate missing fields or mark an opportunity `OPEN` without supporting evidence.

### 2.5 Codebase Inspection & Correctness Fixes
- Inspect and resolve/document:
  - `app/services/opportunity_service.py` (1-line placeholder)
  - `app/research/discovery.py` (1-line placeholder)
  - `app/filters/presets.py` (1-line placeholder)
  - `app/opportunities/deduplication.py` (`seen_by_url` index after official URL authority upgrades)
  - `tests/integration/test_e2e_pipeline.py` (pre-existing `RuntimeWarning`)
- Review `README.md` source counts/naming, `.loop-engineering-state.json` entries for `OS-007`..`OS-011`, and source category mapping consistency.

### 2.6 Real Telegram Acceptance & Privacy Invariants
- Verify `getMe` identity without starting conflicting polling instances, and provide a concise manual acceptance checklist for interactive Telegram commands.
- Preserve zero-persistence invariants, no user allowlists, no Discord implementation, and no AWS deployment.

## 3. Completion Criteria
1. Chromium launches successfully on the Windows host.
2. `docs/source-health/OS-013-SOURCE-HEALTH-MATRIX.md` covers all 43 automatically fetchable sources.
3. Gemma 4 API availability and quota/circuit-breaker behaviour are verified (or accurately recorded as `BLOCKED` if unavailable).
4. At least one real, current, evidence-backed opportunity passes the complete extraction and evidence-validation pipeline (or blocker + best partial outcome documented).
5. Telegram delivery is verified at API/integration level and manual checklist provided.
6. Full automated test suite (`python -m pytest tests/unit tests/integration -p no:cacheprovider -v`) passes with zero failures.
7. Privacy and no-persistence invariants remain intact.
