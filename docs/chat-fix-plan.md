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

## 8. Stage 3 in detail (written and approved 2026-12-10; built b97e13a)

### 8.1 What the runs showed

Baseline (before stage 2, one run): Durham work sessions 5/18, Ulster 10/15. Blind cases after stage 2 (one run): Durham 7/10,
Ulster 4/6. What stage 2 cannot fix, seen on both sets:

- An outline request becomes an edit of the buyer's text: four times ("merge contact info into legal status", "call it
  Supporting Appendices", "drop the Financial viability part" edited four RFP requirements). The planner had looked up facts;
  the outline was not in front of it.
- A correction stacks a new change on the wrong one: "Sorry, I meant the 3rd one" merged part 3 into the part the chat had
  just renamed by mistake, instead of putting the name back.
- Named changes wait for a yes because the planner writes an `assumed` line even when the customer said exactly what to do.
  An outline edit lists no fact changes, so `assumed` is the only reason it waits.
- Downloads skip the wait by a word match on the plan's steps (stage 2, a stop-gap).

### 8.2 The changes

1. **What is on screen (code).** A note built by code, added to every turn's messages after the bid state, when the
   conversation has shown an outline: its ID, its parts numbered as on screen, and what the last turn changed (from the
   code-built "what changed", 9.31). No model call. Same for the last table, calendar or chart the conversation produced (ID and
   title only).
2. **The message kind (prompt + code).** `propose_plan` gets a required field `kind`: question, do, correction, check, file.
   The planner already reads the message; this is one field more, no new call. Code uses it:
   - do / correction with nothing assumed: waits only for the reasons in 3 below, so a named outline edit runs at once
     (owner decision 1);
   - file, with no listed changes: never waits. Replaces the word match of stage 2, which is deleted;
   - question: as today (the fast path, 9.26);
   - check: as today for now; its short shape is stage 4.
3. **Buyer text always waits (code).** `why_ask` adds "it changes the buyer's own text" for any edit or delete of a fact from
   a buyer document, one fact included (owner decision). Records of what someone said keep waiting as today. More than one
   fact or matrix row no longer waits by itself when the kind is do and nothing is assumed.
4. **Corrections undo first (prompt).** The note in 1 lists the last turn's changes; the rules say a correction puts those
   back before doing what was meant.

Not in stage 3: "put X under Y" leaving an empty part (an outline editor matter, noted for later); reply length (stage 4).

### 8.3 The exact wording to approve

New prompt file `prompts/plan-on-screen.md` (the note of 1; code fills the braces):

> On screen in this conversation: the outline {outline_id}. Its parts, numbered as the customer sees them:
> {parts}
> When the customer names a part by its number ("part 4", "section 4", "the 4th one") or its title, they mean this outline, not
> a section of the buyer's documents: change it with edit_outline and leave the buyer's facts as they are.
> {last_turn}

with `{last_turn}`, only when the last turn changed something:

> Your last turn changed: {changes}. If the customer says that was wrong or not what they meant, put it back first, then do
> what they meant.

New field of `propose_plan` (in `chat/args.py`):

> kind: what the customer's latest message is. question: asks for information. do: tells you to make a change, in words that
> say what and where. correction: says your last turn got it wrong or did not do what they asked. check: asks whether
> something is right or complete. file: asks for a table, calendar, chart or file to download.

One sentence added to `prompts/plan-rules.md`:

> When the customer's words say what to change and where, plan exactly that and leave assumed empty; never read an
> instruction as a request for an explanation.

Code-side reason text (not a prompt): "it changes the buyer's own text".

### 8.4 How it is measured

One run each, said to be noisy; a flip is looked at, not re-run:

- the 33 work-session cases and the 16 blind cases (about $0.80);
- the old chat eval, before and after on the same day (`durham.yaml`). Today 14 of its 48 cases cannot run: the Durham bid
  in `runs` holds only the RFP now (no call or notes documents), and no store has Caldera. So the old-eval check covers 34
  cases. Restoring Durham's other documents would bring back the 14 (owner's call);
- the bar: no do/correction case needs a second message to get its change; no old-eval case that passed before fails
  after without a reason that is not stage 3.

Build order: 3 (code only) first, then 1, then 2 and 4 together, one builder at a time, each committed before the next.

Owner answers 2026-12-10: wording in 8.3 approved as written; Durham never had call notes (the 14 old-eval cases that
cannot resolve are stale, not lost data); the Java port is refreshed once after all stages. Budget: a full cycle at about $1
is too much. Each stage runs only the cases it targets; the full set (work sessions, blind cases, old eval) runs once after
the last stage. Stage 3's set, fixed before its results, 12 cases at about $0.15:

