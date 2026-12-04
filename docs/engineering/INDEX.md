# Engineering Knowledge Index

Load `AGENTS.md` first. This index is the routing layer; the engineering rules below are on-demand references, not extra always-loaded instruction files.

| Document | Source-of-truth scope | Load when | Status |
|---|---|---|---|
| [architecture.md](architecture.md) | Implemented component boundaries and data flow | Any architecture, pipeline, platform, or runtime change | Source inspected; legacy `docs/architecture.md` is superseded |
| [code-style.md](code-style.md) | Local Python and change conventions | Before implementation or review | Derived from current code |
| [testing.md](testing.md) | Test workflow and verification bar | Any code or test change | Current offline gate evidence through Phase 19 |
| [security.md](security.md) | Security invariants and known gaps | Network, source, credential, evidence, user state changes | Current source plus Phase 17/19 evidence |
| [api-conventions.md](api-conventions.md) | AI provider routing and budget semantics | Provider, timeout, retry, or credential changes | PRD plus OS-020 source |
| [performance.md](performance.md) | Current bounded-work mechanisms and future ideas | Performance work only | Phase 23 metrics/benchmark baseline; future optimizations remain proposals |
| [reuse-and-optimization.md](reuse-and-optimization.md) | Public cache, singleflight, fingerprints, routing and budget settings | Phase 24/25 runtime work | Implemented and tested offline; browser/live gates remain open |
| [quota-policy.md](quota-policy.md) | Authenticated subscription and billing constraints | Any Codex work; referenced by AGENTS | Owner-approved, no pool isolation claim |
| [WORKFLOWS.md](WORKFLOWS.md) | Reusable task entry points and commands | Starting/resuming/review/release work | Uses native skills and scripts |

| [operations.md](operations.md) | Startup, conservative settings, incident/rollback and human acceptance | Operational/release work | Phase26/27; full release NO-GO |

## Source-of-truth ownership

- Current behavior: implementation under `app/` plus tests that exercise it.
- Product intent and acceptance: relevant `prd/OS-*.md`; a PRD may be stale, so confirm implementation.
- Latest verification and unresolved findings: the newest relevant report and `docs/loop-engineering/PHASE-*-EXECUTION-STATE.json`.
- Current concise project state: `PROJECT_MEMORY.md`.
- Historical phase reports remain historical evidence; do not rewrite them to match newer behavior.
- Root `docs/architecture.md` is retained for compatibility but replaced with a pointer to the source-verified engineering architecture.

## Task routing

| Task | Load |
|---|---|
| Feature implementation | `implement-feature` skill, relevant PRD, architecture, code-style, testing |
| Regression/failure | `regression-testing` skill, testing, relevant phase report, affected code |
| Security review | `security-audit` skill, security, source policy code and relevant findings |
| Performance | `performance-optimization` skill, performance, baseline data and affected path |
| Diff review | `code-review` skill, code-style, testing, security when applicable |
| Interrupted work | `context-recovery` skill, `PROJECT_MEMORY.md`, active phase state, `git status`, latest test evidence |
| Release readiness | `release-validation` skill, testing, security, current report/state, manual acceptance results |

Avoid bulk-loading all PRDs and historical reports. Follow citations from the active report into only the relevant evidence.
