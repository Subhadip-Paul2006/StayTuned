# StayTuned — Project Instructions

## Identity

StayTuned (older code/docs: Opportunity Scout) is a Python 3.13 asyncio Telegram research bot covering six opportunity categories. Telegram is implemented; Discord is scaffold/planned. The app is stateless and stores request data only in memory.

## Non-negotiable boundaries

- Preserve no-database/no-Redis architecture, category and user isolation, evidence/freshness checks, source access restrictions, provider failover, bounded work, cancellation and cleanup.
- No Discord runtime, AWS deployment, database, new external service or speculative application feature without a separate task.
- Do not bypass URL protections, source terms/robots/auth/CAPTCHA, sandboxing or provider limits. Never expose credentials or sensitive request data.
- Keep changes minimal; preserve all pre-existing/uncommitted work. Do not commit/push unless requested.

## Quota and billing

Follow [quota-policy.md](docs/engineering/quota-policy.md): use the authenticated Codex subscription, minimize allowance, no API billing/credits/resets, respect enforced limits. Usage may count against both five-hour and weekly allowances. No pool-isolation setting is supported; do not invent one or repeatedly check balances.

## Work loop

Follow [PLANS.md](PLANS.md) and the `loop-engineering` skill: read the active checkpoint and Git state; select the next unresolved requirement; load only relevant context; define acceptance evidence; implement the smallest change; run targeted bounded checks; diagnose/fix/retest; review the diff; checkpoint verified results and continue. Never mark unverified work complete.

## Context routing

Use [the engineering index](docs/engineering/INDEX.md) to select detailed rules. Start with `PROJECT_MEMORY.md` and the active `docs/loop-engineering/PHASE-*-EXECUTION-STATE.json`. Do not bulk-load historical reports/PRDs. Source and reproducible current tests outrank stale completion claims; label planned, historical, live and manual evidence correctly.

## Quality and security

- Python/async conventions: [code-style.md](docs/engineering/code-style.md). Test isolation, bounds and cleanup: [testing.md](docs/engineering/testing.md).
- Source/URL, credential, isolation and evidence requirements: [security.md](docs/engineering/security.md). AI API routing: [api-conventions.md](docs/engineering/api-conventions.md).
- Use deterministic offline fixtures. Run focused tests first, then relevant unit and integration suites separately under finite process bounds. Do not skip/delete/weaken tests to force a pass.
- Validate changed docs/config/scripts, review the complete task diff, and run `git diff --check`. Offline tests do not prove live or production behavior.

## Skills and specialists

Use matching project skills under `.agents/skills/`. Codex specialists under `.codex/agents/` are optional and inherit parent permissions; default to one agent and delegate only independent work with clear benefit. Session-start hook is under `.codex/` and requires hook trust review.

## Handoff

Report changes, exact checks/results, limitations and checkpoint paths. State unknowns plainly. Never claim manual/live/production verification unless performed.
