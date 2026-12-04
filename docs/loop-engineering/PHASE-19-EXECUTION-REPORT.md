# Phase 19 — Autonomous engineering execution

**Release recommendation: NO-GO.** Outbound DNS rebinding is addressed for enabled transports, but global event-specific evidence acceptance and production acceptance remain incomplete. No commit or push was performed. Baseline: branch `main`, HEAD `1c6403559929a1548e3cfbc77d090f094d664f30`; existing uncommitted Phase 17/18 work was preserved.

## Overall completion

| Finding / subphase | Status | Summary |
|---|---|---|
| F9 / 19A test isolation | VERIFIED for offline regression | Dispatcher tests inject fakes; network and browser-launch guards cover supported transports; 211 unit and 96 integration tests pass (1 platform-specific unit skip). |
| F1 / 19B outbound URL security | PARTIAL | HTTP connects to pinned DNS answers and live catalog-approved public sources responded over HTTPS. Browser-rendered compatibility remains unverified because hostname Playwright requests fail closed. |
| F2 / 19C custom lifecycle | VERIFIED for tested runtime paths | Shared runtime service, admission/deadline controls, timeout, cancellation and shutdown cleanup have integration coverage. |
| F4 / 19C source policy | VERIFIED for tested catalog policy | Restricted/sunset hosts and subdomains are blocked; custom URLs do not receive official-organiser authority. |
| F3 / 19D evidence integrity | PARTIAL | Title-bound records, normalized date semantics, active open signals, timezone handling, conflicts and presentation checks are covered; broader taxonomy and all provider provenance paths remain unverified. |
| 19E regression | VERIFIED for offline suites | 211 unit passed, 1 platform-specific skip, and 96 integration passed; compileall, JSON validation and diff check pass. Release gate remains NO-GO due unresolved browser/Telegram acceptance and residual evidence coverage. |

## Implemented changes

- Callback reliability tests inject deterministic runtime/service and close owned resources rather than launching real research.
- Test-wide outbound network guard blocks urllib, synthetic DNS egress, socket connect/connect_ex, UDP sends, and unmocked Playwright launch. Live tests are explicitly marked; current live marker inventory is empty.
- URL validation fails closed on DNS errors and mixed public/private answers. HTTP connects to pinned numeric addresses while preserving HTTP Host/TLS hostname validation. A Python 3.13 `HTTPSHandler` incompatibility was found by the live probe and fixed by forwarding the configured SSL context. Playwright hostname navigation/subresources are disabled until Chromium resolver pinning is available.
- Custom URL handling requires the shared/injected service (no unmanaged fallback), uses runtime rate/task/deadline controls, returns timeout/error messages, cleans cancellation/error context and bounds in-memory pagination.
- Known restricted/sunset source policy is applied to custom sources; arbitrary URL authority is conservative.
- Evidence validation scopes facts to a title-bearing event excerpt, checks semantic date/financial cues and field citations, and no longer infers registration deadline from event end date.
- Groq enrichment requires a safe, policy-allowed, actually accessed citation URL, a verbatim title-bearing excerpt, and successful field-level validation before applying a claim or merging a conflict.
- Updated tests to mock the active HTTP opener and to snapshot ephemeral context before cleanup.

## Verification

Run on Windows/Python 3.13.15 with optional provider key environment variables empty:

- `python -m pytest tests/unit -v` — **211 passed, 1 skipped, 16.89s**.
- `python -m pytest tests/integration -v` — **96 passed, 16.22s**.
- `python -m compileall -q app tests` — passed.
- `git diff --check` — passed; line-ending normalization warnings only.
- Inventory: 28 unit modules, 13 integration modules, 308 collected tests (307 passed, 1 platform-specific skip).

Earlier integration runs exposed stale transport mocks, post-cleanup context assertions and an unmanaged metadata-enrichment fixture; root causes were corrected without removing or weakening assertions. Final complete suites passed with no warnings.

## Limitations / unknowns

- No production Telegram manual run was performed; the declared `aiogram` dependency is absent from the active Python environment. A missing-token bootstrap check using `scripts/run_bot.py` exited 0 without polling, while logging the missing-aiogram shutdown warning. A controlled live source probe fetched only catalog-approved public URLs over the pinned HTTP path: Devfolio 200/28 candidates/20 open or rolling after freshness, Startup India 200/14 candidates/all unknown status, NASA 200/10 candidates/all unknown status, MLH 200/0 candidates, and Unstop 200/0 candidates. These bounded probes did not call AI or search providers.
- Hostname-based Playwright is restricted until its internal resolver can be pinned. Dynamic source coverage may be reduced; browser-based live acceptance was not run.
- The network guard covers Python socket/urllib paths but cannot establish interception of every native/third-party transport.
- Broad taxonomy acceptance and every provider-specific provenance path remain incomplete.

## F10 documentation inconsistency noted

`README.md` still describes the historical 235-test Phase 16 count as the current test total and uses present-tense language for Phase 16 live checks. The current verified repository suite is 211 unit passed + 1 platform-specific skip and 96 integration passed. This inconsistency is recorded here; README-wide historical claims were not rewritten as part of Phase 19.

## Manual verification checklist

1. In Telegram, submit unsafe and public custom URLs; verify private/unresolved/restricted destinations are rejected and public URLs use the shared runtime path.
2. Cancel custom research and stop the bot during a job; verify no active task, browser/session or cached request resources remain.
3. Exercise each category, including Hybrid and mixed software/hardware events, unknown dates, timezone boundary dates, conflicts and event-end-only schema metadata.
4. Confirm Hackathon preferences still display defaults, edit in place, reject stale/repeated callbacks and produce no calls before Start Research.
5. Inspect representative results and source excerpts field by field; verify deadlines and open status are grounded in the same event's application evidence.

## Next implementation task

Verify browser-rendered public-source compatibility without weakening DNS pinning; perform manual Telegram acceptance when the declared aiogram dependency is available; broaden taxonomy and provider-specific provenance acceptance before release consideration.
