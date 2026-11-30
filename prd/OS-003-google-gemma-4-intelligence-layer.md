---
id: OS-003
title: Google Gemma 4 Intelligence Layer
status: completed
dependencies:
  - OS-001
priority: critical
phase: mvp
---

# OS-003: Google Gemma 4 Intelligence Layer

## 1. Unique ID & Title
- **ID:** `OS-003`
- **Title:** Google Gemma 4 Intelligence Layer

## 2. Dependencies
- **Upstream Dependencies:** `["OS-001"]`
- **Downstream Dependents:** `["OS-005"]`

## 3. Goals
Implement the hosted AI intelligence layer using the official Google GenAI SDK (`google-genai`) calling Google-hosted Gemma 4 26B A4B (`gemma-4-26b-a4b-it`) via Google AI Studio (`GEMINI_API_KEY`), providing structured opportunity extraction, classification, research/deduplication reasoning, strict evidence validation with `Unknown` for missing fields, bounded retries/timeouts/concurrency, and mock-based testability when no API key is configured.

## 4. User Flows
1. **Opportunity Extraction & Classification Flow (Internal Engine Flow):**
   - Research pipeline passes in-memory parsed source text snippets and source URL to `app/ai/client.py` / `app/ai/providers/google_gemma.py`.
   - Provider loads prompt instructions from `app/ai/prompts/` (`event_classification.md`, `opportunity_extraction.md`) and invokes `gemma-4-26b-a4b-it` over outbound HTTPS with `AI_THINKING_LEVEL=high`, bounded by `AI_MAX_CONCURRENT_REQUESTS` and `AI_REQUEST_TIMEOUT_SECONDS`.
   - Raw structured JSON output is parsed into `app/ai/schemas/opportunity_output.py` and verified by `app/ai/validators/evidence_validator.py`.
   - Any field lacking explicit evidence in the supplied source text is coerced to `Unknown`; the AI output never asserts `registration_open` without source evidence.
2. **Ambiguous / Deduplication Reasoning Flow:**
   - When candidate records overlap or appear ambiguous within a single run, `research_reasoning.md` guides conservative candidate comparison without inventing missing dates, prizes, or launch claims.
3. **Missing API Key / Graceful Degradation Flow:**
   - When `GEMINI_API_KEY` is unset or `AI_ENABLED=false`, live API calls fail cleanly with a categorized `AI_UNAVAILABLE` / `MISSING_GEMINI_API_KEY` status without crashing the process or leaking secrets; unit tests exercise all schemas, prompts, retries, and validators via mocked SDK clients.

