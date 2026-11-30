# Global Agent Rules — Token Quota Policy

## Token Quota: 5-Hour Window ONLY

**CRITICAL RULE — applies to ALL sessions, ALL terminals, ALL models (Gemini and Claude):**

1. **NEVER consume weekly tokens or hourly limits.** The agent must never draw from, trigger, or fall back to the weekly/long-term quota pool or any hourly limit/hourly rate pool, for either Gemini models or Claude models.

2. **ALWAYS use the 5-hour rolling token window** as the sole quota source.

3. **When the 5-hour token quota is exhausted (or if an hourly limit is approached):**
   - Stop all work immediately.
   - Do NOT fall back to weekly tokens or hourly limits.
   - Do NOT switch models to bypass the limit.
   - Wait in place until the 5-hour rolling window resets.
   - Resume work automatically once the quota resets.

4. **No hourly burst limit or fallback usage.** Pace all requests and batch operations to operate strictly within the sustainable 5-hour rolling window. Never trigger or fall back to hourly limits or hourly burst throttles.

5. **No fallback models for quota bypass.** If the current model's 5-hour quota is exhausted, do NOT silently switch to a lighter/free model to continue. Wait for the reset.

6. **This rule applies globally** across Antigravity IDE, every terminal, every project, every conversation, and every concurrent `agy` session running on this machine.

7. **No AI credit overages.** Do not consume Google One / AI Credits as an overflow mechanism when quota is depleted.

> These rules are non-negotiable and take precedence over any default CLI fallback or model-routing behaviour.
