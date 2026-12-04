# Security and Reliability Rules

This page consolidates active code constraints and verified Phase 17/19 findings. A tested guard is not proof of comprehensive production enforcement.

## Outbound URLs and source access

- Validate public HTTP(S) destinations and DNS answers; reject credentials in URL authority, unsupported schemes, loopback, private, link-local, reserved, multicast, and mixed public/private resolutions.
- HTTP fetches must connect to the validated pinned address while preserving Host and TLS hostname verification through redirects. Do not silently fall back to an unpinned transport.
- SourceRegistry access method, authentication requirement, health and sunset status govern automated access. Manual-link-only, discovery-only, disabled and sunset sources must not be scraped as if fetchable. Respect robots/terms and never bypass CAPTCHAs or bot controls.
- Custom URLs are request-local and receive conservative authority; validate them through the shared runtime service and clear them on every exit path.
- Phase 19: Playwright hostname requests remain disabled where Chromium DNS pinning is unavailable. Some browser-only pages therefore lack tested support. Network tests guard Python socket/urllib paths but do not prove interception of every native transport.

## Credentials and provider calls

- Read provider secrets only from the existing configuration path. Never log them, include them in exceptions/docs/reports, or move them into version control or agent configuration.
- CredentialManager rotates only for confirmed authentication failures, never for 429 quota or 403 permission errors. Provider routes are sequential, bounded by deadlines/budgets, and deterministic-first.
- Respect cancellation, per-job and process budgets, source delays, and provider rate limits. Never retry beyond the implemented policy or use fallback to evade a provider limit.

## Isolation, privacy, lifecycle

- Keep access public as configured; isolate request/filter/pagination/task state by Telegram user/chat and request lifetime.
- Preserve no-persistence constraints. Do not add DB/Redis, durable profiles, saved results, raw HTML retention, or sensitive request logs.
- Bound in-memory caches/queues/tasks. Own every task/session/browser resource and close/cancel/await it on success, error, timeout, cancellation and shutdown.

## Evidence integrity

- Missing or unverified facts stay Unknown; deadline alone does not prove applications are open. Confirm facts against the matching event, title, field citation, source URL and retrieval evidence.
- Preserve conflict/source-blocked states through deduplication and formatting. Groq incoming field claims require actually accessed safe/policy-allowed URLs and validator-accepted excerpts. Other full provider provenance chains remain only partially audited.
- Reject malformed/ambiguous timezone data or fail closed where a mandatory filter requires certainty.

## Known release limitations

Phase 19 report is NO-GO: browser-rendered compatibility, manual Telegram acceptance (aiogram absent in the audit environment), broader taxonomy acceptance and all ProviderManager provenance paths were not established. Consult `docs/loop-engineering/PHASE-19-EXECUTION-REPORT.md` before release claims.


## Phase 22 recovery boundary (2026-12-04)

Metadata/reference checks are deliberately DNS-free. `is_safe_url_reference` is
not connection authorization. Production page fetching uses `AsyncPinnedHTTP`
and `OwnedResolver`: public unicast answers only, numeric pinned connections,
original Host/TLS identity, default certificate verification, manual policy checks
on every redirect, no ambient proxy or shared source cookies, and a 4 MiB body cap.
Reserved/multicast and legacy numeric host forms are denied. DNS uses up to four
owned subprocesses per resolver (3-second resolution bound; kill/wait cleanup),
not an unbounded executor. Source HTTP admission is eight connections. Groq,
Tavily and native Gemini sessions also use the owned resolver. Injected legacy
synchronous Gemini clients remain a test compatibility path; production requires
native async. Legacy synchronous urllib helpers remain for compatibility/tests,
but PageFetcher no longer dispatches them through `to_thread`.

Chromium hostname navigation remains fail-closed. Route interception, an HTTP
proxy setting, or browser offline emulation alone is not an OS egress boundary.
No claim is made that the existing public-IP-only browser path constrains every
WebRTC/QUIC/service-worker/alternative-protocol channel. Browser-dependent release
acceptance remains blocked until those guarantees are demonstrated.

Provider field mutations share `MetadataEnricher._apply_provider_claims` with the
existing EvidenceValidator. Provider tool citation lists do not prove source
access: Groq production enrichment independently fetches permitted cited pages,
then validates exact event identity and title-bound verbatim field excerpts.
Unsupported ProviderManager outputs stay unapplied. Existing trusted values are
preserved; fully verified conflicts remain marked through evidence, never silently
replaced. No source restrictions are bypassed to obtain provider provenance.

## Phase26/27 current boundary

Native navigation for numeric public IPs is also fail-closed until an enforceable all-protocol renderer exists; the earlier public-IP exception is historical. Runtime, HTTP and shared-discovery shutdown deny new work and retain incomplete owners under bounded waits. Exact matching structured records scope JSON-LD evidence; neighboring nodes cannot lend open status. Explicit incompatible Hackathon/Grant types reach category rejection. Rate-user/filter-menu cardinalities and finite resource configuration are bounded. Actual catalog render types receive dynamic TTL/ranking; TTL changes invalidate reuse identity. Targeted offline review is not penetration or dependency vulnerability scanning. Full release remains NO-GO; see Phase26/27 and operations.md.
