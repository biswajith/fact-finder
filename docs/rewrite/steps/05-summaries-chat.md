# Step 4: `summaries/` and `chat/`

Goal: one summary service, and a chat agent with only the `plan` path, split into
files of one job each. This replaces `units.py`'s BRIEF/SECTIONS,
`web/summaries.py`, `web/agent.py`, `web/planning.py`, `web/points.py`,
`web/consistency.py`, `web/chatlog.py` and `web/pricing.py`.

## `summaries/`

```
summaries/
  sections.py  section definitions: buyer, submission, gates, scoring, clarifications,
               contract, requirements, key dates; fixed rows each; membership by category,
               `also`, flags (unclear -> clarifications); deleted/replaced excluded
  prompt.py    BRIEF prompt (verbatim from units.py) and Key dates prompt (one row per event)
  parse.py     rows, one complete item per semicolon, "not stated" items dropped, repeats joined
  check.py     figure check of each row against its cited facts (text.normalize, number words)
  service.py   build(section) / stale fingerprint / background worker per bid
```

| Change | Why |
| --- | --- |
| Generated at bid level after `build`, not inside extraction | One pipeline instead of two |
| The first five sections are generated as part of `process` (as today), contract and requirements on request | |
| Rows that fail the check show the cited facts, marked "Not verified" with the failing figure | — |
| Decisions on conflicts and set values are part of the fingerprint | — |
| A failed rebuild keeps the old rows | — |
| Calls go through `llm/` and `CallLog` | Rebuild cost shows on the developer page, which it does not today |

## `chat/`

```
chat/
  prompt.py    system prompt (rules 1-13, categories, flags, answer form), state message,
               one-line answer-form reminder before each customer message
  search.py    squared-rarity ranking, heading searched with rows, x1.25 for fact text,
               25% cut, multi-query (<=10, 6 each), section mode (<=50), sent_before, more
  points.py    whole point: list/same siblings, linked facts (disagreements first, <=12),
               open conflicts, source and speaker
  tools.py     tool arg models (pydantic) -> JSON schema from the model (harness R23);
               handlers call ledger.service / summaries.service / search only
  guards.py    edit drops figures -> refuse unless values_removed; fact in open conflict -> send
               back once to resolve_conflict; record facts need a plan entry; unlisted change ->
               refused; add_fact with no resolvable citation -> refused
  plan.py      propose_plan(steps, findings, changes, assumed, question) validation; update_plan;
               approval policy risky|always|never; approval judge (approve/revise/cancel/new_request
               via llm.DecisionsClient; anything short of a confident approve = revise)
  turn.py      the turn: store user msg -> pending plan? judge -> look (<=4 read-only rounds) ->
               propose -> wait or act (<=16 rounds, last round tools sent but off) -> compose
               (no tools, low effort; draft is the fallback) -> clean blocks -> store
  history.py   block trimming (40 whole, then jumps of 20, starts on a user message), cache key
  blocks.py    [[source:]] / [[timeline:]] cleaning
  log.py       session/turn events (same event shapes as today), never raises
```

What goes:

- the router and its near-cut-off rule
- `light`, `direct` and `auto`
- plan approval by mode, the heavy→light fallback, and `MAX_REPLANS` (only if a
  plan may be re-proposed, as now)
- the `inspect.signature` probing

What stays, measured:

- **look before planning**
- **plans list their changes:** an unlisted change is refused
- **`assumed`**
- **drivers first**
- **the compose call**
- **no reasoning in the tool loop:** gpt-6-luna returns 400 with tools plus
  effort
- **tool errors returned to the model**
- **the stream always ends with `done`**

The turn is an explicit state machine with a test per transition. Today it is a
230-line function (`agent.chat`, agent.py:1377–1607).

## Known weak spots (DECISIONS §9.27)

Carried forward as chat-eval cases, not fixed in this step:

- a value corrected in two RFP facts is sometimes changed in only one
- "resolve all conflicts" sometimes neither changes anything nor asks

## Tests

Ported, split by file:

- `test_web_agent.py`, `test_web_planning.py` (plan path only),
  `test_web_points.py`, `test_web_consistency.py`, `test_web_chatlog.py`,
  `test_web_summaries.py`

New:

- `test_turn.py` (state machine)
- `test_search_ranking.py`, which pins the ranking on a fixed fact set
- `test_prompt_bytes.py`: the system prompt and the tool schemas equal the golden
  recording. If pydantic-generated tool schemas differ in bytes from the
  hand-written ones, the plan is to accept the new bytes once and re-measure in
  the gate. The prompt stays verbatim.

## Gate

All checks are offline.

- **Prompt and tool bytes.** The system prompt, the state message and the tool
  schemas equal the golden recording. If pydantic-generated schemas differ in
  bytes, list the difference in the commit message for review. A live re-measure
  is then due on `main` after the merge.
- **Scripted chat turn.** It gives the same event sequence and tool calls as the
  golden one.
- **chat-eval offline.** `--list` resolves every case against the golden Durham
  bid copy.
- **Cleanup.** The old `web/` agent, planning, points, consistency, chatlog,
  pricing and summaries modules are deleted.

The live check runs after the merge, on `main`: chat-eval against
`runs/_chateval/merged-plan-5x` (plan 137/170).
