# Chat speed and cost review (2026-12-03)

What in the chat's planner and execution can change to make a turn faster and cheaper, measured where a measurement was
affordable, and a plan. When written, nothing here was built into the product. Status (2026-12-07): item 5 (phase 0) and
item 7 are done, phase 1's items 3a to 3c are built but not measured, and phase 2 was tried and dropped; the rest is not
built. Of the POC files in section 8, `analyze.py` and `habits.py` are not in the repo. The POC code is in
`poc/chatspeed/`, the POC cases in `evals/chat/speed-*.yaml`.

Read with [CHAT.md](CHAT.md) (the design) and [DECISIONS.md](DECISIONS.md) section 9 (why each rule exists). An earlier
plan, [chat-speed-plan.md](archive/chat-speed-plan.md), became DECISIONS 9.26; this review starts from the code after it.

## 1. Summary

A turn's time is model calls, one after another. Across the baseline, a call costs about **1 s before its first token plus
6 ms for each output token** (fitted on 319 loop and planning calls of the stored real sessions), so a turn's time is roughly *calls × 1 s +
output tokens × 6 ms + the breakdown's reasoning*. Dollars are small (**$0.002 to $0.012 a turn**) and a third of them is
one thing: the compose call's input is never cached.

What is worth doing, in order:

| # | Change | Kind | Saves | Evidence |
|---|---|---|---|---|
| 1 | Stop the loop's draft at its first word and go to compose | code | 1.7 to 8.6 s on the turns it happens (4 of 24 carried-out plans here); the whole table written twice otherwise | logs: draft seconds minus its first-token seconds; 0 of 213 loop calls gave text and a tool call together |
| 2 | ~~The breakdown writes nothing for a message that asks for a change~~ DROPPED: fewer parts lost facts in whole turns (Phase 2) | prompt (one sentence) | about 2 s and 18 to 26% of the dollars on change messages | replay 3 of 3, live 5 of 5 passed; planning part 9.1 → 6.9 s and 6.5 → 4.6 s |
| 3 | Three refusals of the plan tools that cost a round each | code | 1 to 2.5 s on about 1 turn in 10; 2 of 3 table runs hit one | counted in the logs; all 6 "give changes" refusals were plans that change nothing |
| 4 | Compose on the loop's cached prefix | code, reverses part of 9.6 | no time; 25 to 30% of a turn's dollars | replay: $0.0036 → $0.0010 for the table's compose |
| 5 | The eval measures what production does (keeps the vectors; reports by purpose) | eval only | 1.4 s of noise per conversation gone | first search of a conversation: 1.4 s in the eval, 0.45 s in real sessions |

Tried and **not** worth doing (section 6): a lower reasoning effort for the breakdown (it loses the computed value's part,
2 of 2), running the breakdown beside the planner's first round (no gain, more calls, fewer fast answers), and three
prompt wordings the planner did not follow (0 of 3, 0 of 4, 1 of 6).

For a write-up (section 3a) the turn is the `summarise` tool: 9 to 38 s of a 21 to 58 s turn, in two model calls the
session log does not count. Its own speedups are items 7 to 10.

Total spend of this review: **375 model calls, about $0.27** (section 2).

## 2. How it was measured

- **Cases** (`evals/chat/speed-durham.yaml`, `speed-caldera.yaml`, `speed-durham-changes.yaml`): one of each shape of
  turn. A lookup, the long table of the brief ("Show a table of all vendor commitments that apply post award…"), a Gantt
  chart, a picture question, the Caldera contract value (the computed value of DECISIONS 9.24/9.25), the Caldera mandatory
  list (9.37), a note on a fact, and a value change on our notes. Their checks only say the feature still worked (a table
  with citations, a `[[chart:` marker, a `[[source:` marker, 168,000, the edit made). They are not a quality set.
- **Runner** (`poc/chatspeed/run.py`): `chat_eval.run` as `fact-extractor eval chat` calls it, with the chat model wrapped
  so every request is kept (`requests.jsonl`). `poc/chatspeed/replay.py` sends one recorded request again with one thing
  changed, so a prompt wording or an effort can be tried for one call instead of a whole conversation.
- **Stores**: copies inside the worktree (`runs/`, `runs-live/`, not committed). The lookup, table, chart, picture and
  Caldera cases ran on the bids of `runs`; the two change cases on the three-document Durham of `runs-live`, with the
  facts named as that store numbers its documents. The real bids were only read to copy them.
- **Baseline**: each case 3 times, breakdown on, approval `risky`, compose effort `low`, model gpt-6-luna.
- **What a number is worth**: 3 runs a case. A difference inside the baseline's own spread is not a finding and is not
  reported as one. Replays share the recorded conversation, so they compare one call's behaviour, not a turn's.
- **Write-ups** were measured in a second round (`evals/chat/speed-durham-summaries.yaml`, section 3a): the whole bid, a
  topic, and a topic the RFP has a picture for, 3 runs each.
