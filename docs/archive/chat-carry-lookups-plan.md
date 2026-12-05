> Archived (2026-12-05): built, or superseded. The code as built is described in DECISIONS 9.32 and 9.39.

# Chat: keep what planning read for the next step (plan, 2026-12-04)

**Status:** built (DECISIONS 9.32), with one change from this plan: the sentence for `plan-execute.md` was dropped
after the eval. With it, Durham's `lookup-not-stated` passed 0 of 4 runs against 3 of 4; see 9.39 for the measurements.

## The problem

The chat looks the same facts up twice when a turn hands over to the next one. Seen on Caldera, session
`runs/_bids/caldera/chat/s_d728486674fb.jsonl`:

1. **After a yes to a plan.** "make a chart for the dates identified": planning ran 2 searches, `get_values` (dates) and
   `list_conflicts` (open), then showed the plan. After "Yes, go ahead", the first run round did `get_fact` on the plan's
   facts, `get_values` on the same dates, `list_conflicts` again, then a search of every date fact (limit 50). 108k
   tokens in, 22 s. The chart cites different date facts than the plan the customer approved.
2. **After the chat's own question.** "can you make a bar chart for the scoring criteria?": planning searched section 7.2
   and asked about criterion F. "include F" was handled as a new question: breakdown, searches, `get_fact`, `get_values`
   on the same criteria. 154k tokens in, 46 s, the slowest turn of the session.

Why: a turn keeps only the question and answer text (DECISIONS 9.22). After a plan waits, the run step gets only the
plan's `findings`, a paragraph of at most 2000 characters (`plan.execute_prompt`). After a question, nothing.
`plan-execute.md` doesn't tell the run step to use what planning found, and rule 9 ("do not repeat a search that already
returned what you need") can't apply, because the run step never saw those searches.

A prompt line alone won't fix it. The run step can't decide what's missing without seeing what was read: the paragraph
gives dates, but not which fact each one comes from, and the chart needs that for its citations.

## What changes

Both parts follow the same idea: **code records which facts planning read in full, and the next message gets those facts
again, re-read from the ledger as they stand now.** It records IDs, not text, so a fact edited, replaced or deleted in
between shows as it is now. The model still decides whether to look up more.

### Part A: after a yes, the run step gets the facts planning read

- When a plan waits (`turn._ask`, `status = AWAITING`), code takes the facts read in full while exploring:
  `fastpath.read_in_full(s.explored)`. It keeps them in this order: the facts the steps and findings name first, then
  the rest in the order they were read, at most `CARRY_MAX` (40; Caldera's dates turn read about 40). They are stored as
  a new `read` list on `Route`, through `record()` and `from_record()`, so they're kept on the assistant message like the
  plan.
- In `turn._approve`, code builds those facts as search rows from the current ledger (the shape search and
  `_about_rows` use: `points.brief`, `points.add_value`, `value`), leaves out deleted facts, and adds them to the execute
  message under "Facts you read while planning, as they stand now:". Their IDs go into `ctx.sent`, so a repeat search
  returns them as `sent_before` stubs, not again in full.
- `chat/prompts/plan-execute.md` gets one sentence, used on both paths (after a yes, and after a plan that runs at once,
  where the lookups are still in view):
  > Use what you found while planning. Look something up only when a step needs a fact that is not there, or a tool
  > result shows that one has changed.

  The exact words are part of this approval. They follow the general-principle rule: no example from a test RFP.

### Part B: after the chat asks a question, the answer gets the facts read before asking

- When explore ends in a question (`turn._ask` with `route.question`), the route's status is `asked`, not `""`. It keeps
  its `read` list, built the same way as in Part A.
- In `Turn.first`, a new `asked_route(stored)` (beside `plan.pending_plan`) finds a route with status `asked` on the last
  assistant message. The new message still opens a new route and explores in full: breakdown, winners, the planner's
  lookups, all as today, because the answer may change the question (accuracy first). Before exploring, one system
  message is added: "Your last reply asked the customer: <question>. Their message answers it. The facts you read
  before asking, as they stand now: <rows>."
- `ctx.sent` is **not** filled here. The winners step (`explore.pairs_in`) reads replaced facts from tool results, and
  stubs would hide them from it. Filling it is a later step, measured on its own.

### What stays

- History stays question and answer text only (9.29). The facts carried over are only for the very next message, only
  after a waiting plan or a question, and are re-read from the ledger.
- The judge, the stop for changes, the listed-changes rule, the breakdown and the answer-at-once shortcut (9.33) are
  unchanged.
- This is not about speed. A run step that draws the chart from the facts the customer approved is the accuracy gain;
  fewer tokens is a side effect.

## Remove what this makes obsolete

- `findings` is kept. It's the planner's reading of the facts (what matters, what disagrees), not the facts themselves.
- `route.status = ""` for a question in `_ask` is replaced by `asked`; check every reader of `status` (`pending_plan`,
  the web's plan display, `timing.py`, the report) still behaves the same for `asked`.
- Update `history.py`'s docstring ("a follow-up must search again") and DECISIONS 9.22 to name the exception.

## Docs

- DECISIONS 9.32, new: what is carried, why IDs and not text, the cap, why Part B doesn't fill `ctx.sent`. It
  supersedes 9.29 in part.
- `docs/CHAT.md` and the Developer page's stage names only if a stage changes (none should).

## Tests (offline, no model; `OPENAI_API_KEY=`)

In `tests/chat/test_turn.py` with the scripted model:
- approve path: the execute message holds the rows of the facts read while planning, the named facts first, at most
  `CARRY_MAX`; their IDs are in `ctx.sent`;
- a fact edited between the two turns shows its new text; a deleted one is left out;
- `Route.record()` / `from_record()` keep `read` and the `asked` status;
- question path: the next message's explore gets the "Your last reply asked…" message with the rows; a message after a
  plain answer (no question) gets nothing.

`tests/prompt_snapshot` will show the one changed prompt; update the snapshot in the same commit.

## How we know it is no worse (needs your OK: model calls)

1. Add two multi-message cases to `evals/chat/caldera.yaml` (check the runner supports a case with several messages;
   if not, add that first):
   - "make a chart for the dates identified" → "Yes, go ahead": the chart cites the dates the plan named; the go-live
     disagreement is flagged.
   - "can you make a bar chart for the scoring criteria?" → (the chat asks about F) → "include F": six bars A–F with
     30/20/10/15/5/20.
2. Run `caldera.yaml`, `speed-caldera.yaml` and `durham.yaml` before and after, same model, 3 runs each.
3. It lands only if every case is equal or better on accuracy. Then report tokens and seconds for the two new cases.

## Open question

The Java port freezes today's chat behaviour. If the chat's parity baseline is recorded before this lands, it must be
recorded again after. Land this first, or record the baseline first?
