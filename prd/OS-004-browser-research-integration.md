---
id: OS-004
title: Browser Research Integration
status: completed
dependencies:
  - OS-001
priority: critical
phase: mvp
---

# OS-004: Browser Research Integration

## 1. Unique ID & Title
- **ID:** `OS-004`
- **Title:** Browser Research Integration

## 2. Dependencies
- **Upstream Dependencies:** `["OS-001"]`
- **Downstream Dependents:** `["OS-005"]`

## 3. Goals
Define and implement the stateless browser research abstraction, website-level error/timeout isolation, polite crawling limits, in-memory public-page HTML/text and link extraction, and independently testable Playwright fallback (`playwright_client.py`), while explicitly gating Obscura-specific integration (`obscura_client.py`) on verified POC evidence (`.test-artifacts/obscura/REPORT.md` and `summary.json`).

## 4. User Flows
1. **Static & JavaScript Page Fetch Flow (Engine Internal):**
   - Research pipeline requests a target public URL via the common browser adapter contract (`app/research/browser/`).
   - If Obscura is enabled and verified by POC evidence, `obscura_client.py` is attempted first with `OBSCURA_TIMEOUT_SECONDS` (default `45`); otherwise, or on Obscura unavailability/anti-bot failure when `PLAYWRIGHT_FALLBACK_ENABLED=true`, execution falls back to `playwright_client.py` with `PLAYWRIGHT_HEADLESS=true` and `PLAYWRIGHT_TIMEOUT_MS=30000`.
   - Page HTML/rendered DOM is parsed in memory (`app/research/parsers/`, `app/research/extractors/`) to extract visible text snippets and normalized candidate links (`app/utils/urls.py`), then raw HTML is discarded immediately.
2. **Site Failure / Timeout Isolation Flow:**
   - If one target site times out, returns HTTP 403/5xx, or serves malformed HTML, the browser layer returns an isolated per-source error result (`FETCH_TIMEOUT`, `FETCH_ERROR`, `BROWSER_UNAVAILABLE`) so remaining sources in the same research run continue unaffected.
3. **Unverified Obscura POC Flow (Current State):**
   - Because `.test-artifacts/obscura/REPORT.md` and `summary.json` do not exist (verified in Phase 00), Obscura-specific runtime integration remains `BLOCKED` / unverified; the system never claims Obscura works and relies on the common browser contract + Playwright fallback (plus mockable test transport).

## 5. Testable Acceptance Criteria
Every scope item maps directly to `PROJECT_MEMORY.md` §3 modules:
- **AC-004-1 (Common Browser Adapter Contract):** `app/research/browser/__init__.py` and `app/research/fetchers/__init__.py` define a minimal, platform-agnostic async browser/fetcher interface returning an in-memory `FetchedPage` result (final URL, status/ok flag, extracted text, extracted links, engine used, categorized error code) with explicit close/cleanup support.
- **AC-004-2 (Obscura Integration Gating):** `app/research/browser/obscura_client.py` implements the adapter interface cleanly **only** to report unavailable/blocked or guard against unverified execution until verified POC evidence exists in `.test-artifacts/obscura/REPORT.md` and `summary.json` (and binary exists at `OBSCURA_BINARY_PATH`). Must NOT claim Obscura works without a successful real POC test, and must NOT install the third-party Obscura Antigravity plugin.
- **AC-004-3 (Playwright Fallback):** `app/research/browser/playwright_client.py` implements headless Chromium fetching via `playwright.async_api` respecting `PLAYWRIGHT_FALLBACK_ENABLED`, `PLAYWRIGHT_HEADLESS`, and `PLAYWRIGHT_TIMEOUT_MS`, with injectable browser/launcher hooks for unit testing when Playwright or Chromium binaries are absent.
- **AC-004-4 (Public-Page Content Extraction):** `app/research/parsers/__init__.py` and `app/research/extractors/__init__.py` extract clean visible text, titles, metadata, and date-bearing sections from public HTML in volatile memory only, tolerating malformed/empty HTML without raising unhandled exceptions.
- **AC-004-5 (JavaScript-Rendered Page Support):** Browser fallback awaits rendered DOM content (for `parser_type: javascript_rendered` sources such as Unstop in `app/sources/default_sources.yaml`) within `PLAYWRIGHT_TIMEOUT_MS` before extracting text and links.
- **AC-004-6 (Link Extraction):** Extracts and normalizes candidate opportunity links (resolving relative URLs against final page URL via `app/utils/urls.py`, filtering non-HTTP(S) schemes and duplicate links within the page).
- **AC-004-7 (Timeouts & Website-Level Error Isolation):** Enforces `RESEARCH_REQUEST_TIMEOUT_SECONDS` (30s), `OBSCURA_TIMEOUT_SECONDS` (45s), and `PLAYWRIGHT_TIMEOUT_MS` (30000ms); browser/network/parse errors on one URL return structured per-source failure results without aborting sibling sources.
- **AC-004-8 (Responsible Crawling Limits & Cleanup):** Enforces `RESEARCH_DELAY_BETWEEN_REQUESTS_SECONDS` (default `2`), per-source `rate_limit_delay_seconds`, `RESEARCH_MAX_CONCURRENT_SOURCES` (default `3`), and `RESEARCH_MAX_PAGES_PER_SOURCE` (default `10`), and invokes `app/runtime/cleanup.py` to close browser contexts/pages and delete any temporary browser cache files immediately after each request.

