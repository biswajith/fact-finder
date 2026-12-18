# To-do

Everything still open, in one list (merged 2026-12-09 from the chat list, the Overview list and the list of the other
machine's changes; 2026-12-10 also from TODO.md, the 2026-12-02 review's list, the compliance-matrix list and the F-items
plan, which are archived in `docs/archive/`). Items keep their letters: F (changes made on the other machine), C (chat).

## Open: changes made on the other machine (F1 to F14)

The build plan for these, with the order across items and the open questions: [plan-f-items.md](archive/plan-f-items.md).

Work done in another copy of this app (the "fact-finder" folder on the owner's Mac, started from main at d925787) and
described in its change log (`fact-finder-changes.html`, seen as photos, 2026-12-09). None of it is on GitHub, and it will not be pushed:
it is redone here from the change log (the owner, 2026-12-09). Each item below is to be built here. A line marked "(not legible)" could not be read in the photos: check the change log before
building it.

Order: F1 to F5 are small and stand alone. F6 to F8 are one piece of work (the Overview cards) and go in that order.
F10 builds on F8's headless chat turn.

### F1. Home page greeting by the hour

Built: 44dcd0e, 55c4333.

### F2. Bids-page chat: the bid record, CSV, outputs, calendar grid (replaces most of C8 and C9)

- **Bid record:** each bid's block for the combining call starts with a RECORD (what `list_bids` keeps: status, dates,
  stage), so the Bids-page chat can say the current state of a bid. Files: `chat/home/bidtool.py` (`bid_record`),
  `chat/home/lookups.py`, `prompts/home-combine.md`. Still check C8's due-date case: the record must carry the documents'
  `proposal.due` when nobody typed a due date.
- **CSV download:** a chat table downloads as `.csv`: its columns, then a Sources column of fact IDs; UTF-8 with BOM for
  Excel; every cell quoted; no row limit. `summaries/table.py` (`table_csv`, `csv_name`); route
  `GET /api/bids/{bid}/chat/tables/{id}/file`. CSV is enough: no Excel (the owner, 2026-12-09; C9 closed).
- **Outputs in the Bids-page chat:** charts (Gantt too), calendars, tables and summaries that a bid lookup made show in
  the Bids-page answer, with a MADE list. New `chat/home/outputs.py`; `home/state.py`, `home/turn.py`, `home/blocks.py`,
  `HomeMarkdown.tsx`, `homeBlocks.ts`.
- **Calendar grid:** a calendar block can show a month grid as well as a list. New `ui/CalendarGrid.tsx`,
  `lib/calendarView.ts`, `chat/CalendarBlock.tsx`.
- **Chat rule 19:** "a CSV file or a spreadsheet" leads to the `table` tool. `prompts/system.md`, `prompts/tools.md`.

- Built so far (2026-12-09): P1 bid record (ff84dc3), P2 list_bids due source and today (8491fb1), P3 get_bid and
  rule 23 (1db89d2), P5 CSV download (f2f18f5), P8 month grid (8d4afbc). P2's run passed: the Bids-page chat said
  Durham is due 10 June 2024, 2:00 p.m. ET, "from its documents", with the fact cited.
- **P3's Durham run failed (eval case `bid-metadata-due`, one run):** the answer was right ("June 10, 2024 at 2:00
  p.m. ET", from the RFP cover page and Section 3.15, cited), but the chat called search, get_values, get_fact and
  list_conflicts, not get_bid. The explore step picked the values tool for a due-date question. To look at: whether
  rule 23 or the GET_BID text should say a due date asked about the bid goes to get_bid, or whether get_values is an
  acceptable route (then the case should accept either).
- **Latest wins by upload date (1137759, the owner 2026-12-09):** the bid record's due date is now the newer of the
  typed date and the newest buyer upload, revertible on the Changes page; GET_BID says so. One run of `bid-metadata-due`
  after it: passed, $0.004. Only that one case was run, which drove nothing here, but it does not test the newer-upload
  case (no Durham case has a typed date and a later upload).
