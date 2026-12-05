> Archived (2026-12-05): built, or superseded. The code as built is described in DECISIONS 9.26.

# Chat speed plan (2026-12-02)

**Outcome (after review):** built changes 1 (in the stricter form below), 2 and the first-token logging of 4; deferred the
stall retry of 4 and change 3. Recorded as DECISIONS 9.26. The review's findings that changed change 1: an empty `changes`
does not mean nothing changes (add and raise need no entry); a scan of the step text for tool names would not fire; the
explore prompt said the opposite of `ready`. So change 1 needs a one-step plan, a closed `answer_only` (the explore prompt now
asks for it), no assumption, a plan from `propose_plan`, a compose step, and every named fact read with its text.

Goal: a planned chat turn takes about 8 s instead of 14 s for a question that only reads, and about 1.5 s less for one
that changes facts, without losing accuracy. The plan, the stop for changes, the judge, the listed-changes rule, the search
by meaning and the breakdown stay (DECISIONS 9.14 to 9.19, 9.24, 9.25). Testing is manual (the user's call); no model eval run.

## Where the time goes today

Caldera, "What is contract value for this customer?", 14.0 s, 7 model calls (`runs/_bids/caldera/chat/s_ef216e07aad3.jsonl`):

| Step | Time | |
|---|---|---|
| breakdown call | 2.3 s | new 9.32 |
| search of the parts | 0.5 s | embeds the queries (9.31) |
| plan_explore r1 | 1.7 s | get_values, get_fact (4 facts), list_conflicts |
| plan_explore r2 | 2.9 s | propose_plan, changes [] |
| loop r1 | 1.3 s | get_fact of the same 4 facts again |
| loop r2 | 1.0 s | update_plan done=[1,2] only |
| loop r3 | 1.4 s | a draft reply, no tools; thrown away |
| compose | 2.8 s | the reply shown |

Across 243 logged calls: median 1.5 s, 95th percentile 3.4 s. One insurance turn had a 24 s loop call (201 tokens, 8
tokens/s; median 63/s): OpenAI, on a draft that compose then replaced.

## Changes

### 1. A plan that changes nothing and is ready is answered at once (saves ~3-4 s, 3 calls)

`propose_plan` gets one more closed field, `ready` (bool): "the lookups above already give everything every step needs;
no step needs another tool (a chart, a summary, more lookups)". The model judges; code decides (D 0.2).

In `turn._explore`, after `take`, when the plan does not wait (`ask_reason` empty), code takes the fast path only if all hold:
- `ready` is true;
- `route.changes` is empty (nothing to change, so nothing for `guards.unmade` to check);
- every fact ID the steps and findings name appears in a tool result of this turn's lookups (`s.explored` tool messages);
- the steps name no tool that makes something (`chart`, `summarise`, `generate_summary`) — checked by name in the step text,
  as a second guard on `ready`.

Fast path: SHOW the plan as now (D 9.14: every message gets a plan), mark every step done (the plan event shows them done),
then go straight to the compose call with the explored conversation plus the shown plan, with no loop rounds. A failed
compose falls back to running the loop as today (no draft exists to fall back on). Logged: `route` note "answered from
the lookups".

Anything else carries the plan out as today.

### 2. No draft round after the last step (saves ~1.4 s per carried-out plan)

In `rounds.run_rounds`: after a round whose tool calls were only `update_plan` and left every step done, and with no listed
change still unmade (`guards.unmade` empty), the next step is compose, not another loop call. A failed compose then runs
one loop call for the draft, as the fallback. A plan with listed changes still unmade keeps today's path (NOT_MADE send-back).

### 3. A leaner breakdown (saves ~1 s and ~half the extra tokens)

`breakdown.py`: at most 4 parts (was 6); each part's search 3 hits (was the multi-query cap of 6); the question itself is not
searched there (the planner searches it). The Caldera target-ARR part still finds its fact first (the part asks by the
value's name).

### 4. Time to the first token, and a stall retry (cuts OpenAI spikes)

`llm/chat.py`: log the time to the first chunk on every call (`first_token_seconds` on `llm_call`). If no chunk arrives in
10 s, close the stream and make the call again once, when nothing was yielded yet (same rule as the runaway cut, 9.30).

## What does not change

The plan for every message; the stop for risky changes; the judge; listed changes and the NOT_MADE send-back; compose
with reasoning; meaning search; the breakdown idea; round limits.

## Risks to accuracy, and their guards

- Fast path answers without a lookup the loop would have made. Guards: `ready` from the model, every named fact already in a
  tool result, no making-tool in the steps, no changes. The model's `ready` can be wrong; the fact-ID guard is the hard one.
- Compose answers from the explored context: the same context the loop would have answered from, plus the shown plan.
- Skipping the draft loses nothing shown: the draft was never shown when compose succeeded.
- Breakdown with fewer hits may miss a part's fact ranked 4-6. Manual check: the Caldera contract-value question.

## Manual test list (for the user)

1. Caldera "What is the contract value for the 3 year term?" → finds target ARR and the 18% discount; time.
2. Caldera "List all the insurance requirements" → full list; time.
3. Durham "can you draw a gantt chart of the timelines" → not on the fast path (chart); chart drawn.
4. A change: Durham "change the proposal due date to June 24" → waits for a yes, then edits; no draft call in the log.
5. The dev page's chat tab: `first_token_seconds` on each call; the fast-path note on a read-only turn.

## Docs

DECISIONS 9.26 (fast path, no draft, leaner breakdown, first token and stall retry), CHAT.md, the recorded prompts
(`propose_plan` gains `ready`).
