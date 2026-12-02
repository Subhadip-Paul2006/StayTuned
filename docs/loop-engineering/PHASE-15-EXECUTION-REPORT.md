# Phase 15 Execution Report — OS-019 Devfolio Metadata Recovery, Compliant Source Resilience & Opportunity-Type-Aware Formatting

**Phase:** Phase 15 (`OS-019`)  
**Status:** Completed (`198/198` Automated Tests Passed + Live Devfolio & Multi-Category Verification Passed)  
**Date:** December 2, 2026

---

## 1. Changes Implemented

1. **Devfolio `Happening` & Organiser Metadata (`app/research/extractors/detail_page.py`):**
   - Added space-separated `Happening <City>, <Country>` extraction (without requiring a colon and stopping cleanly at sentence boundaries) so `Happening Challakere Rural, India` populates `location` independently of `title`.
   - Never infers `Offline` mode merely from city/country strings in plain text.
2. **Opportunity-Type-Aware Model & Telegram Formatter (`app/opportunities/enums.py`, `app/platforms/common/response_models.py`, `app/research/extractors/adapters.py`, `app/platforms/telegram/formatters/response_formatter.py`, `app/research/orchestrator.py`):**
   - Added `FieldVerificationStatus.NOT_APPLICABLE` and `OpportunityItem` fields (`opportunity_subtype`, `grant_amount`, `eligibility`, `geography`, `application_channel`).
   - Updated `UKRIInnovateUKExtractor` to set `participation_mode="Not applicable"`, `location="Not applicable"`, `prize_pool="Unknown"`, and `grant_amount` (preserving `£` amounts).
   - Updated `format_opportunity_card()` to render grant/funding opportunities with `🏷 Type:`, `💰 Funding Available:`, `🌍 Eligible Location:`, `👥 Eligibility:`, `📅 Application Deadline:`, and `🖥 Application:`, omitting `Mode:` and `Prize Pool:`.
3. **Compliant Source Classification & Host-Level Circuit Breaker (`app/sources/default_sources.yaml`, `app/research/fetchers/__init__.py`, `tests/unit/test_sources_registry.py`):**
   - Reclassified `devpost` (ToS §4 restriction) and `ethglobal` (WAF 403) as `DISCOVERY_ONLY` so they are never auto-scraped (`41` auto-fetchable, `4` discovery-only, `3` manual-link-only, `1` sunset).
   - Added `PageFetcher._blocked_hosts` and `_stale_urls` guards: HTTP 403 immediately skips Playwright fallback and blocks repeat requests to the same origin within the job/fetcher lifecycle.
4. **Weak-CTA Verification Guard & Unified AI Counter (`app/freshness/checker.py`, `app/research/extractors/adapters.py`, `app/research/orchestrator.py`):**
   - Added `is_generic_cta_title()` to reject generic CTA strings (`"APPLY NOW FOR OPEN CHALLENGE"`, `"Apply Now"`, etc.) from becoming `VERIFIED_OPEN`.
   - Combined Gemini + Groq calls into `ResearchResponse.ai_requests_made` (`ai_reqs`).

---

## 2. Verification Record

### A. Automated Test Suite (`[MOCKED]`)
- `python -m pytest tests/unit tests/integration -p no:cacheprovider -v`: **198 passed, 0 failed in `28.22s`** (including 8 new tests in `tests/unit/test_os019_metadata_and_resilience.py` and updated `tests/unit/test_sources_registry.py`).

### B. Controlled Live Verification (`[LIVE]`, `.venv\Scripts\python.exe`, Deterministic Mode)
- **ABHYUDAYA 2026** (`https://abhyudaya.devfolio.co/`, HTTP `200`, `http_lightweight`): `location='Challakere Rural, India'`, `mode='Offline'`, `fee='Free'`, `prize='Unknown'` (`Not disclosed`), `deadline='2026-12-03'`, `event='2026-12-05'..'2026-12-07'`.
- **Hack For Tomorrow 2026**:
  - Devfolio (`https://hft2026.devfolio.co/`, HTTP `200`): `location='Ernakulam, India'`, `mode='Offline'`, `fee='Free'`, `prize='$313'`, `deadline='2026-12-05'`, `event='2027-01-02'..'2027-01-03'`.
  - Official Organiser (`https://hft.excelmec.org/`, HTTP `200`): `prize='INR 30,000'`, `deadline='2026-12-05'`.
- **Category Runs (`ai_reqs=0`, `groq=0`, `devpost`/`ethglobal` excluded from auto-fetch with zero 403s):**
  - `hackathons`: `COMPLETED` in `32.71s`, `11` selected, `10` fetched, `1` blocked/timeout (`hackclub`), `105` parsed, **`40` verified** (`ABHYUDAYA 2026` card shows `Location: Challakere Rural, India`, `Fee: Free`, `Prize Pool: Not disclosed`).
  - `startup_opportunities`: `COMPLETED` in `47.28s`, `22` selected, `15` fetched, `5` blocked/timeout, `120` parsed, **`10` verified** (formatted with `Funding Available: £6 million`, no `Mode:` or `Prize Pool:`).
  - `grants`: `COMPLETED` in `40.65s`, `19` selected, `18` fetched, `1` blocked/timeout, `130` parsed, **`10` verified** (formatted with `Funding Available: £6 million`, `Eligible Location: United Kingdom`).
