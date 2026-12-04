# Public discovery reuse and research optimization

Implemented in Phases 24/25. All state is volatile and owned by ResearchService's
orchestrator. Telegram pagination remains separate user/chat/message-owned state.
No complete Telegram response, user identity, private/authenticated source or
arbitrary custom-URL request enters the shared cache. Shutdown clears reuse and
source observations. No scheduled fetch/refresh or external service was added.

## Configuration and rollback

| Environment setting | Default | Meaning |
|---|---:|---|
| PUBLIC_CACHE_ENABLED | true | Disable to restore independent public discovery |
| PUBLIC_CACHE_ENTRIES | 64 | Split equally between discovery and fingerprint stores |
| PUBLIC_CACHE_BYTES | 8388608 | Combined serialized UTF-8 key/value budget; Python overhead separately bounded by entries |
| PUBLIC_CACHE_HTML_TTL_SECONDS | 120 | Short public listing reuse; permits up to two minutes of source-change lag |
| PUBLIC_CACHE_API_TTL_SECONDS | 60 | Shorter rapidly updated API listing reuse |
| PUBLIC_CACHE_DYNAMIC_TTL_SECONDS | 30 | Conservative rendered-source TTL; hostname renderer remains disabled |
| PUBLIC_CACHE_INFLIGHT | 16 | Distinct shared operations; default running jobs/sources need at most nine |
| PUBLIC_CACHE_WAITERS | 32 | Waiters per operation; existing admission limits remain unchanged |
| SOURCE_ROUTING_ENABLED | false | Opt-in deterministic source ordering; disable for original ordering |
| ADAPTIVE_AI_ENABLED | false | Opt-in compact missing-field enrichment and safe pre-enrichment rejection |
| RESEARCH_STRATEGY | deep | `deep` preserves full coverage; opt-in `standard` permits explicit partial completion |
| RESEARCH_MIN_SOURCE_COVERAGE | 3 | Minimum successful complete source coverage before budget stopping |
| RESEARCH_VERIFIED_RESULT_TARGET | 5 | Minimum verified, matching, deduplicated results before stopping |

Capacity validation: entries 2–512, bytes 1 KiB–64 MiB, in-flight 1–32, waiters
1–128, each discovery TTL greater than zero and at most 600 seconds. Strategy
targets must be positive. Routing/adaptive decisions remain opt-in because cold
concurrent synthetic workloads do not show a universal latency improvement.

## Identity, safety and expiry

Keys hash the complete registered source configuration, request category, catalog
access-policy snapshot, transport/provider/model/budget/input configuration and
explicit extraction/validation/reference schema versions. No credentials or user
IDs are key material. Source selection/coverage is evaluated per request; each
entry represents one complete source scope, not a personalized or narrow search.
Routing and final filters remain outside that scope. Policy is checked before
lookup and again after awaiting shared work. Source/schema/config changes prevent
old-key reuse. Developers must bump schema versions when validation changes.

Entries retain serialized candidate/evidence/diagnostic snapshots, not raw HTML.
JSON encode/decode plus model construction give each caller independent objects.
All final freshness and preference checks rerun at current time. Cache validity
does not establish an opportunity is open. TTL is shortened to at most 15 seconds
for deadlines within an hour and never extends beyond a known closing instant.

Failed/blocked/timed-out/degraded source operations are not retained as successful
empty discoveries. Unresolved attempted enrichment does not populate a complete
discovery entry. Explicit narrow, category-bound `No upcoming … found` documents
can certify empty results; unsupported extraction alone cannot. Refresh failures
do not return expired snapshots as fresh. FIFO capacity eviction is deterministic;
reads do not extend TTL. Expiration clocks are injectable monotonic functions.