## 5. Testable Acceptance Criteria
Every scope item maps directly to `PROJECT_MEMORY.md` §3 modules:
- **AC-003-1 (Google GenAI SDK Integration):** `app/ai/client.py` and `app/ai/providers/google_gemma.py` integrate with `google-genai` (`google.genai.Client`), supporting dependency-injected / mockable client transport for offline testing.
- **AC-003-2 (Hosted Gemma 4 Model Configuration):** `app/ai/model_config.py` defaults to `AI_PROVIDER=google`, `AI_MODEL=gemma-4-26b-a4b-it`, and `AI_THINKING_LEVEL=high`, communicating exclusively via Google Gemini API outbound HTTPS without downloading weights, running local models, or hosting models on EC2.
- **AC-003-3 (Environment-Based API Key):** Reads `GEMINI_API_KEY` strictly from `OS-001` `Settings` (`app/config/settings.py`); never hardcodes keys or logs key values in headers/errors.
- **AC-003-4 (Structured Opportunity Extraction & Classification):** `app/ai/schemas/opportunity_output.py`, `app/ai/prompts/opportunity_extraction.md`, and `app/ai/prompts/event_classification.md` produce validated structured JSON covering title, canonical category (`hackathons`, `startup_pitching`, `innovation_challenges`, `startup_opportunities`), participation mode, participation fee, PPO/internship info, eligibility, location, prize pool, registration deadline, announcement date, official source URL, and evidence snippets.
- **AC-003-5 (Research Reasoning Prompts):** `app/ai/prompts/research_reasoning.md` provides structured reasoning instructions for ambiguous opportunity evaluation and intra-run duplicate candidate comparison without fabricating facts.
- **AC-003-6 (Evidence-Aware Output Validator):** `app/ai/validators/evidence_validator.py` verifies that extracted fields are grounded in supplied source text snippets, strips or downgrades unsupported claims, and enforces the strict architectural boundary that the AI layer never decides whether registration is currently open.
- **AC-003-7 (`Unknown` Representation for Missing Data):** Missing, ambiguous, or unverified scalar fields in `opportunity_output.py` and `evidence_validator.py` are explicitly represented as `"Unknown"` (never `null`-hallucinated into defaults like `"Free"` or `"Open"`).
- **AC-003-8 (Timeouts, Retries, Concurrency & Quota Handling):** `app/ai/client.py` enforces `AI_REQUEST_TIMEOUT_SECONDS` (default `60`), `AI_MAX_RETRIES` (default `2`) with bounded backoff for transient errors, `AI_MAX_CONCURRENT_REQUESTS` (default `2`) via `asyncio.Semaphore`, and clean categorized handling of HTTP 429/quota exhaustion (`AI_QUOTA_EXCEEDED`), timeout (`AI_TIMEOUT`), and malformed JSON responses (`AI_PARSE_ERROR`).
- **AC-003-9 (Mock-Based Testing):** Full unit test coverage using mocked Google GenAI responses verifies extraction parsing, `Unknown` fallback, evidence rejection, timeout/retry/quota handling, and prompt loading with `GEMINI_API_KEY` unset.

## 6. Architecture Requirements
- Hosted Google Gemini API (`gemma-4-26b-a4b-it`) only; zero local weights (`transformers`, `llama.cpp`, `ollama`, etc. prohibited).
- Zero persistent caching or logging of AI prompts, HTML snippets, or responses (`LOG_REQUEST_CONTENT=false`, Ten No-Persistence Rules).
- Reuses `google-genai` and `pydantic` (already installed in environment) cleanly without adding paid third-party LLM SDKs.

## 7. Privacy and Security Requirements
- `GEMINI_API_KEY` is never hardcoded, never stored in `.loop-engineering-state.json`, and never printed in logs or exceptions.
- Prompt payloads and raw AI responses are kept solely in volatile memory for the duration of the single `RequestContext` and never written to disk or databases.
- Prompt injection mitigation: untrusted webpage text is delimited as untrusted source evidence in prompts, and `evidence_validator.py` validates output strictly against allowed schema types and source evidence.

## 8. Error Handling
- Missing `GEMINI_API_KEY` raises/returns a categorized `AI_NOT_CONFIGURED` result without exposing environment details.
- Transient network/5xx errors retry up to `AI_MAX_RETRIES`; 429 quota errors and timeouts fail cleanly after bounded retries without blocking other requests.
- Malformed or non-JSON model outputs are rejected safely (`AI_PARSE_ERROR`) rather than returning fabricated opportunity data.

## 9. Testing Requirements
- Unit tests under `tests/unit/` with mocked `google-genai` SDK calls covering:
  - Valid structured JSON extraction and classification across all 4 categories.
  - Missing/omitted fields defaulting strictly to `"Unknown"`.
  - Evidence validator rejecting hallucinated deadlines, ungrounded fees/prizes, or AI attempts to claim registration openness.
  - Timeout, retry exhaustion, HTTP 429 quota error, and invalid JSON handling.
  - Missing `GEMINI_API_KEY` behavior.
- Live Gemini API integration test marked `BLOCKED` / skipped automatically when `GEMINI_API_KEY` is unset.

## 10. Out-of-Scope Items
- Downloading or running Gemma 4 or any LLM weights locally or on AWS EC2.
- Paid third-party AI API providers.
- Persistent AI conversation history or embedding/vector databases.
- Letting the AI layer make final registration-openness determinations (owned by `OS-005` `app/freshness/`).
- Discord-specific AI formatting or web dashboard integration.
