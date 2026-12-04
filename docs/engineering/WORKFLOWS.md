# Reusable Agent Workflows

Codex Skills are available from `.agents/skills/`. Claude Code and Gemini CLI have different native command systems; no fake universal slash-command registration is used. Use the matching skill/workflow by intent.

| Operation | Workflow |
|---|---|
| Start a phase | `$loop-engineering`: inspect active state/status, choose next requirement, establish evidence, checkpoint |
| Implement a feature | `$implement-feature`: read relevant PRD/code, minimal change, targeted tests, regression check |
| Resume interrupted work | `$context-recovery`: state → memory → git state → latest report/evidence; do not repeat completed work |
| Targeted test | `$regression-testing` with a module/node id; bounded process and diagnostics |
| Offline regression | `python scripts/run_offline_regression.py` (unit then integration, separate 90-second bounds) |
| Diff review | `$code-review`: scope, correctness, security, cleanup, test coverage |
| Security review | `$security-audit`: controlled reproducer, policy check, minimal remediation proposal, regression evidence |
| Performance work | `$performance-optimization`: baseline → single bottleneck → incremental change → comparable measurement |
| Report and checkpoint | `$loop-engineering`; update current phase report and state, then `PROJECT_MEMORY.md` |
| Release readiness | `$release-validation`: all release gates, automated evidence, manual checks, risks, recommendation |
| Infrastructure validation | `python scripts/validate_agent_infra.py`; also `git diff --check` |

PowerShell bounded regression runner:

```powershell
python scripts/run_offline_regression.py
```

The runner prints exact per-suite commands, bounds each suite to 90 seconds, captures stdout/stderr in temporary files, and returns nonzero on timeout or test failure. It does not change test selection or environment policy. For opt-in external/live tests, use the project’s explicit marker and a separate reviewed command; do not add them to the offline runner.

Codex native project hooks are configured in `.codex/config.toml`. First use requires reviewing/trusting the exact hook via `/hooks`; hooks remain optional and scripts can be invoked directly. MCP integrations are intentionally not added: existing desktop MCP is user-level and no project-owned external service is necessary for these repository workflows.