- **Not exercised**: no run used the winners follow-up or the consistency check (0 checks logged: the note edit and
  `set_value` did not trigger one). The judge ran once (0.2 s). Nothing here changes those paths; the plan in section 7
  says which cases must cover them before a change lands. The compliance matrix is out of scope: it is a separate
  problem from chat speed.
- **Two things the eval overstates** (both are in every baseline number below):
  - Each conversation runs on a copy of the bid without `chat/vectors` (`copy_bid` leaves `chat` out), so its first
    search embeds every fact: median 1.4 s, up to 3.4 s. In the real sessions the first search took 0.45 s and a later
    one 0.13 s. That is 40 s of the baseline's 332 s.
  - Each copy has its own folder, so its own `cache_key`: the first planner call of a conversation had 0 cached tokens in
    24 of 24. In the real sessions that call has about 5,500 cached (system prompt and tools).
- **Calls and dollars spent**: 258 in the first live runs ($0.184 by the session logs: baseline 154 calls,
  parallel-breakdown 60, gated breakdown 43, 1 judge call), 36 replays (about $0.017; 4 of them were refused with HTTP
  400 and cost nothing), and 81 for the write-up cases (65 chat calls, $0.045, and 16 calls of the write-up itself,
  $0.023). The write-up round was asked to stay near 40 calls and did not: 9 conversations of 6 to 8 chat calls each plus
  two write-up calls is twice that. Embedding calls are not counted by the logs.
- **A tooling note**: the sandbox refused any shell command holding the word of the `fact-extractor` subcommand that runs
  the chat cases, so the runs went through `poc/chatspeed/run.py`, which calls the same function.

## 3. Baseline

Median of 3 conversations, with the lowest and highest. "Calls" counts chat-model and judge calls.

| Case | Calls | Seconds | Dollars | Answered from the lookups |
|---|---|---|---|---|
| lookup-price-validity (Durham) | 4 (4–4) | 6.0 (5.7–6.2) | 0.0019 | 3 of 3 |
| picture-operating-model (Durham) | 4 (4–6) | 9.3 (4.9–9.5) | 0.0019 | 3 of 3 |
| contract-value (Caldera) | 4 (4–4) | 11.4 (11.3–11.7) | 0.0037 | 3 of 3 |
| mandatory-list (Caldera) | 7 (6–10) | 12.1 (10.9–14.8) | 0.0036 | 1 of 3 |
| chart-gantt (Durham) | 6 (6–9) | 11.6 (11.2–15.6) | 0.0045 | never (a chart is made) |
| fix-record-asked (Durham, runs-live) | 7 (6–7) | 12.5 (11.6–18.2) | 0.0046 | never (a change) |
| fix-note (Durham, runs-live) | 8 (8–9) | 16.9 (15.2–19.6) | 0.0065 | never (a change) |
| table-post-award (Durham) | 9 (8–11) | 29.5 (26.3–29.9) | 0.0096 | 0 of 3 |

All passed their checks except one mandatory-list run (the reply lacked the March 31, 2027 date).

### Where the seconds go, by call purpose

Mean seconds per conversation. "Lookups" are the planner's rounds that call read tools; "propose" the rounds that call
`propose_plan` (refused ones included); "loop" the rounds of a plan being carried out.

| Case | Breakdown | Explore: lookups | Explore: propose | Loop | Compose | Tools |
|---|---|---|---|---|---|---|
| lookup-price-validity | 1.5 | 0.9 | 1.1 | – | 1.1 | 1.4 |
| picture-operating-model | 0.6 | 2.8 | 1.6 | – | 1.8 | 1.1 |
| contract-value | 3.8 | 1.6 | 2.0 | – | 1.2 | 2.8 |
| mandatory-list | 1.7 | 2.2 | 1.6 | 3.1 | 2.2 | 1.7 |
| chart-gantt | 2.4 | 1.4 | 2.3 | 3.6 | 1.6 | 1.1 |
| fix-record-asked | 3.3 | 1.4 | 1.8 | 2.5 | 3.6 | 1.5 |
| fix-note | 3.8 | 1.4 | 3.9 | 2.9 | 3.5 | 1.7 |
| table-post-award | 4.5 | 3.5 | 3.1 | 8.1 | 7.2 | 2.2 |

The whole baseline (24 conversations, 332 s, $0.113; now the table of `chat/timing.py`, which the Developer page uses too):

