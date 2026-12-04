# Testing and Verification

## Test layers

- `tests/unit/`: deterministic component behavior, boundary validation, and isolated fakes.
- `tests/integration/`: application wiring, Telegram dispatcher flows, source-to-result behavior, provider resilience and lifecycle cleanup.
- Existing `live_acceptance` marker: external/live verification; keep live checks opt-in, bounded, and separately reported from offline regression.

## Standard workflow

From repository root, prefer the project environment on Windows:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit -v -p no:cacheprovider
.\.venv\Scripts\python.exe -m pytest tests/integration -v -p no:cacheprovider
.\.venv\Scripts\python.exe -m compileall -q app tests
git diff --check
```

Run a focused test/module first. Run unit and integration separately, supervise each process with a finite timeout (default 90 seconds unless the active test protocol documents another bound), capture verbose stdout/stderr, and report timeout separately from pytest failure. Never start an unbounded shell wait.

The full offline suite has been observed at Phase 19 as 211 unit passed + 1 Windows API-specific skip and 96 integration passed; rerun before relying on it. `socket.sendmsg` is unavailable on the Windows environment and explains the platform-specific unit skip. That baseline is historical evidence, not an automatic claim about later code.

## Isolation and fixture rules

- Tests run offline by default. Use deterministic transport/provider fakes and the existing test network/browser guards. External calls require explicit live markers and safe catalog-approved targets.
- Prevent inherited `.env` provider credentials from turning a deterministic test into a live request; isolate environment overrides to the test process and do not print secret values.
- Preserve assertions. Do not delete, skip, xfail, weaken or monkeypatch production behavior just to manufacture green results.
- Exercise async cancellation, child-task awaiting, browser/session close, task registry cleanup, and temporary/request-state release.
- Test unit and integration suites independently; report collection counts, passed/skipped/failed counts, elapsed time, command, exit status, environment-specific skips, and any unverified manual/live work.
- Use existing bounded test/diagnostic patterns (for example `scripts/` helpers) and avoid adding third-party test runners.

## Completion evidence

Record targeted checks during work and final relevant regression results in the active phase report/state. Run `git diff --check`, syntax/config validation for changed artifacts, and review the final diff for scope. A passing offline suite does not prove production, live source, Telegram UI, or third-party transport behavior.
