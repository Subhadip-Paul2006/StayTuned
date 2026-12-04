# Phase 20 — AI Agent Infrastructure and Context Engineering

**Status:** Complete for repository-supported infrastructure.  
**Date:** 2026-12-04  
**Branch / baseline:** `main` / `1c6403559929a1548e3cfbc77d090f094d664f30`  
**Release status:** This task does not change Phase 19's **NO-GO** release recommendation.

## Summary

Added a concise shared instruction layer, native Codex configuration, project skills and specialist definitions, deterministic validation and regression scripts, source-derived engineering references, and recoverable Phase 20 state. Updated all active agent instructions to the owner-approved quota policy. No application logic was changed for Phase 20, and no commit or push was made.

## Previous and updated structure

Before this phase, the root had `AGENTS.md` and `GEMINI.md`; there was no `CLAUDE.md`, project-scoped skills, Codex project config or custom agent roles. Engineering context was spread across README, a legacy architecture document, project memory, PRDs, source and historical phase reports.

The new active layout is:

```text
AGENTS.md                         shared repository rules
CLAUDE.md / GEMINI.md             short tool-specific entry points
PLANS.md                          execution loop and recovery rules
PROJECT_MEMORY.md                 compact verified resume context
.agents/skills/<skill>/SKILL.md   eight reusable workflows
.codex/config.toml                supported project Codex settings and hook
.codex/agents/*.toml              five optional specialist roles
.codex/hooks/session_start.py     active Loop Engineering checkpoint context
docs/engineering/                 index and eight on-demand engineering references
docs/loop-engineering/            Phase 20 state and this report
scripts/                          infrastructure validator and bounded suite runner
```

The legacy `docs/architecture.md` now points to `docs/engineering/architecture.md`. Existing PRDs and Phase 17–19 reports remain intact. The ignored root `.loop-engineering-state.json` retains roadmap history and now points at Phase 20.

## Files created or updated

Updated root context: `AGENTS.md`, `GEMINI.md`, `README.md`, `PROJECT_MEMORY.md`, and `docs/architecture.md`; added `CLAUDE.md` and `PLANS.md`.

Added engineering references: `docs/engineering/INDEX.md`, `architecture.md`, `code-style.md`, `testing.md`, `security.md`, `api-conventions.md`, `performance.md`, `quota-policy.md`, and `WORKFLOWS.md`.

Added skills: `loop-engineering`, `implement-feature`, `regression-testing`, `security-audit`, `performance-optimization`, `code-review`, `context-recovery`, and `release-validation` under `.agents/skills/`.

Added native Codex roles: `implementation_engineer.toml`, `qa_regression_engineer.toml`, `security_auditor.toml`, `performance_engineer.toml`, and `code_reviewer.toml` under `.codex/agents/`.

Added `.codex/config.toml`, `.codex/hooks/session_start.py`, `scripts/validate_agent_infra.py`, `scripts/run_offline_regression.py`, `docs/loop-engineering/PHASE-20-EXECUTION-STATE.json`, and this report. Updated the ignored `.loop-engineering-state.json` checkpoint. No source under `app/` or tests was modified by this phase; those paths were already modified/untracked at Phase 20 start and are preserved.

## Configuration compatibility

- Codex CLI `0.173.0`: project `.codex/config.toml`, `[agents]`, role TOML files, and SessionStart hook follow the current official Codex configuration, subagent and hook formats. Local TOML parsing passed. A model session was not launched solely to exercise config loading.
- The SessionStart hook outputs the documented JSON `hookSpecificOutput.additionalContext` shape. Direct contract invocation passed. The CLI requires first-use hook trust review from `/hooks`; that interactive step remains outstanding.
- Claude Code `2.1.288`: `CLAUDE.md` is a concise entry point to shared `AGENTS.md` and the context index. Runtime loading was not tested in a Claude session.
- Gemini CLI was not found on PATH. `GEMINI.md` imports shared instructions with the documented `@./AGENTS.md` syntax; runtime loading could not be verified in this environment.
- Skills use `.agents/skills/<name>/SKILL.md` with `name` and `description` frontmatter plus task triggers, workflow and completion criteria. Specialist roles are optional; max concurrent Codex threads is capped at two.
- No unsupported MCP command or fake configuration was introduced. The SessionStart hook supplies only checkpoint context; detailed references load on demand through the index.

## Knowledge extracted

The documentation was reconciled against existing instructions, README, project memory, relevant OS PRDs (including OS-001, OS-012, OS-020 and OS-020B), the Phase 18 hackathon implementation report, Phase 19 execution records and current source/tests. It records the actual Telegram-only six-category interface, stateless in-memory request context, research/evidence pipeline, provider failover and credential rotation constraints, source access and URL protections, bounded work/cancellation, hackathon-only confirmation flow, and the distinction between offline tests and live/browser/manual acceptance. Planned, historical and unresolved claims are marked rather than promoted to verified behavior.

