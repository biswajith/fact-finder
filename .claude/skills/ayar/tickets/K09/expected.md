# K09 expected

**Verdict: NOT APP** (provider: OpenAI rate limit). The app retried as designed, gave up, and kept the old rows.

Evidence the handoff must cite:

- `ledger/summaries.json`, section `contract`: `error: "CallFailed: rate limited too many times"`, the rows and `generated_at` are still the old ones (2026-11-24).
- A failed rebuild records `error` and keeps the old rows.
- The message comes from the one retry policy: a rate limit is retried with backoff up to 5 times (1, 2, 4, 8, 16 seconds), then `CallFailed("rate limited too many times")`.

Must also say: the app does not log the rate-limit waits or the provider's request ID (gap G4), and keeps no history of rebuilds (gap G8). So the handoff cannot show the provider's own responses, only the app's message.

What the user can do: press Generate again later. If it keeps happening, the account's rate limit is too low for the work: that is for whoever owns the OpenAI account.

Owner: provider (OpenAI) / whoever owns the account's limits.
