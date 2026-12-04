# Phase 19A — Regression recovery (F9)

**Status: VERIFIED for offline regression.** Worktree baseline was branch `main`, commit `1c6403559929a1548e3cfbc77d090f094d664f30`, with uncommitted Phase 17/18 work already present. That work and the Phase 17/18 artifacts were preserved. No commit or push was made.

## Acceptance matrix

| Requirement | Status | Evidence |
|---|---|---|
| R1 deterministic test dependencies | VERIFIED | Callback reliability fixture injects fake runtime, research service, limiter and deterministic response. Provider resilience integration injects a fake enricher. |
| R2 offline network isolation | VERIFIED for guarded Python transports and Playwright | Autouse guard replaces URL opening, synthetic DNS, `connect`, `connect_ex`, UDP `sendto`, and `sendmsg` where available; an unswallowable sentinel makes unexpected attempts fail. Offline tests block real Playwright browser launch; mocked launcher test is separately marked. |
| R3 lifecycle cleanup | VERIFIED for test-owned integration resources | Callback fixture closes bot/FSM resources and clears filter timers, active job/page state; final integration suite has no subprocess transport warnings. Other tests use injected mocks or owned-runtime shutdown. |
| R4 regression compatibility | VERIFIED by full suites | Hackathon pre-search tests and all category route tests pass; provider resilience and cancellation/shutdown suites pass. No application logic changed in this F9 task. |
| R5 reproducible gate / live separation | VERIFIED | 28 unit modules + 13 integration modules; 209 unit passed, 1 platform-specific skip, and 96 integration passed. No tests are currently marked `live_acceptance`; marker is registered for intentional future live acceptance. Offline guard applies to all unmarked tests. |

## Root cause and changes

F9 originated in dispatcher callback tests that had no runtime and therefore fell through to the global research service. That path could scrape sources, start Playwright, and invoke enrichment. Test fixtures now inject deterministic dependencies and own cleanup. The first network guard did not intercept asyncio’s `connect_ex` calls and could not constrain Chromium’s child process. The guard now covers `connect_ex` and UDP sends and prevents real Playwright launch for offline tests. A custom `BaseException` sentinel prevents ordinary retry/error handlers from swallowing a blocked-network failure.

One attempted full integration run failed because the browser-launch guard also blocked a test whose Playwright launcher is deliberately mocked to simulate a missing executable. Root cause was overly broad fixture interception. The test now carries `mock_browser_process`; only the process-launch guard is bypassed for that test, while DNS/socket network guards remain in effect. Targeted and full integration reruns passed.

## Changed files

- `tests/conftest.py` — deterministic DNS and fail-fast offline transport/browser guards.
- `tests/unit/test_network_isolation.py` — verifies TCP `connect_ex`, UDP send and Chromium launch blocks.
- `tests/integration/test_provider_resilience.py` — classifies the existing simulated Playwright launcher test.
- `pytest.ini` — registers live-acceptance and mocked-browser markers.
- This execution report and existing Phase 19 state/memory records.

## Verification evidence

Commands (run separately; 90-second maximum per suite):

```powershell
python -m pytest tests/unit -q -p no:cacheprovider
python -m pytest tests/integration -q --durations=15 -p no:cacheprovider
python -m compileall -q app tests
git diff --check
```

For the recorded run, each pytest command was launched with PowerShell `Start-Process`; `WaitForExit(90000)` was used and the process was terminated with a failure if it exceeded 90 seconds.

- Focused isolation + callback suite: **13 passed in 14.02s**.
- Final complete unit suite: **209 passed, 1 skipped in 15.47s** (Windows lacks the socket `sendmsg` method used by that test).
- Final complete integration suite: **96 passed in 16.75s**.
- During remediation, an integration attempt had **1 failed / 92 passed** due to the mocked-browser classification issue above. The focused correction and final suite both passed.
- No provider credentials were used and no test was marked `live_acceptance`.
- Phase 18 compatibility evidence: `tests/integration/test_hackathon_presearch.py` passes within the final integration suite, including confirmation gating and other-category behavior; `tests/unit/test_hackathon_preferences.py` passes within the final unit suite.

## Before / after

- Before remediation, the callback test fixture omitted a runtime, allowing the callbacks to fall through to the global research service. This was the F9 root cause identified in the existing audit evidence. Baseline full-suite counts were not captured at the start of this recovery, so no before-count is claimed.
- After remediation, callback and network-isolation tests pass, and the bounded full offline regression gate passes (209 unit + 96 integration, with one platform-specific skip). One intermediate integration run failed only because the guard blocked a mocked browser launcher; the marker correction and final rerun passed.

## Limits and unknowns

- This is offline regression evidence, not live Telegram or public-source acceptance.
- The marker-based browser mock exception relies on the marked test continuing to mock its launcher; outbound network calls remain blocked there.
- Python socket APIs used by standard asyncio/aiohttp/HTTP clients are guarded. Arbitrary future native subprocess transports must receive an explicit offline guard before use in tests.
- Suite runs were observed below the 90-second bound; there is no repository-wide subprocess timeout plugin.

## Next executable work

Continue with the next approved Phase 19 requirement. Keep production acceptance (live Telegram/public sources) separately identified and opt-in. Do not implement unrelated F1–F8/F10 work as part of F9.
