# Code Style and Change Boundaries

Derived from the current application and test code. Preserve existing local conventions when changing an established module.

- Python 3.13; four-space indentation; `snake_case` modules/functions/variables, `PascalCase` types, uppercase constants.
- Add type annotations to public functions and boundary data. Prefer existing Pydantic models/dataclasses and standard library types. Preserve the repository's Pydantic v1/v2 compatibility helpers.
- Keep modules cohesive by responsibility (`app/platforms`, `app/research`, `app/runtime`, `app/sources`, `app/ai`). Reuse existing contracts such as `RequestContext`, source access methods, evidence schemas, and `ResearchService`; avoid speculative abstractions and broad refactors.
- Async I/O should be awaited and bounded. Propagate `asyncio.CancelledError`; do not swallow cancellation in broad exception handling. Keep background task ownership explicit and await cleanup.
- Catch expected boundary failures narrowly, classify/log them without secrets or user research payloads, and preserve deterministic partial results when an optional provider fails.
- Keep external dependencies minimal. Do not add an application dependency for agent documentation, scripts, or a one-off helper when the standard library suffices.
- Never mutate caller-owned state unexpectedly. Use request-scoped volatile state and ensure cleanup on success, error, timeout, and cancellation.
- Tests should exercise externally meaningful behavior and edge cases with deterministic fakes. Do not modify assertions merely to get a pass; document environment-dependent limitations.
- Make the smallest change that meets acceptance criteria. Do not include unrelated formatting or generated files.
