---
name: code-review
description: Review a StayTuned working diff for correctness, scope, security, lifecycle safety, and missing regression coverage without editing it.
---

# Code Review

Use for review requests or a final self-review. Inspect branch, HEAD, full `git status`, and diff including untracked files relevant to the task. Read rules for affected areas and trace changed code to callers/tests.

Prioritize concrete defects: behavior regressions, evidence/source policy bypass, user cross-talk, unbounded work, cancellation leaks, secret exposure, unsafe configuration, test gaps, and accidental unrelated edits. Verify claims with local source/tests where possible. Do not modify the code during review.

Return findings first with severity, path/line, impact and reproduction. Separate findings from unknowns and positive checks. If no findings, say so and state what you could not verify.

**Completion criteria:** the relevant diff is inspected, actionable findings are prioritized, and review coverage/limits are explicit; no file was changed.
