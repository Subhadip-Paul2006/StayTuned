# Phase 19E — Regression verification and self-review

Status: **Automated offline suites pass; acceptance is partial due unresolved security/evidence criteria.**

## Inventory and commands

Inventory: 28 unit test modules and 13 integration test modules. Latest suites contain 212 collected unit tests (211 passed, 1 Windows API-specific skip) and 96 integration tests (all passed).

Environment: optional provider key variables were set empty for the complete suite runs; the autouse test network guard blocks unexpected outbound HTTP/socket access. No live search or AI API calls were intended.

- `python -m pytest tests/unit -v` under a PowerShell `WaitForExit(90000)` process bound — **211 passed, 1 skipped in 16.89s**, exit 0.
- `python -m pytest tests/integration -v` under a PowerShell `WaitForExit(90000)` process bound — **96 passed in 16.22s**, exit 0.
- `python -m compileall -q app tests` — **passed**.
- `git diff --check` — **passed** (Git emitted line-ending normalization warnings only).

Final integration run emitted no warnings. Earlier runs exposed stale transport mocks, post-cleanup context assertions and an unmanaged metadata-enrichment fixture; those mocks now target the active opener, context assertions snapshot values during the service call, and provider enrichment is injected in the source-isolation case. Full suites were rerun and passed.

The latest unit and integration suites each completed inside the 90-second process bound. The previous stalled integration symptom did not recur in the final run.

## Acceptance review

Affected files span the 19A-D implementation and tests. Final verification specifically covers `tests/unit/test_network_pinning.py`, `tests/unit/test_evidence_validator.py`, `tests/integration/test_callback_reliability_and_shutdown.py`, `tests/integration/test_hackathon_presearch.py`, and custom URL lifecycle/provider fixtures.

- Phase 18 pre-search tests pass, including no work before confirmation, duplicate start isolation, expiry, dispatcher confirmation and early/final filtering.
- Remaining five categories retain immediate research route coverage in the Phase 18 integration test.
- Offline provider calls were disabled and unexpected Python socket/urlopen access is guarded. This is not proof that every third-party native transport is intercepted.
- F1 is resolved for enabled HTTP paths by pinning connections to checked numeric DNS answers; controlled live public URLs succeeded. Hostname-based Playwright remains disabled, so browser-only compatibility is unverified.
- F2 custom URL lifecycle tests cover runtime admission, timeout, cancellation and application shutdown cleanup. F4 source restrictions and conservative custom authority are verified in controlled tests.
- F3 remains partial: event-scoped evidence, date/financial semantic cues, future-deadline/open separation, local date-only boundaries, timezone parsing, ambiguous local-time rejection and conservative field conflicts are implemented. Groq claims now require accessed safe/policy-allowed cited URLs and field-level evidence validation; broader taxonomy and ProviderManager provenance remain unverified.
- F9 dispatcher isolation is verified in tests; the final suite had no subprocess shutdown warnings.

Next: verify browser-rendered public-source compatibility without weakening DNS pinning, then complete manual Telegram acceptance and remaining provider-specific provenance cases before release consideration.
