---
id: OS-020
title: Intelligent AI Provider Manager, Automatic Credential Recovery & Deterministic-First Failover
status: completed
dependencies:
  - OS-019
priority: critical
phase: intelligent_ai_provider_manager_and_failover
---

# OS-020: Intelligent AI Provider Manager, Automatic Credential Recovery & Deterministic-First Failover

## 1. Objective
Implement a provider-independent AI orchestration layer (`ProviderManager`) with deterministic-first execution, sequential failover (`Groq openai/gpt-oss-20b` -> `Gemini gemma-4-26b-a4b-it` -> `Deterministic fallback`), auth-only credential rotation (`CredentialManager`), independent provider circuit breakers with half-open recovery, and one atomic process-wide `GlobalAIBudget`.

## 2. Key Architectural Guarantees
1. **Deterministic-First:** Routine source extraction never calls an LLM when deterministic adapters suffice.
2. **Sequential Failover:** Never sends the same enrichment request to Groq and Gemini simultaneously; routes sequentially on `5XX`, `TIMEOUT`, `RATE_LIMIT_429`, open circuit breaker, or exhausted credentials.
3. **Auth-Only Credential Recovery:** `CredentialManager` rotates to `*_API_KEY_FALLBACK` **only** on confirmed HTTP `401` credential failures under a thread-safe lock; **never** rotates keys on `429` quota errors or `403` permission errors, and never logs secret values.
4. **Provider-Specific Circuit Breakers:** Independent `AICircuitBreaker` instances per provider (`groq`, `gemini`) with `closed` / `open` / `half_open` states and `Retry-After` support.
5. **Shared Global AI Budget:** `GlobalAIBudget` atomically tracks `attempted`, `successful`, `failed`, `cancelled`, `rejected_by_budget`, per-provider usage, and reported `input_tokens` / `output_tokens` / `total_tokens` (`usage_available=False` when absent).
6. **Prompt-Injection Protection:** Untrusted webpage content is wrapped in `<untrusted_source_data>` delimiters.
