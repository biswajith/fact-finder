# To-do

Everything still open, in one list (merged 2026-12-09 from the chat list, the Overview list and the list of the other
machine's changes). Items keep their letters: F (changes made on the other machine), C (chat).

## Open: changes made on the other machine (F1 to F14)

The build plan for these, with the order across items and the open questions: [plan-f-items.md](plan-f-items.md).

Work done in another copy of this app (the "fact-finder" folder on the owner's Mac, started from main at d925787) and
described in its change log (`fact-finder-changes.html`, seen as photos, 2026-12-09). None of it is on GitHub, and it will not be pushed:
it is redone here from the change log (the owner, 2026-12-09). Each item below is to be built here. A line marked "(not legible)" could not be read in the photos: check the change log before
building it.

Order: F1 to F5 are small and stand alone. F6 to F8 are one piece of work (the Overview cards) and go in that order.
F10 builds on F8's headless chat turn.

### F1. Home page greeting by the hour

| Hour | Before | Now |
| --- | --- | --- |
| 05:00–11:59 | Good morning. | Good morning. |
| 12:00–16:59 | Good afternoon. | Good afternoon. |
| 17:00–20:59 | Good afternoon. (until 18:00) | Good evening. |
| 21:00–04:59 | Good evening. | Working late? |

File: `web/src/home/HomePage.tsx`.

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

- (Title and problem not legible.) Fix: "Back to the assistant's layout" now sets `standard: false` and
  `arranged_by_reader: false`. The lock note tells the user this way back.
- Files: `summaries/arrangement.py` (`back_to_planned`), `lib/arrangementView.ts`, DECISIONS §14.11. Tests:
  `test_overview_arrangement…` (name cut off), `test_api_arrangement.py`, `arrangementView.test.ts`.

### F4. Outline page: Back during a run

- Problem: while the outline was being made, Back from a part did not leave the run view; the history held duplicate
  `view=drafting` entries.
- `OutlinePage.tsx`: a run start pushes `view=drafting` only when the page is not on it already.
- `ChangeBox.tsx`: `chat=1` is added once. A message sent replaces the entry; only "open the dock" pushes one.
- New e2e test in `web/e2e/outline-live.spec.ts`.

### F5. Small citation labels

- A citation chip in a card shows the document and place, for example `RFP p7.6` (page 7, unit 6).
- Files: `lib/factsView.ts` (`unitLabel`), `chat/CiteChip.tsx`, `chat/compactCites.tsx` (one more file name cut off).
- Caldera's long document label was changed to "Attachments" (bid data, not code).

### F6. The 8 Overview sections become system widgets (was O1, the owner's Overview ask of 2026-12-08)

**Status on main (2026-12-09):** built under card names (prompt files in `summaries/prompts/cards/`, `api/cards.py`, `CardDialog.tsx`, chat `change_overview`). This change closed the gaps: the chat actions `edit_card` and `reset_card` (ledger entry, Undo), the same ledger entry from the page's edit and reset, a confirm step on Reset, the system-card Delete refusal (tested), and DECISIONS 14.12 marked replaced.

The 8 fixed sections (buyer, submission, gates, scoring, questions, contract, requirements, dates) become widgets the app
ships. The chat edits them like a widget.

Shipped definition (`summaries/system.py`) → edited copy for one bid (`widgets.json` → `system`) → one `WidgetService`
writes it → one `WidgetCard` draws it.

- Added: `summaries/system.py` (`SYSTEM_IDS`, `system_definition`, `is_system`); `api/overview.py` (timeline, counts,
  layout routes); `POST /widgets/write`, `POST /widgets/{id}/reset`; chat `change_overview` actions `edit_widget` and
  `reset_widget` (with undo); chart widgets: `chat/charts.py` `write_chart`, prompt `chart-widget.md`;
  `web/src/overview/RowsBody.tsx`; a system-card menu (no Delete).
- Removed: `summaries/sections.py`, `summaries/service.py` (`SummaryService`), `api/summaries.py` (`/summaries`,
  `/summaries/generate`), `web/src/overview/SectionCard.tsx` and its CSS, `tests/api/test_api_summaries.py`,
  `useGenerateSummaries` and other unused web queries.
- It reverses DECISIONS 10.10 (summaries written after every read) and 14.12 (the built-in prompts are the Java port's
  parity reference): record that in DECISIONS when it is built here.
- Known gaps there: Reset has no confirm step (rest cut off); no e2e test for "Update summaries"; the `ayar` skill was only
  partly reworded.

### F7. The Overview streams in, and widget writes are logged

**Status on main (2026-12-09):** built (cards stream in; the runner logs `card bid= card= reason= state=`). This change closed the gap that the web server never switched that log on: `serve` now calls `log_to_stderr()`.

- After a read, the job queues the cards and reports done. The Overview opens at once, and each card fills in as it is
  stored.
- Each widget write logs bid, widget, reason and state to the server's stderr (`api/app.py` `_log_widget_writes`).
- Files: `api/jobs.py`, `summaries/widget_service.py`.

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

| Rule | Change |
| --- | --- |
| 2a (new) | An instruction about the response is recorded with a tool. The chat does not only agree to it. |
| 6 | Say only what you did. Never promise an action with no tool call. |
| 8 | Cards are rewritten on their own when what they rest on changes. Call `generate_summary` only on request. |

File: `chat/prompts/system.md`; prompt snapshots updated. General words, no example from one bid (approved by the owner,
2026-12-09).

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

- Problem: the outline card on the Overview was written from facts, so it did not match the outline in the chat.
- New widget shape `outline`: code reads the latest stored outline; no model writes the card, so it cannot differ from the
  outline.
- The card shows the parts in order, the item count of each, a "proposed" tag, the date the outline was made, and a note
  when the bid changed after that date. A link opens the Outline page.
- Its menu has Hide and "Remove from this bid"; no Write, Edit or "How this is made".
- Chat action `add_outline` (on `change_overview`) adds the card, or shows it again if hidden; refused when no outline
  exists.
- Files there: `web/src/overview/OutlineCard.tsx`, `summaries/widgets.py` (`SHAPES`, `COUNTED`), `widget_service.py`,
  `api/wire.py` `WidgetOutlineView`, `chat/tools_overview.py`; test `tests/outline/test_outline_card.py`.
- Note: this is a code-drawn card with its own component, an exception to F8's "fully dynamic" rule. It mirrors stored
  data rather than a model's answer; confirm with the owner when F8 is built.

### F13. Outline and matrix take their model from the widget service

The outline and matrix code took its model from `svc.summaries`. That service goes with F6, so the code takes the model
from `svc.widgets` instead. Behaviour is the same. Do it as part of F6.

### F14. The reading step asks again when PART lines are bad

- Problem seen there: on one bid the outline had 2 parts, one of them with 170 items, where the RFP has 10 response
  sections. The model wrote 10 PART lines; lines 2-10 had 7 fields instead of 6, so the parser refused 9 parts, the
  planner added 8 "proposed" parts, and the repair step merged them all into one. It "worked until now" because the
  model's field count changes from run to run.
- `matrix/service.py`: when the parse has problems, ask once more; keep the new answer only when it has the same number
  of problems or fewer.
- `matrix/blocks.py`: a new `again_message` that sends the question, the earlier answer and the bad lines.
- `matrix/prompts/blocks-system.md`: a PART line has exactly 6 fields; the title has no `|`; the unit ID is last.
- Result there: the RFP's 10 parts (items per part 40, 4, 4, 49, 30, 14, 11, 9, 6, 11). Gap there: no test covered the
  re-ask; add one here.

## Open: outline page and Overview, from the mocks (M1 to M3)

The owner liked these mocks (2026-12-09) and asked for them in the app. The mock is the reference for each item: run it
with `node web/node_modules/.bin/vite --config web/mock/vite.config.ts` (port 5199), Durham. Front end only: the data
each item needs already reaches the page. Build rules as for the F-items: one builder at a time, each item committed
before the next, delete what an item makes obsolete, no e2e tests (parked). Done means `npm run build`, `npm run
typecheck` and the unit tests (vitest) for every new pure helper, and a look at Durham on 8765.

Order: M1, then M2 (M2's part tiles show M1's sub-section counts), then M3 after F6 to F8 (they replace the Overview's cards).

### M1. Sub-sections on the outline page

Done 2026-12-09 (dc52898), with the mock's choices: mentioned items stay in their groups; numbering by part.

Problem: the outline makes sub-sections (DECISIONS 51: they are the only structure added inside the buyer's parts; on
Durham's outline of 2026-12-08, 6 of 14 parts are split), but the page shows them only as a "Split into" block of label
codes at the bottom of a part. The owner had never seen them.

- **Left list** (`outline/Tree.tsx`): a split part shows its sub-sections as indented rows, numbered by part ("8.1
  Implementation scope and delivery approach"), with an item count (no criteria) and a "proposed" mark. They show while
  the part is open; a caret opens any part. Clicking one opens the part and scrolls to that group. The find box matches
  sub-section titles.
- **A part's page** (`outline/Brief.tsx`): under the header, "Split into N sub-sections" and the reason, or "Not split"
  muted. Items grouped: "For the whole part" (at part level), one block per sub-section, then "Not in a sub-section" for
  any item in neither, so nothing is lost. The bottom "Split into" block goes.
- **All items** (`outline/AllItems.tsx`): a Sub-section column; the text filter matches it.
- **Summary** (`outline/Summary.tsx`): a Sub-sections block, each split part with its groups and their counts.
- **Chat outline block** (`chat/OutlineBlock.tsx`): each part's note gains "3 sub-sections".
- During a run, a part's sub-sections show only once its plan has arrived (`written`).
- Pure helper with unit tests: the sub-sections of a part as shown (numbering, counts, items per group, the leftovers).
- DECISIONS: add to 51 that sub-sections are shown as the part's structure on the page.
- Mock: `web/mock/outline/subs.ts`, `Tree.tsx`, `Brief.tsx`, `AllItems.tsx`, `Summary.tsx`.
- **Owner to decide before building:**
  1. Items the part only mentions (answered in another part) that the model put in a sub-section: the mock shows them
     in the group, marked "answered at Part X", and counts them. Some groups get big (67 such items in the pricing
     template part). Alternative: leave them out of the groups and the counts.
  2. The buyer's own numbers in a sub-section title ("7.1. Implementation Pricing"): the mock drops them and numbers by
     part ("9.1"). Alternative: keep the buyer's numbers when the title has them.

### M2. A visual progress screen while the outline is made

Done 2026-12-09. The real tool checks before it plans, so the track reads Read, Find parts, Place items, Check, Plan.
The lanes go two across when the pane is narrow (chat open). `web/e2e/outline-live.spec.ts` still asserts the old text
view (Now, Progress list, Checks list items): update it when e2e is picked up again.

Problem: the run view (`outline/DraftingView.tsx`) is a wall of text: numbered steps with lines under them, a thin bar,
and a list of checks.

- **Step track**: Read, Find parts, Place items, Plan, Check, with a tick when done and a ring on the current one, plus one
  short line under it. A change in words shows its 2 steps.
- **Ring**: items placed out of all items, with the read counts beside it (requirements, gates, criteria, rules). Full runs only.
- **Parts grid**: a tile per part in order, with an item count, a thin bar, a spinner while it's written, a tick when ready,
  "3 sub-sections" once planned (M1). Clicking a tile opens the part. A change in words dims the parts it doesn't touch.
- **Checks**: four lanes, Found, Fixing, Fixed and For you, with a card per check that moves between lanes. Clicking a card opens
  its steps in one full-width panel under the lanes (not inside the lane), one step per line.
- **When it ends**: a banner with parts, items, sub-sections, fixed and for you, and "Answer in Needs you" when there is
  something to answer. Then the assistant's reply.
- **Colours**: greys and one accent. The accent goes only on what moves or needs the user: the step track, the ring, the bars,
  the part being written, the card opened, and "for you". No green, yellow or tinted lanes.
- The live state already has what this needs (`lib/outlineLive.ts`, `lib/outlineProgress.ts`, `outline/Beats.tsx`).
  Pure helpers with unit tests: which lane a check is in, the step track from the progress lines.
- Replaces the text view. Its pieces that nothing else uses are deleted.
- Mock: `web/mock/outline/VisualDrafting.tsx` and its CSS (the "Visual" side of the mock's switch).

### M3. The Overview as one column of folding sections

Done 2026-12-09 with the simple choices: one column in reading order, storage and Customize unchanged, the first card
open, Expand all / Collapse all; a closed card shows its answer's first sentence. Then added: "Ask about this card" (chat
opens with a draft naming the card), Move up / down in the card menu, and `?card=<id>` set by the chat's change link,
Show again and Add card (the card opens and flashes). Move saves through the layout PUT like Customize and Hide: none of
the three is in the change log or undoable (only the chat's layout changes are). `web/e2e/overview-chat.spec.ts` expects
the change link without `?card=`. `web/e2e/pages.spec.ts` (first test: "nothing folded") still expects the unfolded Overview.

Problem: the Overview's cards sit in two columns. The owner wants them stacked, each folding open and shut.

- One column in reading order (`summaries/arrangement.py` `reading_order`: across the two columns, row by row).
- Each card's title is a button that opens and closes it. A closed card is one row: title, its tags ("Always shown",
  "Added by the assistant"), and one short line. Several can be open at once. "Expand all / Collapse all" above.
- A card the chat or "show again" points at opens by itself. Hide, move and "Ask about this card" stay.
- Mock: `web/mock/pages/PlannedOverviewPage.tsx` and its CSS.
- After F6 to F8: those replace the section cards with widgets drawn from the chat's answer, so this is built on them.
  The closed card's short line comes from that answer, e.g. its first sentence.
- **Owner to decide before building:**
  1. What starts open: the first card (mock), the three "Always shown" ones, or all of them.
  2. The stored layout is two columns, and the assistant's layout prompt and the Customize editor work in two columns.
     Simple first: draw it as one column in reading order and leave storage, prompt and editor as they are. Later, if
     wanted: one list everywhere.

Not in this plan, raised in the same talk (2026-12-09), no decision yet: during an outline run the chat shows the run
again (two status lines, then the whole outline). Proposed: one short line and a link to the outline page, and the
chat does not open by itself when a run starts.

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

- **Now:** mostly covered by F2 (the bid record) above. Keep this item
  for what F2 does not cover: the documents' due date when none was typed, and the bid chat's own lookup.

- **What the user sees:** asked on the Bids page "What's due in the next month?", the chat said "Durham has no listed due
  date, so I can't identify anything due in the next month." Durham's documents say the proposal is due 2024-06-10 14:00 ET
  (`proposal.due`, 4 facts). Log: `runs/_chats/home/s_72f68cd7b171.jsonl`, 2026-12-08 23:43 UTC.
- **Why:** `list_bids` (`chat/home/bidtool.py`) gives `due` from the manifest only, which nobody filled in for Durham, and
  the model called it without `keys`, so it never saw `proposal.due`. The `due_before` filter uses the manifest only too,
  so a bid with no typed date drops out of every "due soon" question.
- **The wider gap:** neither chat can see the bid's own record. The bid chat's tools read facts, values, conflicts,
  summaries, the matrix, the outline and the Overview, but nothing gives the team, the created date, the customer, the
  documents (type, issue number and date, read or failed) or how far the work has got. So "who's on the team?", "has
  addendum 2 been read?" and "where are we on this bid?" have no answer.
- **Proposed fix:**
  - One read-only tool, `get_bid`, in the bid chat's read tools (so the Bids-page lookups get it too). It returns name,
    customer, created, team; the due date (manifest, else `proposal.due`, saying which); each document with type, issue
    number and date, status and error; and progress: open conflicts, values to review, whether an outline exists and how
    many sections are drafted, stale summaries.
  - `list_bids`: `due` falls back to `proposal.due` when the manifest has none, saying which; `due_before` uses the same date.
  - One line in each chat's prompt: questions about the bid itself go to this tool. That is prompt wording, so it needs
    approval.
- **Not in scope:** changing bid details from the chat (due date, team). It stays read-only.
- **Case:** none yet. Add `bid-metadata-due` and `bid-metadata-documents` to `evals/chat/durham.yaml` and a Bids-page one;
  running them costs model tokens, so ask first.

## Built, waiting on the owner

The history of these two is in DECISIONS (8, sub-bullet x-6; 7.34; 8.11). Only what is left is here.

### C6. A statement that takes a figure from another line (built 2026-12-04, pipeline x-6)

- **Left:** one STATE run per Durham and Caldera document (costs model tokens, ask first). Count how many of the 42 facts
  that showed the source's words now keep their statement, and check that no statement keeps a figure from no cited or
  named unit.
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
2026-12-08 stay uncommitted in the working tree, untouched (`web/e2e/home.spec.ts`, `home-chat.spec.ts`,
`overview-agent.spec.ts`, `overview-chat.spec.ts`, edits to `server.py`, `helpers.ts`, `outline-live.spec.ts`). F6, F7
and F10 change the pages they test, so they need rewriting before they are of use.