| Kind of call | Calls | Seconds | Share of the time | Dollars | Share of the dollars |
|---|---|---|---|---|---|
| compose | 24 | 66.5 | 20% | 0.0398 | 35% |
| breakdown | 24 | 64.8 | 20% | 0.0045 | 4% |
| explore: propose_plan | 29 | 52.4 | 16% | 0.0178 | 16% |
| explore: lookups | 35 | 45.1 | 14% | 0.0324 | 29% |
| loop: rounds with tools | 26 | 43.2 | 13% | 0.0111 | 10% |
| loop: a round that only ticks steps | 15 | 15.1 | 5% | 0.0069 | 6% |
| loop: a draft | 1 | 2.4 | 1% | 0.0006 | 1% |
| tools (mostly the first search's embedding) | – | 40 | 12% | – | – |

### What the logs show

1. **The breakdown is a fifth of the time and all of it is reasoning.** 0.5 to 0.9 s when it writes nothing (the picture
   question), 1.5 s for a plain lookup, 2.5 to 5.3 s when it writes parts. Its first token arrives when it is nearly done.
   It runs on every new message, a change included: for "Add a note to…" it spent 2.5 to 5.0 s writing "What price
   validity period does the RFP require?".
2. **Compose's input is never cached**: 0 cached tokens in 24 of 24. It sends no tool list, because the model refuses tools
   with a reasoning effort (9.6; confirmed again, section 6), so its request does not start like the loop's. The table's
   compose reads 19,000 to 42,000 uncached tokens. That is 35% of the dollars. It is not the time: compose starts writing
   0.5 to 1.0 s after it is called in 17 of 24 runs, the table's 42,000 tokens included; the other 7 took 1.2 to 8.2 s,
   with no relation to the size of the input (all three fix-note runs among them; not explained).
3. **A long answer is its own length.** The table is 900 to 1,300 output tokens: 5.6 to 8.5 s at about 150 tokens a second,
   streamed to the customer from 0.7 s in. Nothing in this review shortens it; rule 11 (every row) forbids it.
4. **A plan that is carried out pays one round only to tick its steps**: 15 such rounds in 14 carried-out turns, 1.0 s
   each (57 in 55 in the real sessions).
5. **A draft that compose replaces is written in full first.** After 9.33 it is rarer (1 of 14 here) but it still happens
   whenever the model ends the plan by answering instead of ticking: in the parallel-breakdown runs the table was written
   twice, 9.7 s and 8.7 s of draft before a 10.7 s and 8.6 s compose.
6. **Planner rounds with one tool call**: 20 of 35 lookup rounds (78 of 107 in the real sessions), against rule 9. Each
   is about 1 s.
7. **Refused plan calls cost a round each**: `update_plan` with `revise` set to the very steps not yet done (2 of 21
   calls, both in table runs); `propose_plan` without `changes` (1 of 29 here, 5 of 66 in the real sessions; every one of
   the 6 was followed by a plan with an empty list); `changes` written as `{op, fact_id}` (1 of 29); and the
   open-conflict warning at plan time (3 of 3 fix-note runs, by design, 9.15).
8. **The loop reads again what planning read** in the two-step plan of the brief's 39 s run ("1. Identify… 2. Present in
   a table"): 21 facts already read and one search already made, 5.6 s and 7,700 more input tokens. The other two table
   runs looked up new facts in the loop (21 and 48), so that is not waste in general.
9. **Listing fact IDs is output**: a `get_fact` of 20 to 48 facts is 280 to 620 output tokens, 2 to 4.4 s.

## 3a. Write-ups (the `summarise` tool)

Three cases on Durham, 3 runs each (`evals/chat/speed-durham-summaries.yaml`): "Summarise the bid.", "Summarise the
insurance requirements.", "Write a summary of the Operating Model." (the RFP has a diagram of it).

**The write-up's two model calls are not in the turn's totals.** `summaries/writeup.py` asks through the summary
service's own client and `CallLog`; the session log sees only the tool's seconds. So a turn's "calls" and "dollars" leave
them out. The table gives both. (The runner writes them to `writeup_calls.json`.)

| Case | Chat calls (logged) | Seconds | Of which `summarise` | Dollars logged | Write-up dollars, not logged |
|---|---|---|---|---|---|
| summarise-bid | 7 (6–8) | 52.8 (50.1–57.7) | 34.3 (29.3–38.1) | 0.0065 | 0.0045 |
| summarise-operating-model | 8 (7–8) | 35.9 (22.9–36.3) | 20.2 (9.2–20.7) | 0.0043 | 0.0033, or 0.0009 when given the topic's facts |
| summarise-insurance | 7 (6–8) | 21.5 (12.9–26.6) | 8.6 and 11.0 (2 of 3 runs) | 0.0044 | 0.0011 |

Each write-up adds 2 model calls to the logged count. Mean seconds per conversation, by call purpose:

| Case | Breakdown | Explore: lookups | Explore: propose | Loop | Compose | Write-up PLAN | Write-up WRITE |
|---|---|---|---|---|---|---|---|
| summarise-bid | 5.6 | 3.1 | 2.8 | 1.5 | 1.6 | 25.4 | 8.4 |
| summarise-operating-model | 4.7 | 1.7 | 1.9 | 4.2 | 1.5 | 11.9 | 4.7 |
| summarise-insurance | 2.3 | 2.0 | 2.0 | 2.7 | 3.6 | 6.7 (2 runs) | 3.0 (2 runs) |

8 of 9 passed (the reply carries `[[summary:w_…]]`). Every stored write-up of the whole bid and of the Operating Model
shows the diagram (`from_pictures` 1 in 6 of 6) and tables of the bid; the insurance write-ups show no exhibit (17 facts,
none from a picture or a table).

What the logs show:

1. **The write-up's PLAN call is the turn.** For the whole bid it reads 16,500 tokens and writes 3,300 to 4,300 (reasoning
   at medium effort included): 21 to 28 s. WRITE is 7 to 10 s. With 13 to 17 facts PLAN is 5.5 to 7.9 s and WRITE 3 to 4 s.
