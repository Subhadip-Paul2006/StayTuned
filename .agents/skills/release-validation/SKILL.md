---
name: release-validation
description: Evaluate StayTuned release readiness from current tests, source policies, production assumptions, and explicit manual acceptance evidence.
---

# Release Validation

Use for a pre-release gate. Read active phase state/report, `docs/engineering/testing.md`, `security.md`, relevant PRDs, and current code. Re-run relevant automated suites under bounded time. Treat historical live claims and README counts as dated until reproduced.

Check all category paths, source restrictions, evidence/freshness, failover/deadlines, secret handling, user isolation, duplicate/cancellation behavior, cleanup, packaging/runtime startup, and manual acceptance. Separate verified, partial, blocked and unknown. Do not weaken tests to obtain GO.

Write an evidence-based report with reproducible commands/counts, severities, unresolved assumptions, manual checklist, and GO / CONDITIONAL GO / NO-GO recommendation. A release recommendation is not deployment authorization.

**Completion criteria:** every release gate is verified or explicitly partial/blocked, automated and manual evidence are separated, and the recommendation matches the open risks.
