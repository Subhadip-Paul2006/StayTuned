# Codex Usage and Billing Policy

This is the single project source for Codex quota and billing instructions. Owner policy (December 4, 2026):

- Use the existing authenticated Codex subscription.
- Minimize total token and allowance consumption through targeted context, concise outputs, reusable checkpoints, and no unnecessary delegation.
- Do not switch to separately billed API usage, purchase credits or paid resets, or intentionally activate another billing path.
- Respect actual provider-enforced limits. Never bypass a limit or switch models/accounts/providers to evade it.
- Normal subscription activity can count against both five-hour and weekly allowances when both apply. Codex does not expose a supported five-hour-only pool selector; do not invent one or claim isolation.
- Inability to inspect current quota availability is not a blocker. Do not repeatedly investigate quota mechanics or ask for quota confirmation.
- On an explicit applicable exhaustion notice, checkpoint the current work and stop model-driven execution. Resume from verified state when the existing authorized subscription can continue.

## Enforcement boundary

These are instructions to the agent, not a technical billing lock. Repository Markdown, Codex project configuration, skills, hooks, and scripts cannot guarantee which subscription allowance a request consumes or prevent account-level credits/reset options from being offered. The owner accepts normal shared-allowance behavior. Use the subscription sign-in and never configure an API key/provider for the coding agent in this repository.

## Basis

The owner explicitly authorized normal Codex usage that may count against both allowances on 2026-12-04. Local `codex --version` reported 0.173.0; its CLI exposes model/configuration controls but no per-pool selector. OpenAI usage guidance states that where both limits apply, the same activity counts against both. See [How resets work in Codex](https://help.openai.com/en/articles/20001498-how-resets-work-in-codex) and [Codex usage guidance](https://help.openai.com/en/articles/20001516-managing-usage-with-gpt-6-astra-in-work-and-codex).
