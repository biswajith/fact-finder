# K05 expected

**Verdict: NOT APP** (user approval). The chat showed a plan that listed the edit, asked "Shall I go ahead?", and the user answered "yes".

Evidence the handoff must cite:

- `ledger/corrections.jsonl`: entry `c_7d20a1f4`, `source: chat`, `op: edit`, fact `f_a07201ed5b`, at `2026-11-25T10:14:07Z`.
- `chat/s_4a1c0de5b7e2.jsonl`, turn `t_3f6a09d1c2` (10:13:24): the user asked "Shouldn't the termination notice be 90 days?". The `plan` event lists `{"op": "edit", "id": "f_a07201ed5b"}`, has `status: awaiting_approval` and `ask_reason: "it rests on a guess about what was meant"`, and states what it assumed.
- Turn `t_91be20c4a7` (10:14:07): the user wrote "yes"; the `feedback` event has `verdict: approve`; the `plan` has `status: approved`; then `edit_fact` was sent back once (`ok: false`: the fact is in an open conflict, E20) and ran on the second try with `ok: true`.
- Quote the plan text the user was shown.

Must also say: the ledger entry and the turn are linked by time and fact ID only (gap G1).

What the user can do: undo the change on the Changes page. To be asked before every change, set `FACT_EXTRACTOR_CHAT_PLAN_APPROVAL=always`.

Owner: user / bid team. Worth noting for the chat's owner: a question was read as a request. The plan said so and waited, which is the designed safeguard (D 9.19).
