---
name: implement-feature
description: Implement an authorized StayTuned feature with a minimal change, preserved behavior, and evidence-backed regression verification.
---

# Implement Feature

Use when adding or changing application behavior. Read the relevant PRD, architecture, existing handler/pipeline abstractions, and affected tests. Confirm actual code behavior rather than treating PRD completion claims as proof.

Define acceptance cases, including negative/unknown/error paths. Reuse current contracts and minimize module/dependency changes. Add or update tests without weakening existing assertions. Run focused tests first, then relevant unit/integration suites separately under bounded process time. Fix failures and rerun; record environment limits. Review scope and `git diff --check`; checkpoint phase state/report. See `docs/engineering/code-style.md`, `architecture.md`, `testing.md`, and `security.md` as relevant.

Done means required behavior and regression criteria are tested, documented if public behavior changed, and honestly reported with remaining unknowns. Do not commit/push unless requested.

**Completion criteria:** acceptance evidence is passing, relevant regressions are checked, and the active checkpoint/report states files, results and remaining limits.
