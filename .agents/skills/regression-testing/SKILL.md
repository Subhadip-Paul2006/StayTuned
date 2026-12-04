---
name: regression-testing
description: Inventory and run StayTuned unit or integration tests, diagnose failures, and report reproducible bounded results.
---

# Regression Testing

Use for failing/stalled tests or a requested regression run. Read `docs/engineering/testing.md`, pytest config, affected fixtures, and latest relevant report. Inventory tests with pytest collection or `rg`; do not infer counts from README/history.

Run the narrow test first with verbose diagnostics. For full regression, run unit and integration separately using `python scripts/run_offline_regression.py` or exact bounded commands. Capture stdout/stderr, exit status and time. On timeout, identify the last-running test/resource and distinguish test harness, environment, and product failure. Inspect async tasks, fixtures, provider/network calls and cleanup. Never skip/delete/weaken tests. Fix only an authorized in-scope defect, then rerun the failing check and suites.

Record exact command, counts, skip reason, elapsed time, environment, failure evidence and unresolved items in the active phase report/state. A green offline run does not imply live/production verification.

**Completion criteria:** requested suites finish or their timeout/failure is root-caused and recorded; no test was weakened; the phase checkpoint contains reproducible evidence and the next action.
