# Making the chat handle simple requests

Written 2026-12-09, after a 24-message session on Durham (outline, Overview card, calendar, CSV). Stages 1 and 2 built (2026-12-10). Every
prompt change in it needs the owner's approval and a model run the owner agrees to.

## 1. What the user saw

One conversation, in the user's words and the chat's:

| The user said | The chat did | What it should have done |
|---|---|---|
| "Make an outline of the whole response." (a second time) | Rebuilt it from scratch: 3.4 min, 58 model calls | Show the one that exists; offer a rebuild |
| "This outline does not match what the RFP defined" → "Yes, go ahead." | A 580-word comparison table, "I did not change the outline" | Say what is wrong in 3-5 lines, offer to fix it |
| "aren't section 13 and 14 the same intent" | Answered about RFP sections 3.13 and 3.14 | The 13th and 14th parts on screen |
| "I am referring to section 13 and section 14 in the outline" | Used its internal labels S13/S14, which are not the 13th and 14th shown | Same |
| "You still did not fix section 13 and section 14…" → "Yes, go ahead." | Explained again why they differ; no change | Ask which two parts, or merge them |
| "Fix it them" (annual report into financial viability) | Done, correctly | — |
| "update it please" / "why was it not done?" / "apply it" (marketing collateral into the Executive Summary) | Three tries. The outline editor said "no tool can remove S2 because it is a buyer-provided part; ask the buyer to authorize" | Merge the part into the Executive Summary: the tools allow it, the same merge had worked minutes before |
| "generate a csv for all requirements" | Waited for "Yes, go ahead." | Make the file (a download changes nothing) |

Also, on almost every reply:

- The whole outline card again after a one-part change (6 times), the same five conflicts listed again (about 10 of 19
  replies), "11 items left out, 0 unplaced" again.
- Raw codes in the text: `[q:f_9c7fe74204]`, `[o_d93366a37d]`.
- 9 page references on one sentence.

Cost was fine ($0.23 for 24 messages). Speed was not: 80% of the session's chat time was outline building, and a one-part
edit took 25-35 s.

## 2. Why: one cause, not a list of bugs

Every message goes through the same path, built for research questions:

split the question → search → look things up → write a plan → wait for a yes (when risky) → carry it out → tick the steps
off → write the reply.

That path is right for "What insurance does the RFP require?". For how a bid writer actually works (short commands and
corrections about the thing on screen) it goes wrong in four ways:

