# AI Provider and API Conventions

Observed implementation and OS-020/OS-020B decisions:

- Use the existing provider abstraction in `app/ai/providers/base.py` and `ProviderManager` in `app/ai/manager.py`. Configured primary/fallback providers run sequentially; do not send one enrichment request to both at once.
- Prefer deterministic extractors. Skip AI when deterministic output is sufficient, AI is disabled, request cancelled, budget exhausted, circuit open, or the remaining deadline is too short.
- `GlobalAIBudget` bounds process usage; request/job budgets and settings further bound calls. Thread remaining request deadline through calls; respect the configured Gemini minimum viable timeout and skip if it cannot be met.
- Each provider has its own circuit breaker and categorized failure/usage diagnostics. Distinguish authentication, permission, rate-limit, timeout, network, malformed response and transient server failures.
- `CredentialManager` rotates numbered/fallback keys only on confirmed 401 authentication failures under its lock. Never rotate credentials for 429 rate-limit/quota errors or 403 permissions.
- Retries must be bounded and non-nested. Account for SDK retries, provider-specific retries, total attempts and wall-clock deadline; cancellation propagates without retry.
- Provider failure should return a degraded/deterministic result when possible, with a concise nonsecret diagnostic. No API secret, request payload, or sensitive user details in logs.
- Groq browser search and structured extraction are separate operations. Structured output is untrusted until citation URL/access and field-level evidence validation pass.
- Tests should fake each provider and assert order, no concurrency for same request, budgets, timeout, 401-only rotation, 429/403 non-rotation, circuit recovery, cancellation, usage diagnostics, and deterministic fallback.

Configuration names and exact provider support can change; inspect `app/config/settings.py` and the relevant provider class before editing. This doc does not authorize a new provider or API dependency.