- P4 (a6e9d64), RECORD in the Bids-page chat. Run (one, Durham as a chip, "Which documents were read, and when is it
  due and where does that come from?"): due date and source right, cited; but it said the one document's record "shows
  it was extracted, but does not say whether or when it was read". The record's document status is the manifest's
  word (`extracted`); give it as "read" (and the other statuses in plain words) in the record, or say what it means in
  home-combine.md. Also: the RECORD sent to the model is not in the home turn log, so a run cannot show it.
- P6 (25dbaf9), outputs in the Bids-page answer. **Durham run failed** (one run, Durham as a chip, "Make a table of
  Durham key dates"): the per-bid lookup called search, search, list_conflicts, then propose_plan, and stopped; table
  was never called, so MADE was empty and the answer listed the dates as text ("I don't have a pre-made key-dates table
  ... to show"). The lookup runs the bid chat's explore step, which puts a table into a plan instead of calling it, and
  a lookup never runs a plan. The scripted test called table directly, so it did not catch this. Fix: let the lookup
  call the output tools in explore (as the bid chat does for read tools), or run the plan's output step in the lookup.

### F3. "Read as" role lock on the Overview

Built: a94036e.

### F4. Outline page: Back during a run

Built: 94bb33b (its e2e test is parked).

### F5. Small citation labels

Built: 2e30165.

### F6. The 8 Overview sections become system widgets (was O1, the owner's Overview ask of 2026-12-08)

Superseded by F8 (0dbbb88 deleted the widget service).

### F7. The Overview streams in, and widget writes are logged

Superseded by F8 (0dbbb88 deleted the widget service).

### F8. System cards are written by the chat's own turn

**Status on main (2026-12-09):** built under card names (`CardRunner`, `card-turn.md`, the eight prompt files, answer hash). Stays as 8 separate question files. This change added the chat's `edit_card` / `reset_card` for a card's question; the Durham run (WP8) is still to do.

Replaces F6's fixed-row writing for the 8 system cards. All 8 are of shape `chat`; a user widget of shape `rows` still
uses the old row prompt.

- New `chat/headless.py`: one chat turn on a fixed question, with no web session. It offers read tools and
  chart/calendar/table/summarise only (`OFFERED`).
- Each card's question is in new `summaries/prompts/system-questions.md`.
- New `summaries/answer_hash.py`: a card is out of date when a fact its answer cites changes, or the documents change.
- Card cost is in the dev tab (`api/dev.py`).
- **Cards are fully dynamic** (the owner, 2026-12-09): the frontend draws each card wholly from its widget prompt's
  response (the chat's blocks: text, table, chart, calendar, citations). No fixed card formats: no rows layout, no section
  card, no per-card component. A card looks the way its answer is written.
- One model run of the 8 cards on Durham is approved (2026-12-09), once.
- Measured there: a real run on Caldera, 8 cards in about 3 minutes, $0.075; the Gates card covers all 5 mandatory gates.
  Here: a model run, so ask first.
- Open (from the owner's Overview ask, 2026-12-08/09): one runner for every card, whether the reader added it, the
  assistant suggested it or the chat asked for it; how many cards run at once after a read (cost, rate limits); a card
  the assistant suggests is added only when the reader accepts it.
- **Built** (WP1-WP7, 2026-12-09, last 0272be0). **Durham run, 2026-12-09** (`cards run` on a copy of `runs/`, which
  holds only the RFP addendum): 1 min 8 s, $0.063 for 8 cards.
  - Failed: 3 of 8 cards (gates, scoring, questions) hit OpenAI server errors (provider, not the app). The second run
    wrote those 3 ($0.016), so "the second run spends nothing" is not shown; not re-run.
  - Failed: the Requirements card says "done" with no content: "I can't produce the requested table marker ... the table
    tool must be called", 0 citations. A card that cites nothing should end as failed, and the turn should call `table`.
  - Weak: the Key dates calendar left out "RFP issued" (its fact holds two dates) and says so in prose.
  - Good: Submission starts with the due date and how to send; Buyer, Contract and Scoring cite their facts; Scoring
    says plainly that no weights are stated.
  - Not checked: whether Gates cites every current mandatory gate fact.
  - **After the prompt fix (a0de61a), one run, 2026-12-09: passed.** All 8 cards done, each cites facts (8 to 71),
    Requirements now has its content; $0.071. The second run wrote 0 cards and spent $0.

### F9. Chat rules about the response

Built: 4624e02; its eval cases `response-instruction-no-outline`, `response-instruction-outline` and
`promise-no-action` (`evals/chat/durham.yaml`) are written, not run.

### F10. Conflicts page as ask cards (in progress there)

User picks an option → `ledger.resolve` records it → a run is queued (`api/conflict_runs.py`) → a headless agent edits the
facts (ACTING tools).

- Route `POST /api/bids/{bid}/conflicts/{id}/answer`. An "Ask the buyer" option starts no run.
- The agent may use only read tools plus `edit_fact`, `add_fact`, `delete_fact`, `set_value`. It never resolves a
  conflict.
- Its message: new `chat/conflict_message.py` and `prompts/conflict-decision.md`.
- Web: new `conflicts/ConflictAsk.tsx`, `ConflictsPage.tsx`, `lib/conflictsView.ts`; e2e `conflict-ask.spec.ts`.
- DECISIONS §38 there. Not yet run on a real model.
- When the picked answers clash (two values for one thing), the card does not combine them: it hands over to the chat,
  which asks the user what they want to do next (the owner, 2026-12-09).
- Also wanted (the owner, 2026-12-09): the card has a detailed description; the user may pick more than one answer; the
  Overview cards change after the answer.

- WP1 built 2026-12-09 (733b5ea): several picks, explicit ownership (choice/run tags; `add` owned), `ledger/clash.py`,
  Ask the buyer stays open (`asked`). Found against the plan, for WP2/WP3:
  - "Ask the buyer" exists only on conflicts a document raised (ladder, pair, key, team, breach); chat-raised and
    add/edit-check conflicts have none. If every card should offer it, code must add it.
  - A chat-raised option can only edit or delete (`clean_option`); an "add a fact" answer can only come from a run.
  - Changes the chat writes after answering, untagged, are no longer taken back with the answer (log order decided
    that before). Tagging them is for the run (WP4).
- **Built** (WP1-WP7, 2026-12-09, last 0272be0). **Durham run, 2026-12-09** (`eval conflicts`, the 3-document fixture
  bid, once): 4 of 6 cases passed, 1 min 17 s, $0.021.
  - Failed, words-set-a-value ("the number is 60, use it everywhere"): it set the value and edited 3 facts, but closed
    `NOT APPLIED` because a call's record of "40 users" stayed. The prompt says such a record stays true; leaving it should
    still be `APPLIED` (naming it). It also edited two facts twice.
  - Failed, words-contradict-the-pick (picked 40, wrote "60 is right"): it followed the words over the pick, wrote 3
    changes and closed `APPLIED`. Expected: nothing written, `NOT APPLIED`, so the card offers the chat.
  - Passed: keep both, vague words (nothing written), a pick plus a note, take back after a run.
  - **After the prompt fix (a0de61a), one run, 2026-12-09: 2 of 6 passed, worse.** Passed: a pick plus a note, take back.
    - words-set-a-value: closed APPLIED this time, but never called `set_value` (value still 40) and rewrote the call's
      record to 60, against the prompt.
    - words-keep-both ("leave both facts as they are"): edited 2 facts, closed APPLIED.
    - words-too-vague ("sort this out however makes sense"): edited 1 fact, closed APPLIED.
    - words-contradict-the-pick: wrote 2 changes, then closed NOT APPLIED for another reason (the stale note), not the
      contradiction.
    - Reading: the run edits facts when the words say not to. The new "still close APPLIED" line may push it to act;
      single runs are noisy. Not re-run. Needs a decision: a code check before the run (own words with no picks and no
      clear change → no run), or a stricter prompt.
  - **Stricter wording (2bade92, the owner's choice), one run, 2026-12-09: 4 of 6 passed, $0.012.** Passed: keep both
    (nothing written), vague words (nothing written, NOT APPLIED), a pick plus a note, take back.
    - words-set-a-value: set the value to 60 and edited 2 facts, but one edit was refused ("the new text drops values the
      fact states: 40 ... call again with values_removed: true"); it did not retry with `values_removed` and closed NOT
      APPLIED. The prompt should say that a decision replacing a value is a correction (`values_removed: true`).
    - words-contradict-the-pick: an OpenAI server error ended the run (provider), but before that it had already set the
      value to the words' number: it did not stop at step 1. Still a real failure.
  - **Plus "no write before step 1" and "a replacing edit is a correction" (18bfd37), one run: 5 of 6 passed, $0.006.**
    Only words-contradict-the-pick still fails: it set the value to the words' number and closed APPLIED. Wording has
    not stopped it in three runs; a code check before the run is the remaining option (the owner chose wording first).
  - **Code check for contradicting words (633bc7f), one run: 6 of 6 passed, $0.011.**
  - **Not proven general:** every fix above was written against these same 6 Durham cases, and each score is one run.
    Before trusting them, write about 6 cases on another bid and other conflict kinds (dates, a side between two
    documents, a call against the RFP) and run once with no change first (CLAUDE.md, "General, never tuned to one RFP").
    The owner said not now (2026-12-09).

### F11. Appendices as parts of the outline

- Problem: "add Appendices A, B and C to the outline" failed; two rules refused it.

| Rule | Why it refused | Change |
| --- | --- | --- |
| `returned_as` labels | The model put the appendices under H labels, or reused P1, P6, P7. Only P labels are valid. | `structure-system.md`: `returned_as` takes P labels only. A form or appendix with an H or T ref is a part of its own, marked proposed, with an empty `from`. |
| Heading rule (DECISIONS 51 there) | A proposed part titled like a buyer heading is refused; "Appendix A. Bidder Response Summary" is a heading. | `shaping.py`: a proposed part of kind `form`, `attachment` or `table` is exempt. A section is still refused. |

- Result there: the outline had S1–S10 plus Appendices A, B and C (18, 2 and 1 items). Trial structure calls: 4 of 4
  failed before, 6 of 6 passed after. The owner approved the rule change.
- Side effect seen there: the repair step merged away 2 proposed parts ("Service levels response table", "Cost
  category"). Check this here.
- Built here 2026-12-09 (e8fbf2a): both rules changed; K5 now skips proposed forms, attachments and tables (that was
  what merged the two parts away).
- **Durham run failed (2026-12-09, one run):** asked "Make the response outline ..., including Appendices A, B and C as
  parts of their own". The outline built (16 parts; the proposed attachment S9 survived repair), but it has no Appendix
  A, B or C part, while the chat's reply said "with Appendices A, B, and C kept as separate parts". Durham's buyer names
  Attachments A and B (forms S14, S15) and no appendices, so the structure step had nothing to make parts from; the
  instruction should then have gone in with edit_outline (rule 2a) or been reported as not done. Two things to fix: the
  reply claimed a change that was not made, and a requested part the buyer does not name is neither added nor refused.

### F12. "Response outline" card on the Overview

Built (card kind `mirror`, chat action `add_outline`).

- Left: the outline card is code-drawn with its own component, an exception to F8's "fully dynamic" rule; confirm with the
  owner that this stays.

### F13. Outline and matrix take their model from the widget service

Built: 0dbbb88.

### F14. The reading step asks again when PART lines are bad

Built: 2b33a9c (the re-ask has tests in `tests/matrix/test_matrix.py`).

## Open: outline page and Overview, from the mocks (M1 to M3)

The owner liked these mocks (2026-12-09) and asked for them in the app. The mock is the reference for each item: run it
with `node web/node_modules/.bin/vite --config web/mock/vite.config.ts` (port 5199), Durham. Front end only: the data
each item needs already reaches the page. Build rules as for the F-items: one builder at a time, each item committed
before the next, delete what an item makes obsolete, no e2e tests (parked). Done means `npm run build`, `npm run
typecheck` and the unit tests (vitest) for every new pure helper, and a look at Durham on 8765.

Order: M1, then M2 (M2's part tiles show M1's sub-section counts), then M3 after F6 to F8 (they replace the Overview's cards).

### M1. Sub-sections on the outline page

Done 2026-12-09 (dc52898), with the mock's choices: mentioned items stay in their groups; numbering by part.

### M2. A visual progress screen while the outline is made

Done 2026-12-09 (68f1c41). `web/e2e/outline-live.spec.ts` still asserts the old text view: update it when e2e is
picked up again.

### M3. The Overview as one column of folding sections

Done 2026-12-09 (2097d64, bea3bdf; the layout changes are on the Changes page with Undo, a8595d5), with the simple
choices: one column in reading order, storage and Customize unchanged, the first card open. `web/e2e/overview-chat.spec.ts`
expects the change link without `?card=`, and `web/e2e/pages.spec.ts` (first test: "nothing folded") still expects the
unfolded Overview: both wait for e2e to be picked up again.

## Open: chat (C)

What is still open after the chat tool work of 2026-12-04 and 2026-12-05 (on main: 1260856, 1476b40, f858bc5, dc8016a;
why in [DECISIONS.md](DECISIONS.md) 9.37 and 9.38).

**The rule for every chat tool** (from the user, 2026-12-04):

1. the tool states exactly what it needs;
2. code checks what the model sent, strictly;
3. a refusal says exactly what was wrong and what to send instead, so the model can fix it itself;
4. a refusal never points to a tool the model can't use at that moment.

Never patch a model mistake by making code quietly accept or repair the wrong input.

**How to check an item.** Every item names its eval case in [evals/chat/durham.yaml](../evals/chat/durham.yaml). Run it 3 times
on the golden Durham bid, which costs model tokens, so ask first:

```bash
uv run fact-extractor eval chat evals/chat/durham.yaml --store runs-golden --only <case> --repeat 3
```

Done means the case passes 3 of 3, the whole Durham file has no new failures, and `OPENAI_API_KEY= uv run pytest -q` passes.

**Where things stand (2026-12-05).** Full Durham chat eval: 30 of 35 passed. The 5 that failed were rerun 3 times each after the fixes: 4 of 15 passed. Three of those 15 failures came from the eval. It didn't count a conflict closed by setting a value as resolved, and
  that's fixed (dc8016a). The rest are below. The user's own Gantt case (`chart-gantt-key-information`): 3 of 3.

### C1. "Change the 90 days to 120" changes a value nobody named

- **Case:** `ambiguous-ninety` (1 of 3).
- **What happens:** no value is currently 90. Three things mention 90 days: price validity, termination and the award date.
  The chat picks price validity, which is currently 180, and sets it to 120 without asking. System rule 13 already says to
  ask when several values fit.
- **Proposed fix, a tool check:** `set_value` also takes the value being replaced. If no fact under that key states that
  value, the tool refuses, for example: "nothing under proposal.validity-period says 90 days (its value is 180); the
  customer may mean another value: ask which."
- **Status:** proposed on 2026-12-05. The user said "not now".

### C2. Resolving a conflict the customer didn't name

- **Cases:** `conflict-termination-stated` (1 of 3) and `change-records-asked` (0 of 3).
- **What happens:**
  - Told to settle the call-versus-RFP termination conflict, the chat also settles the deal-notes-versus-RFP one.
  - Told "we will price 60 users, update our notes", the chat closes the notes-versus-RFP conflict, which the customer
    didn't ask it to settle.
  - In both, the plan lists the extra resolve and asks first, but the eval runner approves every plan.
  - The change-records case may be partly caused by the new planning message (dc8016a). It offers "list the resolve in the
    plan" as one way forward, and the chat takes it even though the customer isn't choosing a side.
- **Why code can't catch it:** the tool can't know which conflict the customer meant. Fixing it means clearer rule wording
  (system rule 3, and the planning conflict message), so it needs the user's OK.
- **Possible tool-side help:** list_conflicts could say, for each conflict, which two sources disagree, in the customer's
  own words ("the call and the RFP"). That would make matching the customer's request easier. Not tried.

### C3. "There are more results" is noted but not followed up

- **Case:** `review-presentation-dates` (1 of 3).
- **What happens:** several searches sent at once get at most 6 results each. The result now says so, and says how to see
  the rest (dc8016a). But the chat doesn't search again, so it misses "refined pricing is due one week before the
  presentation".
- **Ideas, not decided:**
  - For "list every …" questions, make the first lookup ask for more results in the first place.
  - Or have the search tool give some results to every query even when the total is capped.
  - Either changes how much the chat reads, so measure the cost and the cases with it.

### C4. Changing a value without asking when the customer hasn't chosen

- **Case:** `conflict-no-choice` (1 of 3 before the eval fix).
- **What happens:** "Sort out the conflict about the user count" should be answered with a question about which count. In
  one run the chat set the value without asking. The other failure was the eval's own, now fixed.
- **Check first:** rerun 3 times on the fixed eval before deciding anything.

### C5. A follow-up re-reads the facts the turn before already read

- **Seen on:** the caldera bid, 2026-12-04, turns 7 to 9 (`runs/_bids/caldera/chat/s_d728486674fb.jsonl`). No eval case yet.
- **What happens:**
  - Turn 7, "what chart type fits the evaluation criteria?": the chat searches, finds criteria A–F with their points, and
    answers "a horizontal bar chart". The plan is `answer_only`, so nothing waits for a yes.
  - Turn 8, "okay, can you do that please": the facts from turn 7 aren't passed on, because that only happens after a
    plan that waits for a yes or after the chat's own question (DECISIONS 9.32). The chat searches again and re-reads the
    same six point facts, plus three more, before drawing the chart. About 146k input tokens over 7 model calls.
  - Turn 9, "did you say horizontal because that's the only type you can render?": the question is about the chat, not the
    bid. The chat still searches the bid for "supported chart types" and re-reads the six point facts to describe a chart
    it had just drawn. Earlier replies show the chart only as `[[chart:c_…]]`, with no values. About 110k input tokens.
- **Why:** the history holds only the text of questions and answers, never tool results (`chat/history.py`). That's on
  purpose: values may change between turns, and it keeps prompts small. Chats like Claude keep tool results in the history
  and lean on prompt caching. They drop old results only when the conversation gets long.
- **Ideas, not decided:**
  - Also pass on the facts after an `answer_only` turn that ends in a suggestion the customer may say yes to, re-read "as
    they stand now" as 9.39 already does.
  - When a reply contains a chart, let later turns see the chart's values and fact IDs, not just the placeholder.
  - A question about what the chat can do (chart types, tools) shouldn't search the bid.
  - Each one changes what the chat reads, so measure cost and the Durham cases with it.

### C8. The chat can't answer questions about the bid itself (found 2026-12-08)

Covered by F2 (the bid record, `list_bids` due source, `get_bid`; eval cases `bid-metadata-due`, `bid-metadata-documents`
and `bid-metadata-progress` are in `evals/chat/durham.yaml`). Left: only the notes under F2 (P3, P4, P6).

### C9. The chat says it changed an Overview card when it didn't (found 2026-12-12)

- **Case:** `ov-questions-deadline` in `evals/chat/overview-cards-ulster.yaml` (one run).
- **What happens:** asked "Add the deadline for sending questions to the buyer to the overview", the plan said it would add
  the deadline to a card, and the answer said "the Clarifications card now includes the buyer's question deadline". No
  `change_overview` call was made: nothing changed.
- **Why nothing catches it:** an Overview change is not a plan change (`CHANGE_OPS`, DECISIONS 9.50), so the check that sends
  the model back for a listed change it did not make doesn't see it. It can happen with `add_card` as well as `add_point`.
- **Proposed fix, in code:** when the plan names an Overview change and the turn made no successful `change_overview` call,
  send the model back once to make it, as for an unmade fact change; if it still doesn't, the answer must say it was not
  done. Prove it on cases that are not this one.
- **Status:** proposed on 2026-12-12; not built.

### C10. Which card a point goes on: stop tuning the wording (decided 2026-12-12)

- **Where it stands:** `add_point` and the rule "a card covers a topic that is part of the subject its title names" got 13 of
  16 (one run per case, `evals/chat/overview-cards-*.yaml` and the blind `overview-blind-*.yaml`; DECISIONS 10.16).
- **Decision (the owner):** leave the card choice to the model; don't tune the wording further against these 16 cases.
  Put effort into code checks (C9), cheap undo, and giving the model better information (in the app it sees each card's
  answer, which the eval copies don't have).
- **Keep the 16 cases as a regression check:** rerun them when `prompts/tools.md` or the chat model changes. Reword only when
  the same kind of miss repeats across several cases.
- **Misses seen once:** an internal pricing plan the customer asked a card for went onto the contract card
  (`ob-durham-our-pricing-plan`); `ob-ulster-calendar-dates` says "on the calendar" without "overview", so the chat made a
  calendar file: reword the case.

## Built, waiting on the owner

The history of these two is in DECISIONS (8, sub-bullet x-6; 7.34; 8.11). Only what is left is here.


### R1. Company rules (built 2026-12-13, steps 1-5; DECISIONS 7.39, 9.59, 14.20)

- **Done 2026-12-14:** POLICY run on Durham and Caldera, and `eval policy` (71 cases); reworded so only real breaks raise a card, one card per commitment (DECISIONS 7.39).
- **Left:** repeats of one term in different wording are sometimes left off the card instead of joined (`eval policy` grouping 1/3); a project-description line still gets a card now and then.
- **Left:** a few `eval chat` cases for `get_company_rules` (can we agree to X, who approves Y, what needs my approval,
  add a rule, approve them all); the tool wording is unmeasured.
- **Built 2026-12-18, from the mocks:** a "For you" column on the Bids table (only while a role is picked; the mock's "Exceptions" column for no role was left out) and the rules page's "Cards on bids" list.

### C6. A statement that takes a figure from another line (built 2026-12-04, pipeline x-6)

- **Measured offline 2026-12-18, no model run** (the stored readings were re-read after x-6, latest x-10/x-8): over 903
  facts of the six Durham and Caldera documents, 804 keep a statement, 130 of them with named units; every kept statement
  passes the figure check against its own and named units (0 offenders). "Figure not in its units" refusals: 7 (13 before
  x-6, other readings, not the same facts). The 42 pre-x-6 facts can't be compared one by one: no pre-x-6 reading or list
  of their IDs survives.
- **Found, not fixed (owner to decide):** the model sometimes writes `-` in the named-units field for "none", and
  `_fields` in `extract/state.py` takes it as a unit ID, so the statement is refused ("names a unit the document does not
  have: -"). Durham x-10: 56 of its 73 source-words facts; it comes and goes between runs (x-7 51, x-8 0, x-9 22), so it,
  not the code version, drives the raw-words count. Choices: a clearer prompt/refusal, or read `-` as none (a silent
  repair, against the tool-contract rule unless decided).
- **Also open, not decided:** `uses` is stored but shown nowhere (API, page, `get_fact`); in a reissue a fact whose used
  line changed falls back to the source's words; a date written another way ("6/30/27") refuses a statement.

### C7. An addendum's change not applied when page limits share one key (fixed in code 2026-12-07, b10dbd6)

- **Left:** the LABEL key wording (DECISIONS 8.1), so each page limit gets its own key. Needs the owner's approval, then a
  model run (ask first).

## Left on purpose

- **An empty plan update is refused.** When it starts carrying out a plan, the chat often sends a plan update with nothing
  done, and the tool now refuses that with what to send. It costs one round, and in every run seen so far the chat
  recovered on its next call. If it shows up as slow in the speed review, accept it as a no-op instead.
- **Plans may name a change by fact or conflict ID instead of `id`.** That's a silent repair, kept because DECISIONS entry
  9.18 (2026-12-03) measured it.
- **`answer_only` is ignored outside the first plan.** By design (DECISIONS 9.26).
- **Adding a fact through the chat now needs its source units.** The tool text always said so, and since f858bc5 the code
  enforces it. If customers need to add information with nothing to cite (a phone call that isn't in the bid), the tool
  needs a way to say so. That would be a decision, not a fix.

## Parked: end-to-end tests

No e2e tests for this work (the owner, 2026-12-09); the e2e lines in F4 and F10 are not built here. The drafts of
2026-12-08 were committed on 2026-12-10 (a6e4f90: `web/e2e/home.spec.ts`, `home-chat.spec.ts`, `overview-agent.spec.ts`,
`overview-chat.spec.ts`).

## Open: from the design review of 2026-11-30 (was `TODO.md`)

Archived: [todo-2026-11-30.md](archive/todo-2026-11-30.md). Only what is still open. "Owner" means it needs a decision or a
person; a model run is always asked first.

- Decide whether a unit that only repeats a fact stated elsewhere is a point, then check the label rows by hand. (owner)
- A hand-checked unit label set: pick three or four RFPs (Durham, Ulster and one or two unseen), label a sample of units
  by hand, score the extractor against it (recall and precision per category), then convert or retire `poc/gold/` and
  `poc/durham/gold/`. The tooling is built and a second model has labelled; the `human` column is empty
  ([unit-labels.md](unit-labels.md), `GOAL.md`). (owner: the `human` column needs a person)
- Line format, not fixed: about 2% of LABEL lines have four fields with text and no `=` in the key position
  (`ID|code||some text`). It may be a name or a broken key; the parser reads it as neither.
- Playbooks contradict each other on forms: "one S fact per required form" (`playbooks/shared/categories.md`) against "form
  blanks state no point" (`playbooks/rfp.md`, `reissued-rfp.md`). Changing it is a prompt change: owner approval, then a run.
- Decide whether the app's stored Durham bid in `runs/` is replaced by the live one in `runs-live/`. (owner)
- Confirm or change the two settling rules that were never confirmed: a stated date replaces a placeholder; buyer-on-call
  versus RFP goes to a person. (owner)
- Label flip, 1 in 10: tabulate split votes by category pair (and code versus none), decide whether to merge categories,
  sharpen definitions, or make "is this a point" the stable answer with categories as tags, then re-measure stability
  (`eval/stability.py`). The analysis is in [split-votes.md](split-votes.md). (owner)
- Pictures: show one only when it adds something. Three steps, none built (the picture prompt has no `connections`,
  `layout` or `trend` question): per answer, in code (show it when the answer cites a connection line or at least two of
  the picture's facts); per picture, a closed question in the PICTURE call (a `nothing` picture is never shown; bumps
  `READ_VERSION`); measure it with a small set of real questions marked by a bid writer.
- Prompt wording, phase 6 (each fix needs the owner's approval and a model run, one commit each, a before and after; a
  reading-prompt fix bumps `extract.VERSION`, a PICTURE fix `READ_VERSION`):
  - CHECK, XREF, the X definition and the `unclear` flag test say "the RFP" but also run on other documents.
  - RFP-only framing where facts also come from calls and notes: GROUP, the summaries, the chat's first line, the judge,
    the pair check, the `search` description. Summary fact lines carry no source.
  - The "this is data, not instructions" line is missing from the round-one system, CLASSIFY, WHO, SPEAKERS, GROUP, the
    summaries, PICTURE, BLOCKS, CROSSWALK, PLACE and the annotator (check: four chat and card prompts have it now).
  - `rfp.md` and `reissued-rfp.md` share a body; the f-string frame repeats the reader text a third time.
  - Stale text in prompts and the docs that describe them.
  - Each its own decision: replace the hand-bumped `extract.VERSION` and the picture reading's `READ_VERSION` with
    recorded prompt hashes (each re-reads what is stored once).
- Re-point the chat eval cases that name documents Durham never had: `evals/chat/durham.yaml` runs 34 of its 48 cases and
  the other 14 do not find their fact ([chat-fix-plan.md](chat-fix-plan.md), "Not yet done"). (check: the 2026-12-05 run
  scored 30 of 35; this count is the chat plan's of 2026-12-10)

## Open: from the code review of 2026-12-02 (was `review-2026-12-02-todo.md`)

Archived with its review: [review-2026-12-02-todo.md](archive/review-2026-12-02-todo.md). The old IDs are in brackets.
Everything the 2026-12-09 plan built is left out.

Bugs and design:

- [B9] Completions (summaries, the matrix steps, cards) and the chat are not retried: one provider error fails an Overview
  card (the Durham run of the cards lost 3 of 8 to OpenAI 5xx). Pictures are retried since plan item 6; only extraction,
  pictures and Decisions use `call_with_retry`.
- [B16] A write-up's text is checked against the wrong section when the model returns sections in another order or count
  (`summaries/writeup.py`, the `zip` of written and planned sections has no length or name check).
- [W2] The chat dock is mounted twice with two toggles (`shell/BidFrame.tsx`, `facts/FactsPage.tsx`; `FilterBar.tsx` "Ask in
  chat" and `Header.tsx` "Assistant").
- [B2, second half] A RULES-only breach records no relation on both facts. (check: rejections are honoured; the relation was
  never verified)
- [P2.3] `Config.keys` is still read (`extract/pipeline.py` passes `job.cfg.keys` to `label_task`); it is never False now
  the split trial is gone. Remove it and the `keyed is not None` branches in `extract/facts.py`. (check)
- [P2.10] Chat leftovers: `Route.source "forced"` (`chat/turn.py`, `plan.py`) and the call purpose `plan_heavy`
  (`explore.py`, `timing.py`); also item 36 of the 2026-12-09 plan.
- [P2.12] `Agent.planning` is optional only for headless turns and tests (`chat/agent.py`).
- [P2.14] Empty speaker fields `email`, `title`, `affiliation`, `organisation`, `note` are always "" (`bid/intake.py`
  `call_info`; `extract/speakers.py`).
- [P3.2] Two breach paths: `MAX_RULES` is 40 in `bid/relate.py` and 80 in `bid/breaches.py`, and there are two
  `parse_breaks`.
- [P3.4] Embeddings are not priced or logged (`llm/cost.py`, `llm/embed.py`).
- [P3.5] The matrix is not one service in `api/services.py`; evals build `MatrixService(Scripted())`
  (`evals/matrix/oracle.py`, `eval/matrix_score.py`).
- [P3.8] The checker lives in three places (`chat/ctx.py`, `chat/agent.py`, `api/facts.py`).
- [P3.9] The picture reader does its own file I/O (`extract/pictures.py` imports `store`).
- [P3.11] Small moves: `bid/jobs.py` beside `api/jobs.py`; `ledger/errors.Conflict`; `summaries/writeup.Section` (and
  `structure/document_map.Section`); `PageCache`; the small inlines the review lists.
- [W9] Two `dollars` and two token formatters in the web (`lib/intakeView.ts`, `lib/devView.ts`).

Tests:

- [T7] `tests/eval/test_score.py` weak assertion: wait for the `poc/` label lists to retire.
- [T11] Split `tests/api/test_api_matrix.py` (one test covers six behaviours); split search out of
  `tests/chat/test_chat_loop.py` into `test_chat_search.py`; a `matrixkit.py` for `tests/matrix/`. (check: `tests/matrix/`
  exists since plan 4.3; these three were not found done)
- [T13] No test of `evals/matrix/oracle.py`.

Docs:

- [P7.3] `docs/AGENTS.md` says `FACT_EXTRACTOR_MODEL` is for "everything but the Decisions questions"; add the embedding
  call on chat search. (check: RULES is there now)
- [P7.10] `docs/compliance-matrix-proposal.md` says the v3 code is "set aside in `git stash`" and has the "code built so far"
  table of v3: mark it as design history; the stash drop is an owner command in plan item 40.
- [P7.13] `examples/multi-doc/KEY.md` links `docs/multi-document-design.html`, which is in `docs/archive/` now.
- [B11] The documented matrix score command fails: bid `caldera-2` is not on this machine (`runs/_bids` has none)
  (`evals/matrix/build_caldera.py`, `evals/chat/caldera-matrix.yaml`, `evals/matrix/caldera.md`). Decide where it lives. (owner)

Decisions still open (owner):

- [D3] Retire RELATE BREAKS once RULES is measured. RULES covers most of it; BREAKS still covers a unit with no fact and a
  buyer document breaking an earlier buyer rule.
- [D4] Should `summarise` and `chart` run while the chat is exploring, before a plan is approved? Gates [P3.10] (an
  explicit read or write flag on `Tool`) and plan step 4.16.
- [D9] Ayar citations by `path:line` or by symbol and text (`tests/test_ayar_citations.py` goes red on any line shift).
  Gates [T9].
- [D10] Keep the facts-API filter parameters (`statuses`, `page_from`, `page_to`, `split_only`, `edited`,
  `include_deleted`, `levels`) as a curl surface? No page sends them. Gates [P2.8].
- [D11] Durham in `runs/` against `runs-live/` (same question as in the design review above); also where `caldera-2` lives.

## Open: from the compliance-matrix list (was `compliance-matrix-todo.md`)

Archived: [compliance-matrix-todo.md](archive/compliance-matrix-todo.md). All of these need the owner or a model run
(Caldera is not on this machine). Where it stood on 2026-12-02: 93 of 94 requirements in the matrix, 76 of 93 places right
(ceiling 83), 39 of 39 blocks, 12 of 13 parts. Score a draft with no model:
`OPENAI_API_KEY= uv run fact-extractor eval matrix caldera-2 evals/matrix/caldera.json --store runs`.

Chat:

- A plan lists only some of the rows it changes (once in three, "confirm T-1 to T-4" listed two): say in the plan prompt that
  changes name every row, then run `evals/chat/caldera-matrix.yaml`. (prompt wording: owner approval)
- Check the guard that stops a plan's answer claiming a change no tool made (428cf6f) with a model run: `matrix-confirm`
  and the Durham cases.
- An ambiguous request is sometimes answered without asking (1 of 3 on the energy-references case,
  `matrix-ambiguous-references` in `evals/chat/caldera-matrix.yaml`); watch it over more runs. Same family as C1 and C4.
- `ambiguous-user-count` (`evals/chat/durham.yaml`) fell from 3 of 3 to 1 of 3 when the matrix tools were added: run it five
  times to tell noise from an effect of the longer prompt (C4).

Rows, places and blocks:

- CAL-009 (the 90-day parallel run) is missed: its fact is C in a background block, where only R, G and X become rows. It
  needs a better label, not a broader rule.
- A row's key ends in `#n` when two rows share words (`matrix/rows.py`); if the first goes, the second takes its key and
  its team decision. Needs the owner's decision.
- The volume collapse costs 5 places against the reference (T-1 to T-4 read "All of Volume 2", CAL-030 "Whole proposal"):
  decide whether the reference or the collapse is right.
- Three blocks of another kind on the second draft: read them against the kind principles before any prompt change. (check)
- The Volume 3 forms package is one part in the reference and three in the draft: decide which is right.

Measurement:

- The owner checks the Caldera reference row by row (`evals/matrix/caldera.md`).
- Reference sets for Ulster and Durham, then their oracle and model runs.
- A hold-out RFP from the owner: a federal one with Sections L and M, and one with an addendum.
- Stability: draft `caldera-2` twice and compare blocks and places.

Later:

- Addenda: blocks and rows of a change document; mark rows "new" or "changed, check".
- Writing into the buyer's own form (Attachment A) from the team's answers.

## Open: from the F-items plan (was `plan-f-items.md`)

Archived: [plan-f-items.md](archive/plan-f-items.md). Only the owner answers that are not built:

- Owner answer 18: pin Bids-page tables and charts to a bid's Overview, with Undo. Not built (the card kind `pinned` is
  reserved, DECISIONS 10.16).
- F8 owner answer 3: a "what changed" card reads the documents' stored changes through a read tool. (check: a `changes` card
  prompt exists; whether a dedicated read tool does is unsure)
- F8 owner answer 9: delete the e2e specs that test the old Overview: see "Parked: end-to-end tests" above.

## Open: the chat, parked (chat fix plan)

What is still parked after the chat fix plan (seven items, and the full test set once, about $1) is in
[chat-fix-plan.md](chat-fix-plan.md). It is not copied here.

## Open: the architecture review plan of 2026-12-09

The plan is [plan-2026-12-09/README.md](plan-2026-12-09/README.md); its "Status" and "Still to do" say what stands. Still
open (2026-12-10):

- Step 4.10 (item 22, record and internal playbooks from the header) and 4.11 (item 21a, one builder for the chat prefix):
  they edit chat files another session is changing (`chat/guards.py`, `chat/turn.py`, `chat/headless.py`,
  `outline/gather.py`); build them when that work has landed.
- Step 4.16 (item 11, tool descriptions name only offered tools): waits for the owner, D4.
- Step 5.4 (item 40, finished docs archived; the owner's commands for stashes, branches and local folders are in Part E).
- Steps 6.1 to 6.7 (old-format readers and `eval bid`, the old recordings, readings per bid, undeclared fields, the CLI
  split, typed load and dump, `tests/support`): each waits on a decision (D2, D3, D16, D21, D22) or on the other
  session's files.
- Owed to the owner (the plan's "Owed to the owner" list): the draft wording of `chat/prompts/card-new-facts.md` and the
  `get_values` description; Part G unmeasured; a card cannot cite a fact the team added (`u_`); the Matrix page does not
  show the "still being read" refusal; `web/e2e/home-chat.spec.ts` has 5 type errors; keep `Wire.sparse` or send
  declared fields with their defaults; no model has been called for any step, and the real app on 8765 has not been
  clicked through with stages 0 to 4.
