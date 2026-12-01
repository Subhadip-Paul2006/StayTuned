---
id: OS-008
title: Live Acceptance Testing and External Service Validation
status: completed
dependencies:
  - OS-001
  - OS-002
  - OS-003
  - OS-004
  - OS-005
  - OS-006
  - OS-007
priority: critical
phase: live_validation
---

# OS-008: Live Acceptance Testing and External Service Validation

## 1. Unique ID & Title
- **ID:** `OS-008`
- **Title:** Live Acceptance Testing and External Service Validation

## 2. Dependencies
- **Upstream Dependencies:** `["OS-001", "OS-002", "OS-003", "OS-004", "OS-005", "OS-006", "OS-007"]`
- **Downstream Dependents:** `[]`

## 3. Goals
Validate the Opportunity Scout application against live external services and environments:
1. Environment & Dependencies: Audit Python 3.13.15 runtime, virtual environment creation restrictions, and availability of required packages (`aiogram`, `playwright`, `google-genai`).
2. Google Gemma 4 Live Validation: Test live API authentication with `GEMINI_API_KEY`, verify model availability for `gemma-4-26b-a4b-it`, test structured opportunity extraction with evidence grounding, test markdown fence parsing, and verify non-blocking async execution without exposing secrets.
3. Telegram Live Acceptance Audit: Evaluate bot startup against Telegram API; if credentials (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME`) are absent, document live testing as `BLOCKED pending credentials` with graceful zero-exit bootstrap verification.
4. Public Source Web Research Validation: Evaluate research pipeline fetching against real public sources (Devpost, MLH, Unstop, Startup India) using HTTP/Playwright transports, verifying link extraction, SSRF filtering, and graceful error handling.
5. Obscura POC Status: Independently audit diagnostic runner `scripts/diagnostics/run_obscura_poc.ps1`, verify gate status (`OBSCURA_UNVERIFIED_PENDING_POC`), and provide manual PowerShell instructions if unexecutable in sandbox.
6. Privacy & Ten Invariants: Re-verify that no persistent database, Redis, conversation history, or user data is introduced during live testing.
7. Comprehensive Execution Reporting: Document all findings in `docs/loop-engineering/PHASE-04-EXECUTION-REPORT.md` categorized strictly into `PASS`, `FAIL`, `BLOCKED`, and `NOT TESTED`.

## 4. Acceptance Criteria
- **AC-008-1 (Environment & Dependency Audit):** Document Python version, package importability (`google.genai`, `aiogram`, `playwright`), and venv sandbox behavior.
- **AC-008-2 (Google Gemma 4 Live API Validation):** Authenticate with `GEMINI_API_KEY` in `.env`, verify `gemma-4-26b-a4b-it` inference, validate structured JSON parsing, and confirm async non-blocking execution.
- **AC-008-3 (Telegram Live Acceptance Audit):** Verify that missing Telegram credentials result in clean exit code 0 without crashing, and record live bot testing as `BLOCKED pending credentials`.
- **AC-008-4 (Live Source Web Research Validation):** Test live fetching against public event sources, verify SSRF guard rejection of internal/metadata endpoints, and verify error isolation on unreachable sources.
- **AC-008-5 (Obscura POC Verification Gate):** Retain `OBSCURA_UNVERIFIED_PENDING_POC` gate based on actual disk evidence and provide PowerShell execution commands for host operators.
- **AC-008-6 (Ten No-Persistence Invariants Audit):** Confirm zero disk databases, zero Redis instances, zero saved opportunities, and zero token exposure in logs or reports.
- **AC-008-7 (Automated Test Suite & Report):** All 72 unit and integration tests continue to pass; `docs/loop-engineering/PHASE-04-EXECUTION-REPORT.md` is authored with clear PASS/FAIL/BLOCKED/NOT TESTED categorization.

## 5. Out-of-Scope Items
- Deploying to AWS EC2 or provisioning cloud infrastructure.
- Implementing Discord bot handlers.
- Adding databases, Redis, or persistent conversation logs.
- Installing the Obscura Antigravity plugin or bypassing the Obscura POC gate.
- Fabricating live test results or exposing API keys.
