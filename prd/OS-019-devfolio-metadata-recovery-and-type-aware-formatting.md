---
id: OS-019
title: Devfolio Metadata Recovery, Compliant Source Resilience & Opportunity-Type-Aware Formatting
status: completed
dependencies:
  - OS-018
priority: critical
phase: devfolio_metadata_recovery_and_type_aware_formatting
---

# OS-019: Devfolio Metadata Recovery, Compliant Source Resilience & Opportunity-Type-Aware Formatting

## 1. Objective
Resolve remaining data-quality, source-access compliance, and opportunity-type formatting issues:
1. Extract Devfolio `Happening` locations cleanly without colon dependency or title contamination, and without inferring `Offline` mode solely from city/country text.
2. Separate event vs. grant/funding data models and Telegram formatting (`NOT_APPLICABLE` mode, `Funding Available` instead of `Prize Pool`, `Application` channel).
3. Enforce ToS/WAF compliance for `devpost` and `ethglobal` (`DISCOVERY_ONLY`) and add a host-level HTTP 403 circuit breaker + stale 404 guard in `PageFetcher` (never falling back to Playwright on 403).
4. Reject generic CTA titles (e.g., `"APPLY NOW FOR OPEN CHALLENGE"`) in `FreshnessChecker` and `SemanticListingExtractor`.
5. Track Gemini + Groq calls together in `ai_requests_made` (`ai_reqs`) and preserve deterministic-first default execution.