## 6. Architecture Requirements
- Obscura primary (`obscura_client.py`) **blocked/pending verified POC evidence**; Playwright fallback (`playwright_client.py`) independently testable and mockable.
- Zero persistent HTML snapshots, DOM dumps, cookies, or browser profiles (`PERSIST_RESEARCH_RESULTS=false`, ephemeral incognito/fresh browser context per request).
- Reuses `beautifulsoup4` / `lxml` (already installed) or stdlib HTML parsing and `app/utils/urls.py` without inventing redundant parser frameworks.

## 7. Privacy and Security Requirements
- **Rule 9 Compliance:** Raw HTML and DOM snapshots exist solely in RAM during parsing and are cleared before returning/completing cleanup.
- **No Obscura Plugin Install:** Never install third-party Obscura Antigravity plugins.
- **SSRF & Scheme Guard:** Reject `file://`, `javascript:`, `data:`, and unsafe local/metadata endpoints when validating user-supplied ephemeral URLs before launching browser navigation.
- **Privacy-Safe Logging:** Log only source ID/generic fetch outcome (`FETCH_OK`, `FETCH_TIMEOUT`, `OBSCURA_BLOCKED_PENDING_POC`); never log user queries or full scraped page text.

## 8. Error Handling
- Missing `obscura` binary or absent `.test-artifacts/obscura/{REPORT.md,summary.json}` returns `OBSCURA_UNVERIFIED` / `OBSCURA_UNAVAILABLE` and triggers Playwright fallback if `PLAYWRIGHT_FALLBACK_ENABLED=true`.
- Missing `playwright` package or Chromium browser executable returns a clear categorized `PLAYWRIGHT_UNAVAILABLE` error cleanly without crashing the bot process.
- Malformed HTML, empty bodies, non-200 responses, and navigation timeouts isolate to the failing source URL.

## 9. Testing Requirements
- Unit tests under `tests/unit/` (using mocked Playwright page/browser objects and HTML fixtures — no live network or Obscura binary required):
  - Adapter contract tests for success, timeout, anti-bot/HTTP error, and fallback routing from unavailable Obscura to Playwright.
  - Malformed/empty HTML parsing and relative-to-absolute link extraction edge cases.
  - Responsible crawling limit enforcement (`RESEARCH_MAX_PAGES_PER_SOURCE`, delay pacing, concurrency cap).
  - Browser context/temporary cache cleanup verification on both success and exception paths.
- Obscura live integration tests explicitly marked `BLOCKED` pending `.test-artifacts/obscura/REPORT.md` and `summary.json`.

## 10. Out-of-Scope Items
- Installing the Obscura Antigravity plugin or claiming Obscura works without verified POC evidence.
- Authenticated scraping, credentialed logins, or CAPTCHA-bypass services.
- Persistent HTML snapshot archiving, S3/EFS storage, or scheduled background crawling.
- Full Playwright browser installation on systems where not provisioned during unit-test runs (mocked fallback tests must pass offline).
