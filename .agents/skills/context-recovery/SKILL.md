---
name: context-recovery
description: Resume an interrupted StayTuned task from verified checkpoints without repeating completed implementation or tests.
---

# Context Recovery

Use after interruption, compaction, or session handoff. Read in this order: `PROJECT_MEMORY.md`, active `PHASE-*-EXECUTION-STATE.json`, matching report, `git status --short --branch`, HEAD and latest relevant test evidence. Check for active agents/processes before touching shared files.

Compare checkpoint claims with current code/diff. Resume at the first unresolved requirement; do not redo completed work unless its evidence is stale or code changed. Preserve all user changes. If checkpoint is contradictory, reconcile from source and reproducible results, documenting uncertainty. Continue independent work if one optional item is blocked.

Before another likely interruption, update state/report with requirement, status, files, verification, blocker, and next exact action. Do not commit/push unless requested.

**Completion criteria:** resume point comes from current state plus verified code/test evidence, already-complete work is not repeated, and the next action/blocker is checkpointed.