1. **A command is treated as a new question.** "Apply it" is split into sub-questions ("What does the buyer require for the
   executive summary's structure?"), searched, and planned again. The planner may then decide what the user "really" meant.
   Twice it wrote "I take your message as asking me to … explain …, rather than instructing me to combine" and the user's
   "Yes, go ahead" approved an explanation.
2. **Nothing holds what is being talked about.** Each turn re-reads the outline and guesses what "it", "section 13" and
   "the change" mean. The parts shown on screen carry no numbers; the model's own labels (S1…S18) skip numbers and are out
   of order after merges.
3. **Each reply is written as if it were the first.** So it repeats the state (outline, conflicts, counts) every time.
4. **A tool with its own model can give up quietly.** The outline editor ended "not applied" with a reason no tool had
   given (no tool refused; the merge it needed is allowed), and the chat passed it on as fact.

## 3. What was tried before, and why this is different

A router was tried and removed (DECISIONS 9.14, R22). It picked how much planning a message got (direct, light, heavy)
and was the worst setup on the chat eval: auto 126 of 170 against plan-always 150; direct mode rewrote records without
asking. "Every message gets a plan" came from that measurement.

This plan does not bring that back:

- It does not skip the plan for changes. A change still goes through a plan that lists it, and an unlisted change is
  still refused (9.18). What changes is how the plan is made for a command: from the message and what is being discussed,
  not from a fresh search. The approval rule for something the user did not ask for stays.
- It is measured against plan-always on the existing chat eval (34 cases) as well as the new work-session tests. It
  lands only if it does no worse on the old cases (accuracy over speed).

## 4. The fix

### 4.1 Know what kind of message it is

Four kinds, each with its own path:

| Kind | Example | Path |
|---|---|---|
| Question | "why is marketing collateral in the outline?" | Search and answer briefly. No plan shown, no approval (the read-only fast path, 9.26, already does most of this). |
| Do this | "apply it", "merge 13 into 14", "make a CSV" | Plan the change from the message and what is being discussed, with no split and no search. No yes needed when the user's own words name the change; still needed for anything they did not ask for, or more than they asked. |
| Correction | "I meant the outline", "you still didn't" | Re-run the previous turn with the correction. Never start fresh. |
| Check | "does the outline follow the RFP?" | List only the problems, then one offer to fix them. |

A message that is unclear stays on today's path. The kind is decided by the planner call that already runs, not by a new
model call: one field more in `propose_plan`.

### 4.2 Remember what is being talked about

A short note per session, kept by code, not by the model:

- what is on screen: the latest outline (or matrix, card, table) and its numbered parts as shown;
- the last change the chat suggested and did not make;
- the last thing the user corrected.

"Apply it" means the last suggested change. "Section 13" means the 13th part shown. The outline card and the outline page
show the same numbers the chat uses; internal labels never reach the reply.

### 4.3 Every reply has the same short shape

1. First line: the answer, or what changed ("Done: the annual report is now inside 13. Financial viability, only if
   publicly traded.").
2. Then only what is new since the last reply.
3. Then at most one next step or one question.

After an edit the card shows only the parts that changed, plus a link to the whole outline. Conflicts and counts are
mentioned only when they changed this turn or were asked about. A check lists problems only. At most two source links
per sentence. Raw codes are taken out by code before the reply is shown.

### 4.4 Tools do it or say exactly why not

- The outline editor's "not applied" must quote a refusal a tool really gave. With none, it is sent back once with the
  tools it has not tried (here: merge). If it still cannot, the chat asks one yes/no question; it never says "ask the
  buyer".
- An existing outline is reused, never rebuilt, unless the user asks for a new one.
- An edit plans again only the parts it touched (9.49 says so; the session shows 20-26 s of planning after a one-part
  merge, so check that it holds).
- Downloads and exports (CSV, calendar, outline file) never wait for a yes.

## 5. How we know it worked

### 5.1 Work-session tests (built first)

About 30 short conversations written the way a bid writer works, on Durham and at least one other bid (Caldera, Ulster),
none copied from this session's wording:

- edits: merge, move, rename, fold one part into another, remove a proposed part, "put X under Y";
- a misunderstanding the user corrects ("I meant…", "no, the other one");
- "do it" / "apply it" / "you still didn't" after a suggestion;
- a check against the RFP, then "fix those";
- exports right after a question.

Each checks what happened, not the wording:

- the change is in the stored record after the turn ("marketing collateral is no longer its own part");
- the turn count to get there (a "do it" works the first time);
- the reply's length, and that it does not repeat unchanged state;
- the time (a one-part merge, no rebuild).

### 5.2 Fault flags in real use

Logged per turn, listed per bid on the Developer page, read by Ayar:

- a tool's "not applied" with no tool refusal behind it;
- raw codes in a reply;
- the user says "still", "again", "didn't", "I meant", or repeats a request: the turn before failed;
- a change asked for and approved, and nothing in the ledger or outline record changed;
- an empty model reply (five in this session, all right after a change).

### 5.3 The bar

- Every "do this" case makes the change on the first try.
- Every reply within its size limit for its kind.
- The existing 34-case chat eval no worse than plan-always.
- One run per side, said to be noisy; a flip is looked at, not re-run.

## 6. Order

1. **Measure.** Work-session tests and fault flags. Run once on today's chat: this is the baseline. Code only, apart from
   the run.
2. **The simple version.** Code only, no prompt change:
   - numbered parts on the card, page and in what the chat reads;
   - raw codes stripped; downloads never wait;
   - an existing outline reused;
   - the editor's "not applied" checked against real refusals and sent back once.
   Run the tests again. This alone may fix most of what the user hit.
3. **Message kinds and the session note** (4.1, 4.2). Prompt change: needs approval. Run the tests and the chat eval.
4. **Reply shape** (4.3). Prompt and code. Run again.
5. **Clean-ups found on the way:** the empty model replies, the extra "tick the steps off" call, the developer page's
   wrong timing ("first words at 12.5 min" in a 3.2 min turn; stages over 100%).

Stop after any stage that meets the bar.

## 7. For the owner to decide

1. When the user's own words name a change ("merge 13 into 14"), may it run without a yes? Today it waits when it changes
   a record (9.19).
2. Downloads never ask: agreed?
3. The Java port copies this app's behaviour. Stages 3 and 4 change it; the port's recorded answers need refreshing after
   each. Accept that, or keep the port's copy frozen until all stages land?
4. Model runs: about 30 conversations × 2 bids per run, plus the 34-case eval for stages 3 and 4. Approve per stage.

Answered 2026-12-10:

- 1: yes. A change the user's own words name runs without a yes; anything not asked for, or more than asked, still waits.
  Built in stage 3.
- New: any edit or delete of a buyer-document fact (the RFP's own text) always waits for a yes, even one fact. The baseline
  showed outline requests ("merge contact info into legal status") turned into edits of RFP requirements. Built in stage 3.
- Stage 2 landed all six pieces, the word-matched "download never waits" rule and the outline editor's second try included.
- Before the stage 2 re-run: about 15 blind work-session cases, written by an agent that has not seen this session or the
  fixes, run once. 2 and 3 still open.

## Details (for the builder)

- Evidence: `runs/_bids/durham/chat/s_cab25a508376.jsonl`; outlines in `runs/_bids/durham/chat/outlines/`. The editor's
  false reason is instruction I3 of `o_2af7fa0fb1` (`repair.changes`: `set_guidance` then `no_change`, no refusal for I3).
  S1 and S2 are both buyer parts in no group, so `merge_parts` (`outline/edits.py`) would have accepted them.
- Part keys vs positions: `o_d93366a37d` order is S1…S9, S11, S12, S13, S14, S17, S18, S10. The chat card
  (`web/src/chat/OutlineBlock.tsx`) shows titles with no numbers; check the outline page's list (`web/src/outline/Tree.tsx`)
  numbers the same way.
- Planner downgrading a command: the `assumed` field of `propose_plan` in turns t_4304bffdbb and t_01c1ec5f8e.
- Empty replies: `llm_call` events with no `model`, 1-3 characters, no tool calls, loop round 3, in the turns "update it
  please", "apply it", "apply the change please" (and twice in the first outline build). The Developer page counts them as
  failed model calls.
- Raw codes: `[q:f_…]` comes from plan steps (`chat/plan.py` `_CONFLICT_REF` allows it there); `[o_…]` from the outline
  marker. Neither is stripped from the final reply.
- Decisions this touches: 9.14 (every message gets a plan), 9.18-9.19 (listed changes, approval), 9.25 (question split),
  9.26 (fast path), 9.31 (what changed, by code), 9.49 (outline edit), 9.51 (buyer's outline).
- Existing eval: `evals/chat/durham.yaml` (48 cases), `caldera.yaml` (11); mostly single questions checked by answer
  patterns; `calls`, `no_calls` and `not_answer` exist (9.52). Work sessions need a new expectation: the stored record
  after the turn.
