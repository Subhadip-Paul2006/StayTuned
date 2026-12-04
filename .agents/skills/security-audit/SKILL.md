---
name: security-audit
description: Audit StayTuned source access, URL handling, credentials, user isolation, runtime lifecycle, or evidence integrity with safe reproductions.
---

# Security Audit

Use for security/reliability reviews. Read `docs/engineering/security.md`, the relevant PRD/Phase 17 or Phase 19 finding, implementation path, and tests. Treat source restrictions and the stateless boundary as hard constraints.

Trace the flow end to end. Reproduce with deterministic controlled fixtures; do not probe restricted services or expose secrets. Classify severity and distinguish tested paths from assumptions. Propose or implement only the explicitly authorized minimal fix. Add adversarial and positive controls, verify relevant unit/integration paths, and inspect cleanup/fail-closed behavior.

Report evidence, affected files, severity, fix, test command/outcome, residual gaps and manual checks. Do not claim broad enforcement from one transport/test guard.

**Completion criteria:** each audited requirement is verified, partial, or blocked with evidence; risks and residual unknowns are documented; authorized fixes have regression evidence.