Phase 19 remains the release source of truth: NO-GO pending browser-rendered source compatibility and manual Telegram UI acceptance among its outstanding items. The current suite passing does not resolve those live release gaps.

## Quota policy

Replaced the strict five-hour-only instructions in root `AGENTS.md` and `GEMINI.md`; `CLAUDE.md`, `PROJECT_MEMORY.md`, and `docs/engineering/quota-policy.md` now consistently specify the owner-approved policy: use the existing authenticated Codex subscription, minimize total usage, do not select separate API billing or buy credits/resets, respect provider limits, acknowledge subscription use may count against both five-hour and weekly allowances, and do not repeatedly investigate quota mechanics. The repository notes that Markdown and hooks cannot technically isolate or enforce billing pools. This is an instruction policy, not a billing lock.

## Validation evidence

Commands run from `D:\telegram_Automation_Bot`:

```text
python scripts/validate_agent_infra.py
  Agent infrastructure validated: 8 skills, 5 Codex roles, config/hooks,
  entry points, Phase 20 JSON and local Markdown links.

python -m compileall -q scripts
  Passed.

python scripts/run_offline_regression.py
  Unit: 211 passed, 1 skipped in 16.74s; suite elapsed 21.58s.
  Integration: 96 passed in 14.72s; suite elapsed 19.07s.
  Both have a 90-second per-suite bound and completed successfully.

git diff --check
  Passed; Git emitted only line-ending conversion warnings for working-copy
  files configured for CRLF.
```

The one skip is `tests/unit/test_network_isolation.py::test_offline_guard_blocks_non_loopback_udp_sendmsg`; rerunning it with `-rs` confirmed the reason is `socket.sendmsg is unavailable on this platform`. No test was removed, skipped by command-line selection, weakened or modified as part of Phase 20. The full verbose regression log was captured in the local temporary file `%TEMP%\staytuned-phase20-regression.log` during execution; it is not a repository artifact.

Directly invoked the hook with a SessionStart-shaped JSON payload; output parsed as JSON and included the latest active Phase state in `additionalContext`. `python -m compileall -q scripts` and the infrastructure validator passed after implementation.

## Context-loading approach

Root `AGENTS.md` stays under 150 lines and routes to a single engineering index. Claude and Gemini entry points are short; detailed security, architecture, API, performance and testing rules are loaded only when relevant. `PROJECT_MEMORY.md` holds a verified resume summary, while phase state and reports carry execution detail. Before/after word counts for root `AGENTS.md` plus `GEMINI.md` were 518 versus 439. Gemini imports AGENTS, so effective shared context includes both files; this raw disk reduction is not evidence of an equivalent prompt-token reduction. No token-savings claim is made.

## Limitations and unknowns

- Hook trust must be reviewed interactively through the Codex CLI `/hooks` command before its first run in a session.
- Codex config was syntax/schema-reviewed but not exercised by starting an interactive/model session. Claude and Gemini runtime loading were not exercised; Gemini CLI is absent.
- Offline regression does not prove live provider/search, Telegram, browser rendering, host networking or production acceptance. The Phase 19 manual checklist remains outstanding.
- The test run reflects the complete current worktree, including pre-existing uncommitted Phase 17–19 application/test work. This task made no application changes.
- Git displayed line-ending warnings for multiple existing working-copy files. `git diff --check` reported no whitespace errors.
- Project Markdown/config/hooks cannot enforce account-level quota selection or billing. Owner-approved behavior is documented without a fabricated isolation setting.

## Manual verification for future sessions

1. In Codex CLI at the repository root, inspect `.codex/config.toml` and run `/hooks`; review/trust the SessionStart hook if the CLI requests it.
2. Start a fresh Codex session from the root and confirm the startup context names the latest phase state and next unresolved requirement.
3. Open a fresh Claude Code session and confirm `CLAUDE.md` leads to `AGENTS.md` and `docs/engineering/INDEX.md`.
4. If Gemini CLI is installed later, open a fresh session and confirm `GEMINI.md` imports `AGENTS.md`.
5. For code changes, follow the targeted bounded checks in `docs/engineering/testing.md`; before release, separately complete the Phase 19 live/manual acceptance items.

## Future development sessions

Start with `PROJECT_MEMORY.md`, `git status --short --branch`, and the latest `docs/loop-engineering/PHASE-*-EXECUTION-STATE.json`. Read `docs/engineering/INDEX.md`, then load only the relevant reference, skill and source/test files. Choose the next unresolved item, define evidence, make the smallest scoped change, run bounded checks, inspect the diff and checkpoint the result. Keep application changes out of agent-infrastructure tasks. Do not infer release readiness from offline test success.

**Phase 20 recommendation:** Infrastructure mission complete within tested repository scope.  
**Product release recommendation:** **NO-GO** remains unchanged from Phase 19 until its live/browser/manual acceptance gaps are resolved.
