# OS-013 Live Source Health Matrix (43 Auto-Fetchable Sources)

- **Audit Date:** 2026-12-02
- **Total Auto-Fetchable Sources Tested:** 43
- **Summary Counts:** `ACCESSIBLE_AND_EXTRACTABLE`: 29, `ACCESSIBLE_BUT_NO_USEFUL_LISTING`: 2, `DNS_OR_NETWORK_ERROR`: 2, `HTTP_403_BLOCKED`: 6, `TIMEOUT`: 4

## Summary by Classification

| Classification | Count |
|---|---:|
| `ACCESSIBLE_AND_EXTRACTABLE` | 29 |
| `ACCESSIBLE_BUT_NO_USEFUL_LISTING` | 2 |
| `DNS_OR_NETWORK_ERROR` | 2 |
| `HTTP_403_BLOCKED` | 6 |
| `TIMEOUT` | 4 |

## Detailed Source Health Matrix

| # | Source ID | Category | Access Method | Classification | HTTP / Browser Result | Useful Content? | Official Link? | Main Limitation |
|---:|---|---|---|---|---|---|---|---|
| 1 | `devfolio` | `hackathons` | `PUBLIC_HTML` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (0.74s, HTTP, 74908 chars) | Yes | Yes | None |
| 2 | `hackculture` | `ideathons` | `PUBLIC_HTML` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (1.88s, HTTP, 33722 chars) | Yes | Yes | None |
| 3 | `hackindia` | `hackathons` | `PUBLIC_HTML` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (2.07s, HTTP, 74053 chars) | Yes | Yes | None |
| 4 | `unstop` | `hackathons` | `PLAYWRIGHT_PUBLIC` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (5.75s, Playwright, 45063 chars) | Yes | Yes | Requires Playwright JS rendering |
| 5 | `hack2skill` | `hackathons` | `PLAYWRIGHT_PUBLIC` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (11.63s, Playwright, 88420 chars) | Yes | Yes | Requires Playwright JS rendering |
| 6 | `devpost` | `hackathons` | `PUBLIC_HTML` | `HTTP_403_BLOCKED` | HTTP 403 (0.85s, HTTP, 4510 chars) | Yes | No | HTTP 403 Forbidden / WAF or anti-bot restriction |
| 7 | `mlh` | `hackathons` | `PUBLIC_HTML` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (9.44s, HTTP, 30329 chars) | Yes | Yes | None |
| 8 | `hackerearth` | `hackathons` | `PUBLIC_HTML` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (0.83s, HTTP, 31695 chars) | Yes | Yes | None |
| 9 | `ethglobal` | `hackathons` | `PUBLIC_HTML` | `HTTP_403_BLOCKED` | HTTP 403 (0.55s, HTTP, 4393 chars) | No | No | HTTP 403 Forbidden / WAF or anti-bot restriction |
| 10 | `dorahacks` | `hackathons` | `PLAYWRIGHT_PUBLIC` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (4.02s, Playwright, 210205 chars) | Yes | Yes | Requires Playwright JS rendering |
| 11 | `kaggle` | `competitions` | `PLAYWRIGHT_PUBLIC` | `ACCESSIBLE_BUT_NO_USEFUL_LISTING` | HTTP 200 (4.14s, Playwright, 11654 chars) | No | No | Accessible (text_len=11654), but low opportunity keyword signal (1 hits) |
| 12 | `aicrowd` | `competitions` | `PUBLIC_HTML` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (2.41s, HTTP, 31684 chars) | Yes | Yes | None |
| 13 | `hackclub` | `hackathons` | `OFFICIAL_API` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (31.05s, HTTP, 368753 chars) | Yes | Yes | None |
| 14 | `f6s_programs` | `startup_opportunities` | `PLAYWRIGHT_PUBLIC` | `HTTP_403_BLOCKED` | HTTP 403 (0.37s, HTTP, 1183 chars) | No | No | HTTP 403 Forbidden / WAF or anti-bot restriction |
| 15 | `startup_world_cup` | `startup_opportunities` | `PUBLIC_HTML` | `TIMEOUT` | No HTTP (31.07s, HTTP, 0 chars) | No | No | HTTP timeout (15s) |
| 16 | `hello_tomorrow` | `startup_opportunities` | `PUBLIC_HTML` | `TIMEOUT` | No HTTP (31.07s, HTTP, 0 chars) | No | No | HTTP timeout (15s) |
| 17 | `techstars` | `startup_opportunities` | `PLAYWRIGHT_PUBLIC` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (9.92s, Playwright, 100454 chars) | Yes | Yes | Requires Playwright JS rendering |
| 18 | `ycombinator` | `startup_opportunities` | `PUBLIC_HTML` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (1.92s, HTTP, 8448 chars) | Yes | Yes | None |
| 19 | `masschallenge` | `startup_opportunities` | `PUBLIC_HTML` | `DNS_OR_NETWORK_ERROR` | No HTTP (4.99s, HTTP, 0 chars) | No | No | HTTP client error: ServerDisconnectedError |
| 20 | `xprize` | `competitions` | `PUBLIC_HTML` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (1.28s, HTTP, 10512 chars) | Yes | Yes | None |
| 21 | `startup_india` | `startup_opportunities` | `PLAYWRIGHT_PUBLIC` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (13.45s, Playwright, 115748 chars) | Yes | Yes | Requires Playwright JS rendering |
| 22 | `ist_startup_funding` | `grants` | `PUBLIC_HTML` | `TIMEOUT` | No HTTP (15.78s, HTTP, 0 chars) | No | No | HTTP timeout (15s) |
| 23 | `dst_nidhi` | `grants` | `PUBLIC_HTML` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (7.91s, HTTP, 35788 chars) | Yes | Yes | None |
| 24 | `aim_gov` | `grants` | `PUBLIC_HTML` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (6.0s, HTTP, 14604 chars) | Yes | Yes | None |
| 25 | `idex_challenges` | `grants` | `PUBLIC_HTML` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (6.64s, HTTP, 18088 chars) | Yes | Yes | None |
| 26 | `birac_cfp` | `grants` | `PUBLIC_HTML` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (7.95s, HTTP, 54688 chars) | Yes | Yes | None |
| 27 | `innovate_india_mygov` | `ideathons` | `PUBLIC_HTML` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (7.34s, HTTP, 13511 chars) | Yes | Yes | None |
| 28 | `meity_startup_hub` | `grants` | `PLAYWRIGHT_PUBLIC` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (39.88s, Playwright, 238734 chars) | Yes | Yes | Requires Playwright JS rendering |
| 29 | `usagov_challenges` | `competitions` | `PUBLIC_HTML` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (3.52s, HTTP, 9398 chars) | Yes | Yes | None |
| 30 | `nasa_challenges` | `competitions` | `PUBLIC_HTML` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (1.35s, HTTP, 75241 chars) | Yes | Yes | None |
| 31 | `eic_europe` | `grants` | `PUBLIC_HTML` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (6.04s, HTTP, 24567 chars) | Yes | Yes | None |
| 32 | `ukri_innovate_uk` | `grants` | `PUBLIC_HTML` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (3.01s, HTTP, 11362 chars) | Yes | Yes | None |
| 33 | `startup_sg` | `grants` | `PLAYWRIGHT_PUBLIC` | `ACCESSIBLE_BUT_NO_USEFUL_LISTING` | HTTP 200 (10.93s, Playwright, 809 chars) | No | No | Accessible (text_len=809), but low opportunity keyword signal (1 hits) |
| 34 | `australia_business_grants` | `grants` | `PUBLIC_HTML` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (10.83s, Playwright, 13813 chars) | Yes | Yes | Requires Playwright JS rendering |
| 35 | `impact_canada` | `competitions` | `PUBLIC_HTML` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (15.29s, Playwright, 106256 chars) | Yes | Yes | Requires Playwright JS rendering |
| 36 | `japan_nedo_dtsu` | `grants` | `PUBLIC_HTML` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (1.82s, HTTP, 25287 chars) | Yes | Yes | None |
| 37 | `korea_kstartup` | `startup_opportunities` | `PUBLIC_HTML` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (1.81s, HTTP, 4528 chars) | Yes | Yes | None |
| 38 | `uae_hub71` | `startup_opportunities` | `PUBLIC_HTML` | `HTTP_403_BLOCKED` | HTTP 403 (0.46s, HTTP, 4524 chars) | Yes | No | HTTP 403 Forbidden / WAF or anti-bot restriction |
| 39 | `uae_mbrif` | `startup_opportunities` | `PUBLIC_HTML` | `TIMEOUT` | No HTTP (15.77s, HTTP, 0 chars) | No | No | HTTP timeout (15s) |
| 40 | `naukri` | `internships_ppo` | `PLAYWRIGHT_PUBLIC` | `HTTP_403_BLOCKED` | HTTP 403 (1.84s, Playwright, 26348 chars) | Yes | No | HTTP 403 Forbidden / WAF or anti-bot restriction |
| 41 | `internshala` | `internships_ppo` | `PUBLIC_HTML` | `DNS_OR_NETWORK_ERROR` | No HTTP (5.71s, HTTP, 0 chars) | No | No | HTTP client error: ClientResponseError |
| 42 | `aicte_internship` | `internships_ppo` | `PUBLIC_HTML` | `ACCESSIBLE_AND_EXTRACTABLE` | HTTP 200 (1.71s, HTTP, 58776 chars) | Yes | Yes | None |
| 43 | `niti_aayog_internship` | `internships_ppo` | `PUBLIC_HTML` | `HTTP_403_BLOCKED` | HTTP 403 (5.7s, HTTP, 5111 chars) | Yes | Yes | HTTP 403 Forbidden / WAF or anti-bot restriction |
