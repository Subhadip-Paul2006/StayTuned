# Phase 19B — Outbound URL security

Status: **PARTIAL / release blocked**. Branch `main`, baseline commit `1c6403559929a1548e3cfbc77d090f094d664f30`.

| Requirement | Status | Evidence / limitation |
|---|---|---|
| B1 unresolved DNS fails closed | VERIFIED | `is_safe_url` rejects DNS resolution exceptions and any non-global answer; `test_unresolved_dns_is_rejected_fail_closed` passes. |
| B2 HTTP initial/redirect validation | VERIFIED | Redirect checks are followed by a connection that resolves and connects to a checked numeric IP while retaining Host/SNI. |
| B3 browser navigation/resources | VERIFIED by restriction | Playwright navigation and every subresource request reject hostnames; only explicit public IP literals are allowed until Chromium DNS can be pinned. |
| B4 DNS rebinding | VERIFIED for enabled paths | HTTP connection uses the checked numeric sockaddr. Playwright hostname navigation and hostname subresources are disabled, closing their TOCTOU path. |
| B5 custom/discovered destinations | VERIFIED | URL validation is applied at request admission and each HTTP redirect; custom/discovered URLs use the same fetcher. |
| B6 public compatibility | PARTIAL | Controlled live fetching worked for catalog-approved Devfolio, MLH, Unstop, Startup India and NASA URLs over the pinned HTTP transport. Devfolio yielded 28 deterministic candidates: 28 title/evidence validated, 20 freshness-open/rolling and 8 expired/upcoming. Startup India and NASA yielded 14 and 10 title/evidence-validated candidates, all `UNKNOWN_STATUS`; Unstop and MLH yielded no deterministic candidates. Hostname-based Playwright remains restricted, so browser-only compatibility is unverified. |
| B7 unsafe fallback | VERIFIED by restriction | Unsafe hostname browser fallback fails closed with `PLAYWRIGHT_DNS_PINNING_UNAVAILABLE`. |

Root cause: URL validation performed a DNS lookup before urllib/Chromium performed a separate connection-time lookup, leaving a rebinding window. HTTP now connects to a checked numeric address; Chromium hostname requests are restricted until its resolver can be pinned.

Changes: `app/utils/urls.py`, `app/research/fetchers/__init__.py`, `app/research/browser/playwright_client.py`, `app/sources/registry.py`, URL/source tests. DNS errors and mixed public/private answers fail closed; HTTP connects to a checked numeric IP; redirects are checked and pinned at connect; hostname-based Playwright is disabled because its resolver cannot be pinned. Known restricted custom hosts are rejected. No internal/metadata endpoint was contacted.

Affected files include `tests/unit/test_network_pinning.py`, `tests/unit/test_utils.py`, `tests/integration/test_os008_validation.py`, and `tests/integration/test_provider_resilience.py`.

Test evidence: synthetic mixed-answer, pinned HTTP/HTTPS socket, TLS hostname preservation, Python 3.13 HTTPSHandler compatibility and Playwright URL restriction tests passed. A live static-HTTP probe used only catalog-approved public URLs and no AI/search APIs; see B6. The probe exposed `_check_hostname` access that fails on Python 3.13; `_PinnedHTTPSHandler` now forwards the configured SSL context, preserving hostname validation. Final full bounded suites: 209 unit passed, 1 platform-specific skip, and 96 integration passed.

Remaining limitation: hostname-based Playwright fallback cannot be used until Chromium connection-time pinning is implemented. Live static source access was verified for the listed catalog entries, but browser-rendered compatibility and manual Telegram acceptance remain unverified. Next: perform browser transport design/acceptance without bypassing DNS pinning, then manual Telegram verification when credentials are available.