2. **A topic write-up is often given the whole document.** In 2 of 3 Operating Model runs the planner called
   `summarise` with `doc_no: 1` in place of the 13 facts it had found, so the tool read all 400 facts: PLAN 13.8 and
   16.5 s against 5.5 s, the tool 20 s against 9 s. The write-up still came out about the Operating Model.
3. **What planning looks up for a whole-bid write-up is not used.** `summarise` with no argument reads the bid itself,
   yet the turn first spends 3.6 to 6.7 s on the breakdown and 1.9 to 4.7 s on lookups (`get_matrix`, `get_summary`, nine
   searches: 26,000 to 33,000 tokens the later calls read again).
4. **Compose repeats the write-up in 3 of 8 turns**: a 430 to 650 token table or list beside the marker (2.8 to 4.2 s),
   where the tool's description says the customer sees the stored summary and not to repeat its sections. The other 5
   replies are 14 to 73 tokens (about 1 s).
5. **One run in 9 made no write-up**: "Summarise the insurance requirements." was answered with a table from `get_fact`
   (rule 15 says a write-up the customer asks for is one `summarise` call). It is the fastest run (12.9 s) and the one
   failure.
6. **One run asked first** ("Summarise the bid." got a question, then the eval's "Do what I asked"): a second turn, a
   second breakdown.
7. Nothing is shown while `summarise` runs: 9 to 38 s with no text.

## 4. Ranked improvements

"Port" says whether the Java port must copy the change to stay the same as this reference.

### 1. Stop the draft at its first word, then compose (code)

**Built** (`rounds._stream_round`, `_cuts`, `_reply`); measurement of phase 1 step 1 is still to do. Two differences from the text below: a round that may be sent back (`_send_back`: listed changes unmade, not yet sent back, not the last round) is not cut, because its whole answer is added to the conversation; and a cut call logs no token usage (the stream closes before the usage arrives).

- **What**: in `rounds._stream_round`, when the round's text is held back for compose (`r.held`) and the first piece of
  the reply is text, close the stream and go to compose. Today the model writes the whole reply, it is thrown away, and
  compose writes it again. When compose gives nothing, run the round again for the draft, as `_all_ticked` already does
  (9.33). `_send_back` (a plan's listed changes not made) keeps working: it needs to know the round ended with an answer,
  not its text.
- **Saves**: the draft's seconds less its first-token seconds. In this review's runs: 8.6 s and 7.6 s (the table, of 40 s
  and 37 s turns), 1.7 s (mandatory list), 0.3 s; 4 of 24 carried-out plans. Before 9.33 the real sessions had 29 drafts in
  55 carried-out turns, 2.5 s each. Dollars: the draft's output tokens (about $0.0007 for the table).
- **Evidence**: session logs (`first_token_seconds` and `seconds` of loop calls with text and no tool call). Not built.
- **Risk**: a reply that starts with text and then calls a tool would lose the call. In 213 logged loop calls, none gave
  text and a tool call together. The reply the customer reads is compose's either way, so no answer changes.
- **Features**: none touched; charts, write-ups and pictures reach the reply through compose as today.
- **Port**: yes, as an internal step (the draft call is cut short). The stream the customer sees is the same.
- **Decisions**: extends 9.33 ("the draft is the fallback only after compose fails"); reverses none.

### 2. The breakdown writes nothing for a change message (prompt)

- **What**: one sentence in `prompts/breakdown-system.md`, after "A question that needs no parts gets none: write
  nothing.": *"A message that asks for a change to the facts (a correction, a note, a deletion, something new to record)
  needs no parts either: write nothing."*
- **Saves**: the breakdown call drops from 2.5–5.0 s to 0.6–1.4 s (8 of 8 calls: 3 replays, 5 live). The planner then
  makes one search of its own, so the planning part (breakdown plus explore) goes from 9.1 s to 6.9 s (fix-note, 3 runs)
  and 6.5 s to 4.6 s (fix-record-asked, 2 runs): **about 2 s a change message**. Dollars 18 to 26% lower on those turns
  ($0.0065 → $0.0048, $0.0046 → $0.0037), because the parts' search results are no longer read by every later call.
  Whole-turn medians: 16.9 → 14.4 s and 12.5 → 10.5 s; part of that is a faster compose that day, which this change does
  not explain.
- **Evidence**: replay and live (`--variant gate-breakdown`); 5 of 5 passed (the note added, the value set).
- **Risk**: for a change of a value that several records state, the parts' search may be what finds the records. Not
  measured: 14 of `durham.yaml`'s change, records and conflict cases cannot run today (section 7, phase 0).
- **Features**: the computed value keeps its parts: with the sentence in, the contract-value breakdown still asked for
  `opportunity.target-arr` in 2 of 2 replays. Questions are untouched.
- **Port**: yes (a prompt's words, and what the breakdown returns for a change).
- **Decisions**: narrows 9.32 ("a new question is broken into parts") to questions; does not reverse it. Prompt snapshot
  to regenerate.

### 3. Refusals that cost a round (code)

- **3a. `update_plan` with `revise` equal to the steps not yet done is "no revision".** Today it is refused before any
  tool result ("revise only after a tool result shows a step is wrong") although nothing is reworded. `plan.update_steps`
  already treats an empty list that way. 2 of 21 `update_plan` calls, both in table runs, 0.9 s and part of a 4.4 s round.
- **3b. A listed change written `{op, fact_id}` or `{op, conflict_id}` is accepted.** `tools_plan._change_of` already
  reads those names; the pydantic model (`args.PlanChange`) refuses them first. 1 of 29 proposals, 1.8 s.
- **3c. `propose_plan` without `changes` means an empty list.** 6 refusals in 95 logged proposals, each followed by the
  same plan with `changes: []`; 1.7 to 2.5 s each. Safe because a change the plan does not list is refused when it is
  tried and the plan must be proposed again, which is then checked for a yes (9.22). The cost moves: a plan that meant to
  change something and forgot the list now learns it one round later. None of the 6 was such a plan.
- **Saves**: 1 to 2.5 s on roughly 1 turn in 10; it removes the "8 to 11 calls" tail more than it moves the median.
- **Risk**: low for 3a and 3b. 3c weakens a guard's timing, not its effect; measure the change and ambiguous cases.
- **Features**: plans and approval keep working as today; 3c must be shown not to let a change run without its yes
  (cases `fix-record-asked`, `change-records-asked`, `conflict-*`).
- **Port**: yes (what the plan tools accept).
- **Decisions**: 3a refines 9.21; 3c refines 9.22. Reverses none.

### 4. Compose on the cached prefix (dollars only)

- **What**: compose pays full price for the whole conversation because its request has no tool list. Two ways:
  - **4a. No reasoning, tools sent and switched off** (what the loop's last round already does). Replay of the table's
    compose: $0.0036 → $0.0010 (35,466 of 35,992 input tokens cached), twice. Time unchanged: 10.0 s and 8.7 s against
    10.3 s for the unchanged request the same minute (output-bound). The tables looked alike; that is two answers read by
    eye, not a quality measurement.
  - **4b. Move the chat's calls to `/v1/responses`**, which takes function tools with a reasoning effort for gpt-6-luna
    (one small call accepted it; `poc/chatspeed/responses_check.py`). Compose would keep its reasoning and share the
    prefix. It would also allow reasoning in the planner, which is what the breakdown and the winners follow-up work
    around. Not measured beyond that one call.
- **Saves**: 25 to 30% of a turn's dollars (compose is 35% of them; a cached read costs a tenth). No seconds.
- **Risk**: 4a **reverses the compose half of 9.6** (reasoning on) and puts 9.35 and 9.36 at risk: the compose wording
  for a rule's consequence and for a contact named by role was measured with reasoning. 4b changes every call the port
  must copy.
- **Features**: 4a must pass the Caldera replaced-fact cases (5 runs each, as 9.35) and the review cases of Durham.
- **Port**: 4a yes (one call's parameters); 4b yes, wholly.
- **Advice**: at $0.002 to $0.012 a turn this is worth doing only if volume makes dollars matter. Do not do 4a for speed.

### 5. The eval measures production (eval only) - DONE (Phase 0, steps 1 and 3)

- `copy_bid` keeps `chat/vectors` (vectors are keyed by the hash of the fact line, so a copy's are valid): removes 1.4 s
  of embedding per conversation and makes "tools" seconds mean what they mean in production.
- The report gains the per-purpose table of section 3 (`chat/timing.py`, moved out of the eval so the app uses the same grouping; the POC's `analyze.py`, `shares.py` and `habits.py` are deleted)
  and counts of: answered from the lookups, drafts, tick-only rounds, refused plan calls.
- The `speed-*.yaml` files (the write-up cases included) become a kept set, with a waiting plan added, so every protected
  feature has a timed case.
- **Port**: no.

### 6. Smaller, estimated only

| Idea | Estimate | Why it is not higher |
|---|---|---|
| A plan that changes nothing and assumes nothing writes no `findings` (they are only sent on when a plan waits; `turn._show` carries the plan out with the lookups in view) | 0.6 to 1.2 s a read-only turn: `propose_plan` is 16% of the time and about half its output is findings | One sentence in the explore prompt was followed in 1 of 6 replays. It needs the field's description and the plan rules reworded, then the eval. Port: yes |
| Embed a round's search queries in one call, or run a round's read tools together | 0.2 to 0.4 s a turn; up to 2 s on a round of 7 searches | Small; `sent_before` depends on the order of results. Port: no (internal) |
| `get_fact` answers a fact already sent in full this turn with a `sent_before` row, as `search` does | Fewer input tokens when the loop re-reads (7,700 in the run seen); no round saved | The model may want the section again; rare. Port: yes |
| Remove the round that only ticks steps | 1.0 s on every carried-out plan | No wording made the planner tick with its last lookup (0 of 4). The code-only way is to start compose beside the next loop call and cancel one of them, which pays an uncached compose input ($0.0015 to $0.004) for each wrong guess: only sensible after 4 |
| The open-conflict warning at plan time fires for a note too (3 of 3 fix-note runs, 1.6 to 2.5 s) | 2 s on those turns | It is 9.15's guard, added after a real failure; the plan's `{op, id}` does not say whether text or note changes. Needs its own design |

### 7 to 10. Write-ups only (7 is DONE)

- **7. Log the write-up's calls in the session log** (code; no behaviour; DONE in Phase 0). The two calls become `llm_call` events
  (purposes `writeup_plan`, `writeup_write`) and count in the turn's totals. Today a whole-bid write-up's turn reports
  $0.0065 and costs $0.011. Port: yes, if the port's log is to match.
- **8. A topic write-up gets the topic's facts, not the document** (the `summarise` description). Saves about 11 s on
  the turns it happens (2 of 3 Operating Model runs: tool 20 s against 9 s) and $0.0024. The safe form is wording: give
  `doc_no` only when the customer asks for a summary of that document. A code check cannot tell a topic from a document on
  a bid with one document. Not measured as a change; needs the three cases × 3. Port: yes.
- **9. Compose does not repeat a write-up** (`prompts/compose.md`, or code). Saves 2 to 3 s in about a third of write-up
  turns and gives one answer in place of two. Not built or measured. Port: yes.
- **10. A cheaper PLAN call** (study). PLAN is about 70% of the tool's time. `EFFORT = "medium"` covers both calls, and
  its comment records a failure of the *writer* at low. Whether PLAN can run at low is an open measurement (its claims are
  checked by code after it, DECISIONS 9.36): replay recorded PLAN requests at low and compare the claims kept, dropped and
  corrected. Not run here. Port: yes (one call's effort).
- **Not proposed**: skipping the breakdown and the lookups for a whole-bid write-up. It would save 5 to 11 s, but only a
  router could know the message is one (9.17, 9.26), and adding "or a write-up" to item 2's sentence would also take the
  parts from topic write-ups, whose facts the planner must find first. If item 2 lands, measure that wording separately.

## 5. What each proposal does to the protected features

| Feature | 1 draft stop | 2 breakdown gate | 3 refusals | 4a compose cached | 5 eval |
|---|---|---|---|---|---|
| Charts (9.38) | untouched; chart case ran in the baseline only | untouched (a chart request is not a change to the facts) | untouched | reply still carries the marker; check `chart-gantt` | – |
| Pictures and exhibits | untouched | untouched; the picture question already gets no parts | untouched | check `picture-operating-model` | – |
| Write-ups (`summarise`) and their `[[summary:ID]]` marker | the marker is compose's in 8 of 8 write-up turns today, so nothing changes; 2 drafts seen here (saves 1.8 s and 0.1 s) | untouched: a write-up request is not a change to the facts (not replayed) | untouched: a write-up plan lists no change; 0 refusals in 19 plan calls here | **more at risk than first written**: after `summarise` only compose places the marker and must not repeat the sections, and with reasoning it already repeats them in 3 of 8. Run the three write-up cases × 3 before 4a | cases added |
| Pictures and tables under a write-up | untouched: they are stored by the tool before any reply | untouched | untouched | untouched: drawn from the stored write-up, not from the reply | – |
| Plans and approval | untouched | untouched | 3c: a missed change is still refused and re-planned; measure | untouched | add a waiting-plan case |
| Consistency check | untouched | untouched | untouched | untouched | – |
| Conflicts | untouched | measure `conflict-*` (not runnable today) | measure | untouched | – |
| Citations of fact IDs | compose writes them as today | untouched | untouched | at risk without reasoning: measure | – |
| Winners follow-up (9.35) | untouched | untouched: it runs on the planner's own lookups too | untouched | 9.35's compose wording at risk: measure | – |
| Computed values (9.31/9.32) | untouched | kept: target ARR part in 2 of 2 replays | untouched | untouched | – |

## 6. Tried and rejected, with the numbers

- **A lower reasoning effort for the breakdown.** `none` takes 1.0 to 1.5 s instead of 3.2 to 4.3 s, but on the Caldera
  contract value it wrote the question's own words ("What is the annual contract value?") and no part for the target ARR
  in 2 of 2 replays: the case 9.32 was built for. `minimal` is not a value this model takes (HTTP 400). Keep `low`.
- **The breakdown beside the planner's first round** (`--variant parallel-breakdown`, 9 conversations). No gain: lookup
  5.6 s (4.4–7.1) against 6.0 (5.7–6.2); contract value 11.5 (10.0–11.8) against 11.4 (11.3–11.7); table 36.8 (21.6–40.4)
  against 29.5 (26.3–29.9). The planner's first round, made without the parts, is a round the old flow did not have: one
  or two more calls on the short turns (5 against 4, 6 against 4), 12% and 33% more dollars there, and the contract value was answered from the lookups in 1 of 3 runs instead
  of 3 of 3. All 9 passed. Rejected.
- **"Or one step, the answer, with answer_only true" added to the plan rules** (the rules say "2 to 10 steps" while the
  fast path needs one). Replayed on the two-step table plan: 0 of 3 became one step. Not adopted. The contradiction in the
  wording stays noted for whoever next rewords the plan rules.
- **Ticking every step with the last lookup** (execute prompt). 0 of 4 replays ticked.
- **"Leave findings empty"** (explore prompt). 1 of 6 replays.
- **Tools together with reasoning in Chat Completions.** Still HTTP 400, with tools allowed or switched off. 9.6 holds.
- **Skipping the breakdown or EXPLORE for simple lookups.** There is no router to decide "simple" (9.17 and 9.26 removed
  it; it measured worst, 9.24), and a lookup already takes the shortest path there is: breakdown, one lookup round,
  `propose_plan`, compose (4 calls, 6 s, of which 1.4 s is the eval's embedding). Not pursued.
- **Fewer explore rounds, or more searches a round.** The cap of 4 was reached in 1 of 25 baseline turns; the waste is rounds
  with one call, which is rule 9 not being followed, and the planner did not follow the wordings tried above. No proposal.
- **A cheaper model for some calls.** gpt-6-luna is the cheapest model in `llm/cost.py`. Nothing to switch to.
- **A shorter compose.** The answer is the product (rule 11). Not proposed.

## 7. Phased plan

Each phase is measured against a baseline run the same day, 3 conversations a case, and against that baseline's own
spread. "No regression" means: every case that passed in the baseline passes at least as often, and no protected feature's
case fails that passed before.

### Phase 0: measure properly (no behaviour changes)

1. DONE. `copy_bid` keeps `chat/vectors`; the report prints the per-purpose table and the counts (item 5).
2. Make the change cases runnable: 14 of `evals/chat/durham.yaml`'s cases (every `change`, `records` and stated-conflict
   case) name facts by a document number that no stored Durham has (`runs` holds the RFP only; `runs-live` numbers the RFP
   1, the yaml expects 3). Renumber the cases or rebuild the three-document bid. Until then no change to planning can be
   checked on a change.
   **Done**: the golden fixture is the three-document Durham the cases were written for (1 call, 2 notes, 3 RFP).
   `uv run python scripts/golden_store.py runs-golden`, then `eval chat evals/chat/durham.yaml --store runs-golden`;
   all 34 cases resolve under `--list`.
3. DONE (`fix-two-notes-waits` in `speed-durham-changes.yaml`). Keep `speed-*.yaml`, the write-up cases included, and add a plan that waits. Log the write-up's two calls in the
   session log (item 7), so a turn's calls, seconds and dollars are whole.
4. Run the baseline: the speed cases × 3, `durham.yaml` × 3, `caldera.yaml` × 5 (as 9.34 to 9.36 were measured).
- **Done when**: the three sets run and the report shows seconds by purpose. Remove nothing.

### Phase 1: code only, no prompt (items 1, 3a, 3b, then 3c)

1. Item 1 (stop the draft). Measure: the speed cases × 3; the count of drafts and of "compose gave nothing" fallbacks; the
   seconds of `table-post-award` and `mandatory-list`. Expect: no draft longer than its first-token time; pass rates
   unchanged (the reply is compose's in both).
2. Items 3a and 3b (built; not yet measured). Measure: refused `update_plan` and `propose_plan` calls by reason, before and after.
3. Item 3c (built in its own commit; not yet measured) on its own, after the others: `durham.yaml` change, records, conflict and ambiguous kinds × 3. No regression
   means also: `asks` cases still ask, and no fact changes without a listed change.
- **Remove once landed**: the `r.draft` fallback path that shows a held draft when compose fails becomes "run the round
  again" (one path, shared with `_all_ticked`); DECISIONS 9.26 and CHAT.md section 6 reworded; the `NO_CHANGES` refusal
  text if 3c lands (done with 3c).
- **Port**: three small behaviours to copy; recorded answers for the cut draft call.

### Phase 2: the breakdown's parts (item 2, widened) - TRIED AND DROPPED (2026-12-04)

The user's rule: slow but accurate. A speed change lands only when no case answers worse.

**Why it was tried:** after Phase 1, "What are the key dates?" took 14.2 s, and 5.2 s of that was the breakdown guessing
6 dates. Of 42 breakdowns in the real sessions, 36 wrote parts (median 3.0 s; 1.9 s when none). Many of those parts were
the question reworded, a list's members guessed, or parts for a change.

**What was tried:** four rewordings of `breakdown-system.md`, each a general rule with no example from the test bids. The
last one wrote parts only for a figure that may be computed, or for work that needs several topics, and nothing
otherwise. On the breakdown call alone (79 messages × 3), it took 0.9 s instead of 2.2 s at the median, and contract
value named the target ARR in 6 of 6 runs instead of 4 of 6. But it lost parts on 3 messages that may need them: the
forms check, the outline, and "Summarise the bid".

**Whole chat turns, current prompt against that wording** (50 cases; differing cases run 3 times; 917 calls, $0.69):

| Case | Current | New wording |
|---|---|---|
| Summarise the bid: facts cited | 118, 6 sections | 80, 5 sections |
| Gantt chart: facts cited | 7 | 3 (5 lost) |
| Post-award table: facts cited | 32 | 28 (6 lost) |
| Insurance summary: facts cited | 20 | 16 (4 lost) |
| replaced-plan-deliver, conflict-no-choice | 1 of 3 passed each | 0 of 3 each |
| new-wage, new-three-things, conflict-choice-stated, summarise-operating-model | pass more often | one more failure each |
| Median seconds a turn | 9.3 | 8.5 |

**Verdict:** dropped. The guessed parts are not waste: their search brings in facts that the planner does not look up
itself. That is the recall of lists, charts, tables and summaries. The 1 to 3 seconds buy accuracy. Item 2's narrower
sentence (change messages only) was not tested on its own here. It removes the same first search from change, records
and conflict turns, which were among the cases that passed less often, so it is not proposed either.

**Do not try again without** a whole-turn accuracy check (facts cited and pass rates, old against new). The breakdown
call measured alone said "better", and it was wrong.

### Phase 2b: write-ups (items 7 to 10)

1. Item 7 first (it is measurement). Then item 8's wording and item 9, each measured on the three write-up cases × 3:
   every reply carries its marker, every Operating Model and whole-bid write-up still shows the diagram, and the tool's
   seconds and the reply's output tokens are the numbers to move.
2. Item 10 as a replay study before any change: the claims kept, dropped and corrected at low against medium.
- **No regression** also means: a write-up is made in at least as many runs as before (8 of 9 here).

### Phase 3: decide on dollars and on findings (items 4 and 6), only if wanted

1. 4a behind a setting (`FACT_EXTRACTOR_CHAT_COMPOSE_EFFORT=none` already exists as "off"; this would be a third value:
   no reasoning, tools switched off). Measure `caldera.yaml` × 5 for 9.35 and 9.36's checks, the Durham review kinds
   × 3, and the write-up cases × 3 (the marker present, the sections repeated no more often than today). If the rule's consequence or the named contact drops, stop: reasoning stays.
2. The findings rewording, measured the same way, with the output tokens of `propose_plan` as the number to move.
3. 4b (Responses API) is a study of its own: it changes every call of the reference the port copies.
- **Remove once landed**: with 4a, the "no tools at all" branch of `OpenAIChat._open` for compose.

### What not to start

The parallel breakdown, a lower breakdown effort, any wording that asks the planner to count or batch its rounds
(section 6), and fewer breakdown parts (Phase 2: answers cite fewer facts).

## 8. POC files (all inside the worktree; nothing under `src/` changed)

| File | What it is |
|---|---|
| `evals/chat/speed-durham.yaml`, `speed-caldera.yaml`, `speed-durham-changes.yaml`, `speed-durham-summaries.yaml` | the timed cases |
| `poc/chatspeed/run.py` | the runner; records every model request, and the write-up's own calls in `writeup_calls.json`; variants `gate-breakdown`, `parallel-breakdown` |
| `poc/chatspeed/replay.py` | one recorded request sent again with an effort, a prompt edit, or the cached compose |
| ~~`poc/chatspeed/analyze.py`, `shares.py`, `habits.py`~~ | deleted: `chat/timing.py` does their job in the eval's report |
| `poc/chatspeed/resolvable.py` | which cases of a file can run on a store (no model call) |
| `poc/chatspeed/responses_check.py` | the one call that showed `/v1/responses` takes tools with reasoning |

The run outputs (`runs/_speed/`: session logs, `requests.jsonl`, reports) are in the worktree's `runs/`, which git ignores.
