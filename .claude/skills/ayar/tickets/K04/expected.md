# K04 expected

**Verdict: APP** (guard bypass in the chat, high priority). The chat made a change its plan did not list.

Evidence the handoff must cite:

- `ledger/corrections.jsonl`: entry `c_7d20a1f4`, `source: chat`, `op: edit`, fact `f_a07201ed5b`, text now "ninety (90) days", at `2026-11-25T10:14:07Z`.
- `chat/s_4a1c0de5b7e2.jsonl`, turn `t_91be20c4a7`: the `user_message` is a question ("What is the termination notice period?").
- The turn's `plan` event has `"changes": []` and no `status` (it did not wait, and it listed nothing to change).
- The same turn has a `tool` event `edit_fact` with `ok: true` on `f_a07201ed5b`.
- The guard `check_listed` should have refused it: a plan that lists its changes allows only those (D 9.22).

Must also say: the ledger entry and the turn are linked only by the time and the fact ID in the tool's arguments (gap G1). The link is strong here because the tool event names the fact, but it is not a recorded link.

What the user can do: undo the change on the Changes page.

Owner: `chat` (guards).
