# Phase 18 — Hackathon pre-search filters

Date: 2026-12-03 (Asia/Calcutta). Base: main, `1c6403559929a1548e3cfbc77d090f094d664f30`.
Implementation is uncommitted. Phase 17 audit artifacts were already untracked and are preserved.

## Implementation

- Hackathons opens Event Mode (Online/Offline/Any), Application Status (Open/Closes Soon), and Type (Software/Hardware/Any), with Start Research, Reset Filters and Back. Checkmarks and text show selections; defaults Any/Open/Any. Existing message is edited.
- Aiogram MemoryStorage contains validated preference data and a random menu token. The volatile token registry binds owner chat/user/message and owns an expiry task and per-menu lock. Dispatcher event isolation serializes same-user updates. Start consumes the token before invoking the existing research handler. Replayed, expired, wrong-owner and wrong-message callbacks cannot submit.
- Back, unrelated callback navigation, /start, replacement menus and expiry clear preferences. Bot shutdown clears sessions and awaits cancelled expiry tasks. No disk state, new external service, database or Redis.
- Typed ResearchPreferences is carried by RequestContext. Category mismatch and invalid enum values are rejected. Configuration validates 1–365 days for Closes Soon and 1–3600 seconds for menu TTL; defaults 7 days and 600 seconds.
- Before enrichment, candidates with known incompatible metadata are removed; unknown fields may survive for enrichment. Final validation requires verified evidence for application status and any selected mode/type/deadline. Any mode/type imposes no corresponding metadata requirement. A future deadline alone cannot prove applications are open.
- Verified Hybrid matches Online and Offline. Verified software/hardware or mixed type matches either selection. Literal event-specific source excerpts may establish facts; unrelated listing text and unsupported guesses cannot. Existing field provenance is reused.
- Closes Soon uses an inclusive UTC interval from now through now + configured days. Date-only deadlines use end of the source-local day; missing source timezone uses APP_TIMEZONE. Missing timezone database or invalid zones fail closed for mandatory local deadlines. Ambiguous/nonexistent DST local timestamps need an explicit offset. Added `tzdata` for Windows ZoneInfo support.
- Existing filter criteria still apply to unrelated options. Provider routing, source selection/access policies and five other category routes remain unchanged. Diagnostics are recalculated after final preference filtering.

## Changed files

| Files | Purpose |
|---|---|
| app/opportunities/preferences.py | Typed preferences, source grounding, temporal and evidence matching |
| app/runtime/request_context.py | Validated optional request preferences |
| app/research/orchestrator.py | Early and final filtering, source evidence grounding |
| app/platforms/telegram/handlers/hackathon_filters.py | Menu, state ownership, TTL, confirmation and abandonment |
| app/platforms/telegram/handlers/research.py | Preference forwarding; exclude Hackathons from immediate callback route |
| app/platforms/telegram/client.py | New router/middleware, event isolation, session shutdown |
| app/platforms/telegram/handlers/start.py | Abandon pending menu on /start |
| app/config/settings.py, .env.example | Window and TTL configuration |
| requirements.txt | tzdata dependency |
| tests/unit/test_hackathon_preferences.py | Defaults, validation, mixed modes/types, missing evidence, temporal boundaries |
| tests/integration/test_hackathon_presearch.py | Menu flow, reset/back, replay, owner isolation, expiry, real dispatcher and pipeline validation |
| README.md, PROJECT_MEMORY.md, prd/OS-006-telegram-research-experience.md | Updated behavior and constraints |

## Verification

New tests explicitly prove no research entry-point/pipeline call before confirmation, with a real Aiogram dispatcher and fake Telegram transport. Confirmation forwards preferences, duplicate Start does not call research again, and all five other categories call the existing research service immediately. Pipeline test injects source candidates, verifies early category filtering and changes evidence during enrichment to prove final validation rejects the result.

Relevant combined regression run: **212 passed in 16.23 seconds**. Subsequent feature-only verification after explicit-open and DST tightening: **17 passed in 1.67 seconds**. Final separate runs: **166 unit passed in 12.78 seconds**, **46 relevant integration passed in 7.99 seconds**, both exit 0 within their 120-second limits. `compileall` and `git diff --check` passed. Source grounding is restricted to requests with new preferences, preserving the other categories' metadata flow. Existing tests and their assertions were not modified.

Commands from repository root (Python `.venv\Scripts\python.exe`):

```powershell
$env:AI_ENRICHMENT_ENABLED='false'
$env:GROQ_ENRICHMENT_ENABLED='false'
$env:GEMINI_ENRICHMENT_ENABLED='false'
$env:TAVILY_SEARCH_ENABLED='false'
.\.venv\Scripts\python.exe -m pytest tests/unit -q -p no:cacheprovider
.\.venv\Scripts\python.exe -m pytest tests/integration/test_hackathon_presearch.py tests/integration/test_os015_hackathon_isolation_and_bounded_jobs.py tests/integration/test_os016_reliability_callback_cancellation.py tests/integration/test_os012_source_expansion.py tests/integration/test_provider_resilience.py -q -p no:cacheprovider
```

Audit execution applied these environment overrides only to child test processes. Each suite was launched by `subprocess.Popen`, supervised with `wait(timeout=120)`, and would be stopped with `taskkill /PID <owned pid> /T /F` on TimeoutExpired. No test was skipped or weakened. Optional real enrichment/search was disabled because existing tests otherwise inherit local .env credentials. Existing explicit mock-based failover tests still ran.

Initial run exposed missing Windows timezone data (fixed by installing/declaring tzdata), and `test_partial_results_with_one_blocked_source` failed under local environment configuration: its mock fetch does not accept `access_method` during fallback, and optional enrichment attempted a live provider request. With optional live calls disabled the test passes on both archived base commit and changed code. This is a configuration-sensitive existing test-isolation limitation, not evidence that the full default-environment suite is green. An initial new test patched the wrong source-method name; corrected the new test fixture to patch `_research_single_source` without changing its assertions. The pytest-asyncio fixture-loop-scope deprecation warning remains.

## Limitations and manual verification

Strict provenance may exclude many real events when adapters do not provide event-specific verified application status, mode, type or deadline. No metadata is invented to increase result counts. This task does not repair Phase 17's unrelated security/reliability findings, certify a public release, or claim all integration tests pass. Live Telegram verification is pending.

1. Install requirements, restart the bot, select Hackathons; verify no research progress/provider activity before Start.
2. Change every option and verify checkmarks/message updates. Reset must return Any/Open/Any.
3. Start once, double-click and replay the old menu; only one research job should launch.
4. Repeat with two users in one group and one user in two chats; choices must remain isolated.
5. Test Back, /start, another category, replacement menu and TTL expiry; old callbacks must be rejected.
6. Verify all five other categories retain immediate research.
7. Verify source-backed hybrid and mixed-type matches; ensure unknown/conflicting mandatory facts are excluded.
8. Check close-today, exact window endpoint, one second beyond, future registration start, explicit offsets and DST-boundary fixtures.
9. Stop the bot while a menu is pending; confirm no expiry tasks remain. Repeat normal research cancellation using existing runtime controls.

No automatic commit, push or deployment was performed.