Fingerprint reuse hashes exact text plus HTML, source scope and schema/config
identity. Even whitespace changes conservatively cause re-extraction. After a new
authorized fetch, identical content may reuse validated extraction/AI fields for
up to 300 seconds; current-document validation and time checks still run. Only
accepted fields are retained, and a successful complete enrichment may suppress a
repeat call. Unknown/unresolved fields are not fabricated or certified by a failed
provider. ETag/Last-Modified requests are not implemented: the current page contract
does not expose conditional-response receipts. A refresh still performs safe HTTP.

## Shared task ownership and source pacing

Singleflight has an independent source/job-bounded lifetime (default 15 seconds),
not the first caller's deadline. Callers await a shielded owned task under their
own request deadlines. One cancellation leaves authorized waiters intact; the
last waiter cancels orphaned work. No global lock spans network I/O. Existing
admission, per-host/global/provider limits and rate limits still apply. Real source
HTTP starts, including redirects, are paced by catalog delay (at least one second),
with bounded host bookkeeping. Injected fixture transports have no live pacing.

Shutdown waits at most three seconds for shared operations. Uncooperative work
remains owned and blocks new reuse; it is not declared terminated. A generation
guard prevents late/orphaned work from populating the cache or delivering after
shutdown. Browser API cleanup is bounded and failed references remain available
for retry; OS-level browser termination/isolation is still a Phase 22 blocker.

## Deterministic decisions

Routing retains every eligible source and its fallback coverage. Secure transport
availability, catalog priority and health precede usefulness/evidence/success/cost
observations. Historical scores apply only after five actual observations, are
bounded to 64 public source/category buckets and never permanently exclude a
source. Unknown capabilities remain eligible. Warm cache hits do not masquerade
as new source reliability samples.

Adaptive processing preserves structured/source-specific extraction first,
deduplicates candidate identities, rejects proven closed/expired candidates before
AI and sends bounded literal title-bearing windows (at most 6,000 characters and
five candidates) for missing fields. Existing strict schemas/output limits,
ProviderManager failover, credentials, circuit breakers and budgets remain. A
per-job lock protects cumulative provider budgets across parallel sources. Groq
and Gemini page claims can mutate only through the common validator with the
actual accessed source URL; tool URLs never become access receipts by themselves.
Summary-only/new-event proposals lacking applicable receipts remain unused and
adaptive mode avoids dispatching such unusable requests.

Standard search counts only verified, deduplicated, preference-compatible results
after sufficient successful coverage. It cancels unnecessary owned requests and
returns PARTIAL with BUDGET_LIMITED source diagnostics and a visible warning. Failed
sources do not satisfy coverage. This is an explicit breadth trade-off, not a
claim that undiscovered results do not exist. Custom URLs retain deep behavior.

## Measurement

Existing bounded metrics record cache hit/miss/expiry/eviction/key+payload bytes,
fingerprint matches/changes, shared operations/waiters/failures/cancellations and
avoided physical attempts when known. Candidate rejection and skipped unusable
dispatch counters are not billed-call savings. `research.deterministic` is a legacy
zero-current-dispatch marker; a warm request can reuse previously validated AI
fields. Field extraction methods retain their actual provenance.

Run `scripts/benchmark_optimization.py --phase 24|25 --output <artifact.json>` using
the repository interpreter and a 90-second process bound. Reports distinguish
paired corrected-cache-off baselines from historical Phase 23, simulated response
usage from live billing, and known operation counts from latency hypotheses. Rich
result digests include all delivered fields/evidence except retrieval timestamps.
Long workloads retain bounded examples and hashes, not every full response.

## Phase26 corrections

Successful close is terminal; retries close retained failed owners and do not reopen admission. Explicit clean application restart creates fresh ownership. Catalog access PLAYWRIGHT_PUBLIC and parser javascript_rendered both receive dynamic TTL/ranking, and TTL settings now invalidate identity. The evidence schema version is v3 after exact structured-event scoping. Native numeric-IP rendering is disabled alongside hostnames. See operations.md and Phase26/27 reports for bounds and remaining live gates.