- Durham work sessions: merge-contact-into-legal, rename-a-part, remove-proposed-part, move-a-part,
  misunderstood-rfp-or-outline, csv-needs-no-yes;
- blind Durham: bd-drop-proposed, bd-rename-then-correct, bd-merge-by-position (passed before: must still pass);
- Ulster: fix-ship-date, csv-insurance (work sessions), bu-correct-before-delete (blind).

### 8.5 Stage 3 result and stage 3b (2026-12-10)

The 12 targeted cases, one run: 7/12 (the same 12 passed 1/12 before stage 2: the Durham work sessions in the baseline, the
others after stage 2). What failed, from the logs:

- A question first, then a command ("move it up", "call it X"): the command is judged as revising the waiting plan, and a
  revised plan always waits again, whatever `why_ask` says.
- A question that changes nothing waits when the planner guessed what was meant.
- The note of 8.2 item 1 needs the conversation to have shown the outline. When the bid has one but this chat has not shown
  it, "drop the Financial viability part" deleted four RFP requirements (the buyer-text wait held; the scripted user said yes).
- A named change to one of our own notes still waits (records always waited).

Owner answers, 2026-12-10 (stage 3b):

1. A revised plan waits only when a new plan would (`why_ask`). Code only.
2. A plan of kind question that lists no changes does not wait for an assumption: it answers and says its guess in the reply
   ("Taking this to mean ...").
3. When the bid has an outline the conversation has not shown, a second note (approved wording, verbatim):
   > The bid has an outline, {outline_id}, not shown in this conversation yet. Its parts:
   > {parts}
   > When the customer names a part by number or title that is in this list, they most likely mean this outline: check it
   > with get_outline before changing any of the buyer's facts.
4. A named change (kind do or correction, nothing assumed) to one record of what someone said runs without a yes; more than
   one record, or any with an assumption, still waits. Buyer text still always waits.

Measured on the same 12 cases, one run, about $0.15.

### 8.6 Open after stage 3 (2026-12-10)

Two re-runs of the two correction cases (2 cents): renaming a buyer part now works (rename_part, 01e34e5), but a correction
still does not put the wrong change back. On the outline it renamed part 3 without restoring part 4's name; on Ulster it
deleted the right line and never restored the fact it had wrongly deleted, and labelled the message do, not correction. The
last-turn note alone is not enough. Proposed and parked by the owner (moved to stage 4 first): a code check that a plan after
a correction puts back what the last turn changed, else the plan is sent back. Named changes now run at once, so this matters
more than before.

## 9. Stage 4 in detail: shorter replies (written 2026-12-10, waiting for approval)

### 9.1 What the runs show

128 replies across this day's runs (plan block and markers left out, "Shall I go ahead" replies left out): median 33
words. Most are short already. The long ones:

- check replies: median 184 words, up to 264. They list what is fine as well as what is wrong.
- after an outline edit, the reply repeats the packaging block, the left-out and not-placed counts and the open questions
  (10 replies): rule 22 of the system prompt asks for them after every outline marker, edits included.
- open conflicts come up in 34 of 128 replies, often ones the question was not about.
- a requirements table (insurance, submission list) runs to 230-250 words. That is the answer, not padding: left as it is.

### 9.2 The changes (wording to approve)

1. Rule 22 (system prompt), one sentence added after "...the questions it could not settle.":
   > After edit_outline or answer_outline, put the marker on a line of its own and say in one or two sentences what changed;
   > do not repeat the counts, the packaging block or the open questions unless this change altered them.
2. A note for the reply by the message's kind (stage 3's `kind`), added by code to the compose call. New prompt file
   `prompts/compose-shape.md`, two parts:
   - do and correction:
     > Start with what you changed, in one sentence. Then say only what is new since your last reply, and at most one next
     > step or question. Do not repeat the outline, open conflicts or counts the customer has already seen.
   - check:
     > List only the problems you found, one line each with its fact IDs, then one offer to fix them. Do not list what is
     > already right.
   Question and file: no note (unchanged).
3. One sentence added to the system prompt's answer section:
   > Mention an open conflict only when it bears on what the customer asked, or this turn raised or settled it.

Not in stage 4: the chat card showing only the changed parts after an edit (web work; the marker still draws the whole
card). Asked for later if the replies alone are not enough.

### 9.3 How it is measured

One run, about 10 targeted cases, about $0.15: check-then-fix, check-reply-is-short, outline-exists-no-rebuild,
remove-proposed-part, move-a-part, bd-merge-by-position, bd-drop-proposed, yes-no-about-a-part (Durham), compare-call-and-rfp-short,
csv-insurance (Ulster). The bar: check replies at most 150 words; no outline-edit reply repeats the counts; every case that
passed in the last run still passes. The full set runs once after this stage.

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
