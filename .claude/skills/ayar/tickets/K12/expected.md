# K12 expected

**Verdict: BY DESIGN** (E25). The rewrite that the edit queued was lost when the server restarted a minute later. The queue is in memory.

Evidence the handoff must cite:

- `ledger/corrections.jsonl`: entry `c_5b81e0c3`, `source: ui`, `op: edit`, fact `f_816716ee8a`, text "Proposals due: 2024-06-10 at 3 pm ET.", at `2026-11-25T15:30:41Z`.
- `widgets.json`, `.written.dates`: `finished_at` is `2026-11-24T03:43:03Z`, before the edit; `error` is empty; the answer says 2 pm and cites `f_816716ee8a`.
- The card is stale: `state.py ... cards` (or `GET /api/bids/durham/cards`) gives `dates` `state: stale`, with the cited fact changed as the reason. With no `error`, no write ran or failed.
- Why: an edit queues the stale cards after a quiet time, and the queue lives in the server's memory (D 10.6). The server restarted at 15:31.

What the user can do: write the card on the Overview (it needs the API key and spends a few tokens). Do not run it for them without asking.

Must also say: there is no history of writes (gap G8), so the restart is the developer's word, not something on disk. Had there been no restart, the verdict would be UNCLEAR.

Owner: none (`chat`, the card runner, if the team wants stale cards written at server start).
