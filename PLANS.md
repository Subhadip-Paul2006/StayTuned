# Loop Engineering Plan and Checkpoint Protocol

## State ownership

- There is one active phase at a time. `docs/loop-engineering/PHASE-<N>-EXECUTION-STATE.json` is the requirement-level checkpoint; its matching execution report records narrative evidence and blockers.
- `.loop-engineering-state.json` is the roadmap summary for current phase/legacy PRD queue. Keep it consistent with the active phase state without rewriting historical phase files.
- `PROJECT_MEMORY.md` is a concise verified resume summary, not a second task tracker. Historical details belong in reports/PRDs.
- Do not create another tracker when a current phase state exists. Do not claim full phase completion if requirements remain partial or blocked.

## Required implementation loop

1. Read the phase checkpoint and current `git status`/branch/HEAD before edits.
2. Select the next unresolved requirement whose dependencies are met; preserve prior changes and identify files owned by other active work before touching them.
3. Load only the relevant docs and source. State acceptance evidence and baseline.
4. Implement the smallest cohesive change; keep state/report current during multi-stage work.
5. Run targeted tests and deterministic validation with bounded processes.
6. Investigate failure root cause; classify environment versus application behavior; correct only within scope.
7. Repeat the failed check (bounded retries; do not skip/weaken tests).
8. Run relevant regression suites, inspect diff and verify references/configuration.
9. Persist requirement statuses, changed files, exact commands/outcomes, limitations and next executable action.
10. Continue to the next independent requirement. On a real blocker, record it and proceed with independent requirements.

## Status vocabulary

Use `NOT_STARTED`, `IN_PROGRESS`, `VERIFIED`, `PARTIAL`, or `BLOCKED`. `VERIFIED` requires a linked reproducible check. `PARTIAL` means some acceptance remains unproven; list it. `BLOCKED` identifies an external condition and the next action when it clears.

## Checkpoint cadence

Checkpoint after initial inspection, each requirement group, before any long/bounded suite, after each verification result, before a task is interrupted, and at completion. Keep checkpoints concise: phase/id, branch/commit, worktree note, requirement status, files, commands/results, blocker, next action. Do not overwrite or discard existing state.
