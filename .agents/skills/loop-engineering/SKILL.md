---
name: loop-engineering
description: Start, continue, or checkpoint an autonomous StayTuned engineering phase using the repository's existing Loop Engineering state and evidence.
---

# Loop Engineering

Use for a new phase, multi-requirement task, or ongoing phase recovery. Read `PLANS.md`, `PROJECT_MEMORY.md`, the active phase state/report, and `git status` first. Then:

1. Select the next unresolved requirement and load only relevant PRD/source/rules.
2. Write acceptance evidence and dependencies into the active checkpoint before implementation.
3. Make the smallest change, test it, investigate failures and fix within bounded retries.
4. Review the diff and run relevant regression checks.
5. Persist changed files, exact commands/results, status, limitations and next action in the existing phase state/report; update memory only with concise verified current facts.
6. Continue to independent requirements unless explicitly stopped or actually blocked.

Completion requires evidence for every claimed `VERIFIED` item, no unrecorded blockers, a consistent checkpoint, and no accidental commit/push. See `docs/engineering/testing.md` and `docs/engineering/INDEX.md` as needed.

**Completion criteria:** all requirements are verified or honestly marked partial/blocked; state, report and memory agree on current phase and next action.
