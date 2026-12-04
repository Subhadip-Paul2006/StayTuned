# StayTuned operations and release gates

Current full intended release: **NO-GO**. Offline verification does not close
secure-browser, live Telegram/provider or interactive trust acceptance gates.
Phase26/27 reports own current evidence; historical reports remain historical.

## Safe configuration and startup

Use Python3.13 and the repository virtual environment. Copy `.env.example` only
when setting up a new environment; preserve the owner's existing `.env`. Required
for polling: `TELEGRAM_BOT_TOKEN`. Optional provider keys never belong in source,
logs, screenshots or execution artifacts. `APP_TIMEZONE` must be an installed IANA
zone. Run `python -m pip check` and `Settings.validate()` before startup.

Conservative recommended profile retains existing3 active+3 pending admission,
source concurrency3, host concurrency2, source timeout15s/job45s, cache64 entries
and8MiB serialized bytes, HTML/API/dynamic TTL120/60/30s. Retain routing/adaptive
AI disabled and `RESEARCH_STRATEGY=deep`. These defaults bound work; they do not
establish production scalability. Keep `LOG_REQUEST_CONTENT=false`,
`LOG_USER_IDENTIFIERS=false`, `LOG_PERSIST_TO_FILE=false`. Optional metrics are
bounded and payload-free. Near-deadline TTL is at most15s; cached source status
can still lag a website change by its TTL.

For offline operation/testing explicitly set `AI_ENRICHMENT_ENABLED=false`,
`GEMINI_ENRICHMENT_ENABLED=false`, `GROQ_ENRICHMENT_ENABLED=false`,
`TAVILY_SEARCH_ENABLED=false`; deterministic detail-page enrichment also requires
an injected fixture transport or `groq_max_enrichment_items_per_job=0`.
`AI_ENABLED=false` alone is not a blanket network-off switch.

Application entry: `.venv\Scripts\python.exe scripts/run_bot.py`. This starts Telegram polling
only with a configured token. Do not run a second poller for the same token.
No deployment was executed by this mission. Application usage of Groq/Gemini/
Tavily is distinct from Codex subscription allowance.

## Health, failures and shutdown

Observe supervised polling/maintenance failure, requested/admitted/rejected/
completed counts, queue wait, stage durations, provider attempts versus unknown
usage, source outcomes, cache/singleflight retention and cleanup exceptions.
Do not add overlapping stage totals as wall time. An unavailable/restricted source
is never a verified empty source. Provider failure uses bounded sequential
failover and existing circuit/rate-limit policies; never rotate credentials for429.
Unexpected all-empty results need source/evidence diagnostics before loosening
filters. Deadline-only evidence does not prove applications are open.

SIGINT/Ctrl+C triggers shutdown. Admission closes before external cleanup awaits;
active and queued jobs are canceled, and independent owners receive cleanup even
when one fails. An active research deadline gets an explicit Telegram timeout
message. Explicit task cancellation suppresses late results. Queued expiry/busy
responses are distinct. Arbitrary synchronous/native work is not hard-preempted.
Cancellation-resistant tasks remain observable and deny restart/admission after
incomplete cleanup. A repeated `stop()` retries retained failed owners; a clean
explicit restart creates fresh research/task owners. Prefer a new process after
an incident. No RAM cache/profile/results survive a process restart.

Rate-limit users are capped4096; full capacity denies new users until expiry while
preserving existing-user quotas. Filter menus are capped512; active menus are not
evicted to admit another user. Pagination retains its existing configured bound.
Increasing accepted bursts without measuring latency/resources is not capacity
validation. No Redis/database/paid monitoring is required or introduced.

## Secure-browser provisioning boundary

Native rendering is fail-closed for **hostnames and numeric public IPs**. Public
IP main navigation does not constrain WebRTC, UDP/QUIC, service workers or other
native egress. `has_enforced_browser_isolation()` is deliberately false; it is not
an environment toggle. Do not monkeypatch it in deployment or enable it with
Chromium flags, interception or a proxy setting alone. Controlled mock-launch
tests are not isolation proof.

The last read-only capability evidence found Docker daemon unavailable and WSL
network namespaces available but no WSL Python/Node/browser runtime. This mission
did not repeat unchanged probes or install privileged components. Exact missing
capability: a supported renderer runtime inside an enforceable all-protocol
connection boundary, plus a proven controlled transport path if network access
is required.

Owner provisioning path: select an approved Linux host/container with Python3.13,
the declared dependencies and compatible Playwright/Chromium installed inside
that isolated environment. Verify a network namespace using `unshare --net`
where permitted; an empty network namespace must deny direct TCP/UDP/DNS,
loopback/private/link-local access and proxy bypass. First prove network-denied
offline rendering with local fixture files. For networked rendering, an approved
separate namespace/transport bridge must enforce numeric public-IP connections,
original Host/SNI/certificate verification, catalog policy and every redirect/
subresource. Explicitly deny unsupported WebSocket/WebRTC/QUIC/service workers.
Only after controlled packet/connection-boundary tests, crash/cancellation/child
ownership checks and bounded public-source acceptance may an implementation
replace the false capability result. `unshare --net` alone neither installs a
runtime nor creates the required bridge. This is a provisioning/acceptance plan,
not an implemented isolation backend. HTTP-only parsing remains independently
available under the owned resolver-pinned transport.

No silent firewall, trust, sandbox, administrator, TLS or global-network changes
are authorized. Full release remains blocked until this boundary is verified.

## Incident and rollback checklist

1. Stop admission/polling; retain failing task/process-owner diagnostics without
   request payloads or credentials. Check phase state and exact implementation hash.
2. Separate source403/429/timeout, browser capability, provider auth/quota and
   extraction/evidence rejection; never bypass a restriction to restore yield.
3. For cache concerns set `PUBLIC_CACHE_ENABLED=false`, leave routing/adaptive off
   and deep strategy on, then restart cleanly. No data migration is required.
4. Run targeted fixtures and bounded unit/integration suites; inspect warnings,
   unclosed sessions/connectors and pending tasks. Preserve the dirty worktree.
5. Revert only an approved task-specific change after review; never hard-reset or
   overwrite unrelated uncommitted work. No automatic commit/push/deployment.

## Owner-only acceptance checklist

- In an approved environment, run one real Telegram poller and exercise all six
  categories; confirm Hackathon defaults/change/reset/back and explicit Start.
- Verify timeout/busy/partial/empty/error messages, cancellation through the
  available interface, retries, stale/duplicate callbacks and result pagination.
  Use `/cancel` in the originating chat; it cancels only that user's research.
  A pending uncooperative owner is reported as cancellation requested, not killed.
- Use two people in a group and one user in two chats; verify ownership and
  replacement/stale menus, shared discovery with independent filtering, and no
  results delivered after cancellation. Confirm cache reuse through diagnostics.
- Shut down during active/pending work and verify no live poller/session/process
  remains; investigate incomplete cleanup instead of claiming success.
- After secure renderer provisioning, execute controlled browser source and
  all-protocol isolation acceptance. Existing two-source HTTP200 evidence does
  not satisfy this gate.
- Authorize an explicit small live-provider budget, then validate one grounded
  enrichment and bounded failover. No live AI budget is implied by this mission.
- Review SessionStart hook trust interactively. Never auto-approve trust.

Dependency vulnerability scanning and Linux application/browser execution were
not performed here. `pip check` proves dependency consistency, not absence of
known vulnerabilities. No AWS/Discord deployment or HTTP-only scope redefinition
is part of this release decision.
