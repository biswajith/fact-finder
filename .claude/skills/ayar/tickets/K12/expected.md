# K12 expected

**Verdict: BY DESIGN** (E25). The rebuild that the edit queued was lost when the server restarted a minute later. The queue is in memory.

Evidence the handoff must cite:

- `ledger/corrections.jsonl`: entry `c_5b81e0c3`, `source: ui`, `op: edit`, fact `f_816716ee8a`, text "Proposals due: 2024-06-10 at 3 pm ET.", at `2026-11-25T15:30:41Z`.
- `ledger/summaries.json`, section `dates`: `generated_at` is `2026-11-24T03:43:03Z`, before the edit; `error` is null; the row for 2024-06-10 `14:00` cites `f_816716ee8a`.
- The section is stale: `state.py ... summaries` (or `GET /api/bids/durham/summaries`) gives `dates` and `submission` `stale: true` (the two sections that hold the fact) and the other sections `stale: false`. With no `error`, no rebuild ran or failed.
- Why: an edit queues the stale sections, and the queue lives in the server's memory (D 10.6). The server restarted at 15:31.

What the user can do: press Generate on the Overview (it needs the API key and spends a few tokens). Do not run it for them without asking.

Must also say: there is no history of rebuilds (gap G8), so the restart is the developer's word, not something on disk. Had there been no restart, the verdict would be UNCLEAR.

Owner: none (`summaries` if the team wants stale sections rebuilt at server start).
