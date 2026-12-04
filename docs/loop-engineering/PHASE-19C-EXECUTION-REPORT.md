# Phase 19C — Custom URL lifecycle and source policy

Status: **PARTIAL**. Runtime-backed task admission, cancellation and cleanup are covered; live Telegram acceptance is not.

| Requirement | Status | Evidence |
|---|---|---|
| C1 shared service | VERIFIED | Handler uses the injected or runtime-owned ResearchService; no unmanaged service is constructed when runtime is missing. |
| C2 avoid per-request resources | VERIFIED | The former per-request ResearchService fallback was removed. |
| C3 admission/rate/concurrency | VERIFIED for custom URL handler | Runtime without rate limiter/task manager is rejected; task manager and rate limiter are exercised in integration cases. |
| C4 cancellation/errors/shutdown | VERIFIED for tested runtime paths | Timeout, caller cancellation, application shutdown cancellation, service close and context cleanup have dedicated integration cases; arbitrary process termination is not covered. |
| C5-C6 source policies | VERIFIED for tested catalog policy | Registry rejects custom URLs on known restricted and sunset hosts, including subdomains; ordinary unknown public hosts remain eligible subject to URL safety. |
| C7 authority | VERIFIED for custom admission | Arbitrary custom URLs use aggregator authority, not official-organiser authority; unit tests assert this behavior. |
| C8 pagination memory | VERIFIED | Cache is bounded to 100 entries. |

Root cause: custom URL handling could allocate a second unmanaged ResearchService and let timeout/exception paths leave the Telegram status message in a permanent “researching” state. It now requires managed service injection and reports timeout/failure while cleaning request context.

Changed: `app/platforms/telegram/handlers/sources.py`, `app/sources/registry.py`, related tests. The handler uses the shared service and refuses unmanaged fallback construction, applies runtime rate/task/deadline controls, handles timeout/errors, propagates cancellation, and cleans request context in `finally`. Regression correction: integration tests snapshot custom URLs and filters inside the injected service call before cleanup clears them.

Verification: bounded full offline suites passed 209 unit tests (1 Windows API-specific skip) and 96 integration tests (15.47s and 16.75s). Dedicated custom URL no-runtime/admission, timeout, cancellation and runtime shutdown cases passed. No test assertion was removed or weakened. Live Telegram behavior remains unverified.
