Archived 2026-12-10: the open items are in docs/todo.md.

# Plan: the F items of docs/todo.md (2026-12-09)

Written by five planning agents that read the code (nothing built, no model called), then checked against each other.
Each item's own plan is below; this first part says the order across items and the questions for the owner. The F items
are redone here from the other machine's change log; their file names are hints. No e2e tests (the owner, 2026-12-09).

## Order across items

Shared files decide the order. `chat/prompts/system.md`, `tools.md`, `chat/tools.py` and the prompt snapshots are edited
by F9, F2 (P3, P9), F8 (WP5a) and F10 (WP4a): one at a time, in that order. `summaries/arrangement.py` is edited by F3,
then F8 (WP4). `web/src/chat/CiteChip.tsx` is edited by F2 (P7), then F5.

| Wave | Builds (in parallel within a wave) |
| --- | --- |
| 1 | F1; F4; F3; F9-A then F9-B, F9-C; F11; F14; F2 P1, P5, P8 |
| 2 | F2 P2, P3, P4, P7; F10 WP1 (ledger: several picks, explicit ownership, clash rules) |
| 3 | F2 P6, P9; F5 (after P7); F10 WP2; F8 WP1 and WP2 |
| 4 | F10 WP3 and WP5; F8 WP3 |
| 5 | F8 WP4 and WP5a, WP6a alongside |
| 6 | F8 WP5b (deletions, incl. F13), then WP6b |
| 7 | F10 WP4a, WP4b, WP6 (they need F8's headless turn and runner) |
| 8 | Docs for each item land with it; F8 WP8: the one Durham model run (ask at that moment) |

F10's first packages (ledger, API, card, handover to the chat) do not need F8 and ship early; until its run lands, an
own-words answer is only recorded, as today.

**What F10 needs from F8's headless turn** (F8's WP2 must allow it): the offered tools as a parameter so write tools can
be offered; the caller sets the system prompt, question and `Ctx` (a write tag and a guard); a progress callback per tool
event; a result with the entries written and cost; clean cancel; an injectable model client. F8's plan has `offered` and
no approval stage; the write tag and the guard are F10's additions.

## Bugs found while planning (today's code)

- After a reader arranges the Overview once, the role picker stays locked for good, even after going back to the
  assistant's layout (F3).
- Taking back a conflict answer does not take back a fact it added; which answer owns a change is decided by log order
  (F10 WP1).
- "Ask the buyer" says the conflict stays open, but it is marked resolved (F10).
- Fact links in the Bids-page chat go to `/bids//facts`, and a summary cannot be shown there (F2 P7).
- Neither chat knows today's date (F2 P2).

## The owner's answers (2026-12-09)

**How the build runs:**
- The F items in docs/todo.md are the whole scope: nothing more comes from the other machine.
- Building waits for the owner's go-ahead.
- Model runs: one run after each feature is built (on Durham). If it fails, write what failed into docs/todo.md under
  that item and move on; no re-runs.

**Overview cards (F6-F8, F12)**
1. A stale card re-runs on its own (debounced).
2. Keep "left off": after a new bid's first batch, hide a card whose answer cites no fact (only if the reader has not
   arranged).
3. "What changed" reads the existing change log (the documents' stored changes, today's `changes` shape data) through a
   read tool; no new data is collected.
4. Library cards become suggestions; the auto-pick goes.
5. Existing bids are deleted and read again from scratch: **no migration** of old summaries, widgets or written results.
   Drop every "carry over" step from F6-F8 (DECISIONS 10.16 not needed).
6. Delete the widget lookups code and its eval now.
7. `bid run` stays reading only; a separate `fact-extractor cards run` writes the cards.
8. 3 cards at once per bid.
9. Delete the e2e specs that test the old Overview.
10. The Response outline card reuses the chat's outline block (`[[outline:ID]]`, `OutlineBlock.tsx`); no new component.

**Conflict cards (F10)**
11. A pick also runs the agent, to bring other facts that state the losing value into line (code applies the pick's own
    changes first, then the agent tidies; its changes are listed and taken back with the answer).
12. "Ask the buyer" stands alone.
13. The Overview shows all open conflicts.
14. A failed or NOT APPLIED run offers "Take back the answer" and "Continue in the chat"; no "Try again".
15. "Ask the buyer" keeps the conflict open, tagged "Asked the buyer" (fix replay, which resolves it today).

**Bids-page chat (F2, C8)**
16. CSV: a cell starting with `=`, `+`, `@`, or `-` when it is not a number, gets a leading `'`.
17. "Sections drafted" is left out of the bid record.
18. Tables and charts in a Bids-page answer can be pinned to that bid's Overview (a change to that bid, with Undo).
19. Calendars open as the list; the month grid is a toggle.

**Role lock and chat rules (F3, F9)**
20. Done in Customize with nothing moved saves and locks nothing.
21. A one-click "Back to the assistant's layout" on an arranged Overview.
22. Accepting a suggestion does not lock the role.
23. The 2a pointer sentences are approved.
24. Rule 8 takes the owner's wording now: the clause "or for a section that has no rows yet" goes; an empty section is
    written only on request until F6-F8 replace the sections.
25. Rule 6 goes in the Bids-page chat too.

**Small items (F4, F5, F14)**
26. F4: no Back step for a click on the view already shown, on every view.
27. F5: the chip shows the unit ID (`RFP p7.6`).
28. F14's prompt wording and the one re-ask are approved.

## F14. The reading step asks again when PART lines are bad (not planned by an agent; small)

`matrix/service.py`: when the BLOCKS answer parses with problems, ask once more with a new `matrix/blocks.py`
`again_message` (the question, the earlier answer, the bad lines); keep the new answer only when it has the same number
of problems or fewer. `matrix/prompts/blocks-system.md`: say a PART line has exactly 6 fields, the title has no `|`, the
unit ID is last (general wording; the current line format is at line 39). Tests with a scripted model: a bad first answer
is re-asked and the better one kept; a worse second answer is dropped; a clean first answer is not re-asked. Costs one more
model call only when the first answer has problems. Prompt snapshot updated. The rule change counts as a prompt change:
confirm the wording with the owner. Size S. Runs beside F11 (different files).

## F11. Appendices as outline parts (not planned by an agent; small)

From the change log: `outline/prompts/structure-system.md` lets `returned_as` take P labels only, and a form or appendix
with an H or T ref becomes a part of its own (proposed, empty `from`); `outline/shaping.py` exempts a proposed part of
kind `form`, `attachment` or `table` from the heading rule (a section is still refused). Tests on both rules; prompt
snapshot. Check for the side effect seen there (the repair step merged away two proposed parts). The rule change was
approved there; the prompt wording counts as approved. Size S.

## F1, F4, F5: small frontend items

Frontend only. Checks: `npm --prefix web run typecheck`, `lint`, `test`, `build`. No model, no e2e. Leave alone: the
uncommitted e2e drafts and `web/src/api.gen.ts`. The three packages share no files and can run at once; the doc entries
(DECISIONS, WEB_UI) are written by one person after all three land.

### F1. Greeting by the hour (S)

- Today: `web/src/home/HomePage.tsx:8` `greeting`: before 12 morning, before 18 afternoon, else evening (so 00:00-04:59
  says "Good morning."). No test.
- F1-A: new `web/src/lib/greeting.ts` `greetingFor(hour)` (pure) and `greeting.test.ts` (hours 0, 4, 5, 11, 12, 16, 17,
  20, 21, 23); `HomePage.tsx` calls it.
- Docs: `docs/WEB_UI.md:37`; a clause in the DECISIONS 14.17 home bullet.

### F4. Outline page: Back during a run (S/M)

- Today: `web/src/outline/OutlinePage.tsx:111` pushes `view=drafting` on every run start; on a new bid `useView`'s
  fallback (line 81) has already replaced the entry with drafting, so two identical entries. `ChangeBox.tsx:25`
  `openDock` pushes `chat=1` even when present, and `say` (line 26) calls it for every message.
- F4-A: in `web/src/lib/outlinePageView.ts` add pure `onView(search, v)` and `withChatOpen(search)` with tests;
  `OutlinePage.tsx` `go` (line 82) does nothing when already on that view (covers line 111); `ChangeBox.tsx`: `openDock`
  pushes only when `chat=1` is missing, `say` sets it with `replace`. Read `window.location.search`, as `write` does.
- Docs: one sentence in WEB_UI's outline part; one line under DECISIONS 14.13.
- Choice for the owner: guard in `go` for every view (a click on the current view no longer adds a Back step) or only at
  line 111 (narrowest). Recommended: in `go`.

### F5. Short citation labels (S)

- Today: `web/src/chat/CiteChip.tsx:11` shows category and page (`Req · page 4`); it is the chip of every chat answer and
  Overview card. `aria-label` "Open fact <id>" stays.
- F5-A: `lib/factsView.ts` `unitLabel(citation, labels)`: document label plus unit ID (`RFP p7.6`), else label plus page,
  with tests; `CiteChip.tsx` uses it with documents from `useBid(bid)` (not `useCurrentBid`, which throws outside the
  bid shell), falls back to the category; the category moves into the tooltip.
- Caldera's "Attachments" label is bid data: rename it in the app (Documents inspector). Nothing here.
- Docs: a DECISIONS 14 entry (chip = document label + unit ID, and why).
- Questions for the owner: `p7` is the file's page, while the fact panel shows the printed page label, so a chip may say
  p7.6 where the fact says "page 9" (recommended: keep the unit ID, the citation key of DECISIONS 4.3); the Bids-page
  chat's chip (HomeCite) follows with F2 or later.

## F2 and C8: the Bids-page chat and the bid chat (L overall)

### Decision: one bid record for both chats

A new `src/fact_extractor/chat/bidrecord.py` serves C8's `get_bid` (bid chat) and F2's RECORD block (Bids-page chat).
`list_bids` keeps its shorter row but uses two helpers from it: `bid_due()` (the due date and its source) and
`counts()`. It lives in `chat/` (not `chat/home/`) for the layer rules. It reuses `outline/gather.py:188-206` `due_of()`,
which already gives the current `proposal.due` and its source.

### Found while planning

- Fact links break on the Bids page: `web/src/chat/CiteChip.tsx:10` uses `useFactHref()`, which reads the bid from the
  URL; the Bids page has none, so links go to `/bids//facts`.
- Summaries cannot show on the Bids page: `web/src/chat/WriteupBlock.tsx:84` calls `useCurrentBid()`, which throws
  outside a bid. Both must be fixed before outputs show there (P7).
- Neither chat knows today's date, so "due in the next month" cannot be answered reliably. Code adds `today` to the
  `list_bids` result and the record (no prompt-cache cost).
- A new file route must be added to the untyped-route list in `tests/api/test_api_openapi.py:22-26`, as the `.ics` route
  is.
- The golden Durham bid has no typed due date, team or customer.

### Packages

| Package | What | Needs | Size |
| --- | --- | --- | --- |
| P1 | `chat/bidrecord.py`: `bid_record` (id, name, customer, created, today, status, due {value, source: details/documents/team/internal notes, fact_ids, status}, team, documents {no, label, file, type, issue number and date, status, error, pages, facts}, progress {open conflicts, values to review, matrix drafted, latest outline {id, created, parts}, summaries stale/not made}); tests | — | M |
| P2 | `list_bids`: due falls back to the documents' date with `due_source` and `due_fact_ids`; `due_before` uses it; `today`; due facts citable (`portfolio.py:79-84`); LIST_BIDS text | P1 | S |
| P3 | `get_bid` tool in the bid chat, no arguments, appended at the end of the tool list (cache rule, DECISIONS 9.50), in `READ_TOOLS` so Bids-page lookups get it; `GET_BID` text; system rule 23 | P1 | S/M |
| P4 | RECORD at the top of each bid's block in the Bids-page combining call (`chat/home/lookups.py`, `turn.py`), counted in the size budget | P1 | S |
| P5 | CSV download: `summaries/table.py` `table_csv` (columns + Sources of fact IDs, UTF-8 with BOM, every cell quoted, no row limit) and `csv_name`; `GET /api/bids/{bid}/chat/tables/{id}/file`; a "Download CSV" link in `TableBlock.tsx` beside "Copy as CSV" | — | S/M |
| P6 | Outputs in the Bids-page answer, backend: new `chat/home/outputs.py`; a MADE list in each block; `blocks.py` keeps `[[chart/calendar/table/summary:BID/ID]]` when that bid is in the conversation and has it stored (the bid chat's rule, 9.6); a marker without the bid is dropped, never repaired | P4 (same files) | M |
| P7 | Outputs, web: `lib/homeBlocks.ts` new kinds; `HomeMarkdown.tsx` draws table, chart, calendar, summary with "From <bid>"; fix `useFactHref` (takes a bid) and `WriteupBlock` (`useBid`) | marker format fixed | M |
| P8 | Calendar month grid: `lib/calendarView.ts` (pure, no time zones), `ui/CalendarGrid.tsx`, a List/Month toggle in `CalendarBlock.tsx` (list stays the default) | — | M |
| P9 | Chat rule 19 and the TABLE text: "a CSV file or a spreadsheet" leads to the table tool; never write CSV text | P3 (same files) | S |
| P10 | Docs and eval cases | all | S |

Waves: 1) P1, P5, P7, P8 in parallel; 2) P2, P3, P4 in parallel; 3) P6 and P9 in parallel; 4) P10. Each package
regenerates the prompt snapshots (`tests/prompt_snapshot/update.py`) and keeps only its own fixture changes.
Done for each: `OPENAI_API_KEY= uv run pytest -q`, mypy, and for web packages `npm --prefix web run typecheck/lint/test/build`
(regenerate API types for new routes).

### New prompt sentences (general wording)

- `tools.md` GET_BID: read this bid's own record, not its documents: name, customer, created, team, due date and where it
  comes from, each document with type, issue and read status, and progress. Takes no arguments.
- `system.md` rule 23: for a question about the bid itself (team, documents and whether each was read, due date and its
  source, progress) call get_bid; a person the documents name is still a question for `about`.
- Rule 19 and TABLE: add "a CSV file or a spreadsheet"; the customer downloads the CSV from the table; never write CSV
  text in the reply.
- `home-tools.md` LIST_BIDS: due, due_source, due_fact_ids, due_before on the same date, today.
- `home-portfolio.md`: when you give a due date, say where it comes from; count "next month" from today.
- `home-combine.md`: RECORD and MADE; put each output the user asked for on its own line exactly as listed.
- `home-bid-note.md`: make a requested table, chart, calendar or summary with its tool once the facts are found.
- `home-system.md` rule 7: an output is shown with its own `[[KIND:BID/ID]]` line copied from MADE; never one not listed.

### Eval cases (written, not run)

`bid-metadata-due`, `bid-metadata-documents`, `bid-metadata-progress`, `table-csv` in `evals/chat/durham.yaml`; two
Bids-page cases as comments (the runner drives only the bid chat).

### Docs

DECISIONS: new 9.51 (get_bid); 9.2 (rules 19 and 23; the rule count is already out of date); 9.39 (CSV file, no Excel);
9.45 (month grid); 14.15 (RECORD, due fallback, today, outputs; lookups store outputs, which is not a change to facts);
14.18 (new wording). `docs/CHAT.md`, `docs/WEB_UI.md`. C8 and C9 closed in the to-do.

### Questions for the owner

1. CSV formula injection: a cell starting with `=`, `+`, `-` or `@` runs as a formula in Excel, and cells come from buyer
   documents. Prefixing `'` would spoil values such as "-5%". Recommended: prefix only `=`, `+` and `@`, and `-` when
   the cell is not a number.
2. "Sections drafted" (from C8) has no stored data here; it is left out unless you say what it means.
3. Should tables and charts on the Bids page be pinnable to a bid's Overview? Planned: no.
4. Calendar: list stays the default view. Month view by default when all events fall in one or two months?

## F3. The "Read as" role lock (S)

- **The problem:** once a reader touches the layout even once (Done in Customize with no change, accepting a suggestion,
  the chat moving a card), `arranged_by_reader` is set true (`summaries/arrangement.py:51-53` via `PUT /overview/layout`,
  `arrange_ops._commit`, accepting a suggestion) and nothing ever sets it back. The role picker is then refused (409,
  `arrangement.py:115-116`). "Back to the assistant's layout" (`back_to_planned`, `arrangement.py:141-151`) restores the
  layout but leaves the flag true, so the role stays locked over a layout the reader did not arrange. The lock note names
  no way out; only "Reset to default" escapes, and it deletes the assistant's layout. A current test locks the broken
  state in (`arrangementView.test.ts:29-33`).
- **F3-A (one builder):** `back_to_planned` clears `standard` and `arranged_by_reader`; tests in
  `tests/summaries/test_overview_arrangement.py` and `tests/api/test_api_arrangement.py`; `web/src/lib/arrangementView.ts`
  lock note names the way back ("show the standard Overview, then go back to the assistant's layout; your own order is
  not kept"); fix its tests.
- **Docs:** DECISIONS 10.11 (not 14.11, as the change log said): the way back clears the reader's arrangement; "nothing
  is lost" holds only before the reader arranges. Fix docstrings that cite 14.12 for this. WEB_UI 99-101.
- **Order:** build before F6, which keeps the sidecar, role and way back; F6's builder must keep the cleared flag. Can run
  beside F9.
- **Questions for the owner:**
  - Should Done in Customize with no change count as arranging? Recommended: no (skip saving when nothing moved).
  - One-click "Back to the assistant's layout" on an arranged Overview, instead of the two-step note? Recommended: yes.
  - Should accepting a suggestion lock the role? Today it does.

## F9. Chat rules about the response (S, M with the eval runner)

- **Where:** `src/fact_extractor/chat/prompts/system.md`: rule 2 is line 5 (2a goes after it, no renumbering), rule 6
  line 9, rule 8 line 11.
- **Which tool records "an instruction about the response":** `edit_outline` (DECISIONS 9.49, rule 22), and for where a
  requirement is answered, the matrix tools (rule 16). With no outline, `edit_outline` refuses.
- **New text** (the owner's approved sentences, plus pointer sentences that are new wording):
  - 2a: "An instruction about the response is recorded with a tool: do not only agree to it." Then: what the response
    should say, lead with, stress or leave out, or how its parts are laid out, goes in with edit_outline (rule 22); where a
    requirement is answered goes in the compliance matrix (rule 16); when nothing can record it yet (no outline), say so
    and that it is not kept.
  - 6: "Say only what you did: never promise an action with no tool call." in front of the current rule 6.
  - 8: now (before F6): "Cards are rewritten on their own when what they rest on changes: you do not need to rewrite
    them. Call generate_summary only when the customer asks for it." After F8: "The Overview's cards are rewritten on
    their own when what they rest on changes: do not rewrite them." (generate_summary goes with F6.) Rule 15's "not the
    section summaries of rule 8" changes with it.
- **Packages:**
  - F9-A: `system.md`; `chat/prompt.py` docstring and `docs/CHAT.md` ("rules 1-22 and 2a"); regenerate prompt snapshots
    (`OPENAI_API_KEY= uv run --offline python tests/prompt_snapshot/update.py`) and read the diff; add replacement pairs
    in `tests/golden/test_old_matches.py` for the recorded chat turn, or it fails.
  - F9-B: the chat eval runner gains `calls`, `no_calls` and `not_answer` expectations (`eval/chat_eval.py:66` rejects
    unknown keys), with tests.
  - F9-C (after B): eval cases, not run: `response-instruction-no-outline`, `response-instruction-outline` (expensive:
    makes an outline), `promise-no-action`, `no_calls: [generate_summary]` on two existing cases, and
    `summary-on-request` (removed in F6).
- **Order:** F9 before F6 (both edit `system.md` and the snapshots); runs beside F3.
- **Docs:** DECISIONS 9.52 (the rules, why, the tools, rule 8 now and after F8, the golden-turn change).
- **Questions for the owner:**
  - "The response" means the proposal (as in the outline), not the chat's own reply? Assumed: the proposal.
  - Approve the 2a pointer sentences (edit_outline, matrix, no outline yet), which go beyond the approved sentence.
  - The approved rule 8 drops "or for a section that has no rows yet": a section whose first write failed is then written
    only on request. Fine until F6 removes sections?
  - Should the Bids-page chat (read only) get rule 6 too?

## F6, F7, F8 (and F12, F13): Overview cards written by a headless chat turn

### Design

- **A card is a short markdown prompt** with a title, version, kind (`system`, `reader`, `suggested`, `chat`, `pinned`)
  and origin (bid or library). The 8 system cards ship as prompt files and keep the old section keys (`buyer`,
  `submission`, `gates`, `scoring`, `questions`, `contract`, `requirements`, `dates`) as their IDs, so every stored layout,
  plan sidecar, profile and left-off list stays valid with no migration. A bid may edit a system card's prompt and reset
  it; a system card has Hide, no Delete.
- **One runner** (`chat/card_runner.py`, `queue(bid, card_id, reason)`) for every case: after a read, added by the
  reader, suggestion accepted, asked by the chat, facts changed, documents changed, prompt edited, by hand. Each run is one
  headless chat turn: the card's prompt as the message, the planner, the read tools, and only the checked output tools
  (`table`, `chart`, `calendar`, `summarise`). It lives in `chat/` for the layer rules.
- **Fully dynamic:** the card's answer is the chat's markdown with `[[table:]]`, `[[chart:]]`, `[[calendar:]]`,
  `[[summary:]]` and `[[source:]]` lines, cleaned as chat replies are; the web draws it with the chat's own renderer inside
  the one card shell. No row layout, no per-card component.
- **Stale = the answer hash changed:** the facts the answer cites (directly or through its blocks) as they are now, the
  documents read, and the prompt.
- **Stored** in `_bids/<bid>/widgets.json` under `written` (file name and `wg_` IDs kept): run id, reason, answer, cited
  IDs, hash inputs and hash, unchecked prose figures, tool steps, planning, times, error, cost, the card's log file
  (`cards/<card>.jsonl`). Queued and running states live only in the runner's memory.
- **Headless turn:** small hooks in `chat/turn.py` and a `HeadlessTurn` subclass (`chat/headless.py`). The agent gains a
  `conversation` (the headless one keeps no history and writes its log to the card's file, never the bid's chat) and an
  `offered` tool set (`None` keeps the chat's tool lists byte-identical). Planning never waits for approval; a question
  ends the card as failed with the question as its error. Precedent: `chat/widget_lookup.py:131-134` and
  `chat/home/lookups.py:43-55` already run turns with no web session.
- **Stream (F7):** every event of a run is buffered per run and sent to any subscriber. The page polls the card list while
  anything is busy and opens `GET /api/bids/{bid}/overview/stream` (SSE); a page that joins late gets each running card's
  buffer replayed, then live events, folded with the chat's own reducer, so it draws exactly what a live page drew. The
  reading job lays the Overview out, hands the batch to the server's loop and reports done at once.
- **No re-run on open.** A run happens after a read (cards with no result or stale), when a card is added, edited or
  accepted, when asked, and (debounced, about 30 s) when the bid changes and a card goes stale.
- **At once:** 3 cards per bid, 6 across bids (a setting); the first card runs alone until its first call returns, so the
  rest share its cached prompt prefix. Measured on the other machine only: Caldera, 8 cards in about 3 minutes, $0.075.
- **Each write is logged** (`card bid= card= reason= state=` at INFO to stderr) and card cost shows in the dev tab
  (`api/dev.py`).
- **Layout, planner, profiles (DECISIONS 10.11):** kept; the planner lays out the 8 cards at once in the role's order; the
  "left off" rule moves to a `settle()` after the first batch (a card whose answer cites no fact is hidden, only if the
  reader has not arranged). Document-type cards (what the buyer told us, competitors, what changed, forms) become prompt
  cards offered as suggestions. The library auto-pick (`OVERVIEW_PICK`) goes; library cards are offered as suggestions.
- **Existing bids:** `ledger/summaries.json` left on disk, never read; layouts keep working; the 8 cards show "Not written
  yet" with one "Write the cards (8)" button; nothing spends on open. Old widgets: their description becomes the prompt,
  their written write-up, table or chart is shown as the answer.
- **Chat:** `get_summary`, `facts_not_in_summary`, `generate_summary` go. `get_overview` returns each card's state,
  staleness and why, a clipped answer and its cited IDs; `change_overview` gains `add_card` (title + prompt) and
  `rewrite_card` (only on request). Rules 8 and 15 and `tools.md` reworded (after F9). One prompt-cache miss.
- **F12, the Response outline card: the one "mirror" card.** Prompt cards are written by the runner; a mirror card is
  never run (no prompt, no hash, no cost) and is drawn by code from a stored record. The outline card is the only one
  (the old `changes` shape becomes a prompt card). Stored as an own card `{id: "outline", kind: "mirror", shape:
  "outline"}` (the fixed ID stops it being added twice); `GET /cards` builds its view from the latest outline (parts with
  kind, proposed tag and item count, date made, stale from the outline's `built_from`, or missing). The runner refuses to
  queue it. Web: a small `OutlineCard.tsx` in the same shell; menu Hide and "Remove from this bid" only. Chat:
  `change_overview` `add_outline` (with Undo), refused with what to do when no outline exists. Simpler alternative: make
  its body the chat's existing outline block (`[[outline:ID]]`, `OutlineBlock.tsx`), so no new component at all, if that
  block already shows what the card needs.
- **F13:** today's model readers: `chat/tools_matrix.py:27`, `chat/tools_outline.py:72-73,125,163-164,202-203`,
  `api/matrix.py:36`, `api/outlines.py:98`, `cli.py:336`, `api/services.py:140`. WP5a renames the chat's `summaries` to a
  small model holder; WP5b moves the model onto the card service (`WidgetService` goes too, so not `svc.widgets` as the
  change log says). Done when `grep -rn "summaries.model\|svc.summaries" src` finds nothing.

### Packages

Done for each: `OPENAI_API_KEY= uv run pytest -q`, mypy, and for web `npm --prefix web run typecheck/lint/test/build`. No e2e.

| Package | What | Needs | Size |
| --- | --- | --- | --- |
| WP1 | Card definitions incl. the mirror kind (`summaries/card_defs.py`), answer hash (`answer_hash.py`), stored results (`card_results.py`, reads old entries), the 12 card prompt files, a test that no prompt names a test bid | — | M |
| WP2 | Headless turn: hooks in `chat/turn.py`, `agent.py` (`conversation`, `offered`), tool-spec helpers, `guards.py` refuses tools not offered, `chat/headless.py`, `chat/card_cites.py` (cited IDs incl. table rows; prose figure check), `chat/prompts/card-turn.md`; scripted tests | — | M |
| WP3 | Runner, routes (`api/cards.py`: list, add, edit, delete, write one/all, reset, SSE stream), job hand-off, logging, dev-tab costs; `notify_change` call sites also tell the runner | WP1, WP2 | L |
| WP4 | Planner and arrangement on cards: immediate layout, `settle()`, suggestions, document-type prompt cards; delete `overview-pick.md`, `planned-cards.md` | WP3 | M |
| WP5a | Chat side: drop the 3 summary tools; `get_overview` with cards; `add_card`, `rewrite_card`, `add_outline` (F12); rename the chat's `summaries` to a small model-holder type; prompts and snapshots; golden chat turn updated | WP3 | M |
| WP5b | Delete the section and widget pipelines (`sections.py`, `service.py`, `stored.py`, `define.py`, `widget_service.py`, row-only parts of `prompt.py`/`parse.py`/`check.py`, their prompts, `api/summaries.py` with kept routes moved to `api/overview.py`, the widget propose/refine/preview/try routes); new model holder (F13); CLI, evals, `web/e2e/server.py`, golden tests, the Ayar files whose citations the test checks | WP4, WP5a | L |
| WP6a | Web: one dynamic card (`CardView.tsx` with the chat's renderer, progress while running, stale chip, footer with citations, checks, cost), `useCardStream.ts`, `cardQueries.ts`, `lib/cardsView.ts` with vitest (replay equals live) | WP3's API | L |
| WP6b | Web: add/edit dialog as title + prompt (reset for system cards), dev tab, regenerate types; delete `SectionCard`, `DatesCard`, `WidgetCard`, `ChangesCard`, summary and scope queries and helpers | WP5b, WP6a | M |
| WP7 | DECISIONS (new 10.13-10.16 and 9.52-ish; amend 10.3, 10.11, 10.12, 14.10-14.12, 14.16, 9.50, 14.18), WEB_UI, CHAT, mark the widget proposal and lookups plan replaced | — | S |
| WP8 | The one Durham model run (approved once): a new `fact-extractor cards run --bid durham --runs <copy>` on a scratch copy; then again, which must run 0 cards | all | S |

Parallel: WP1 with WP2; WP4 with WP5a; WP6a alongside WP4, WP5a, WP5b (web only); WP7 alongside WP6a/b.

### The 12 card prompts (`summaries/prompts/cards/`, general wording)

gates (every pass/fail and eligibility rule, as a table), submission (due date and time first, then how and where to
send, format, copies, forms, the question process), dates (every dated event as a calendar, estimated ones marked),
buyer, scoring (method, criteria with weights as a table, price share, stages), questions (contradictions and unclear
points to ask, with their facts, and the question deadline), contract (risks first), requirements; and the four
document-type cards: buyer_told (what the buyer told us outside the RFP, with who said it), competitors (and our next
steps), changed (what later documents changed), forms (each form to return, as a table). Plus `card-turn.md`: you are
writing one Overview card; nobody can answer a question; start with the content; use table, calendar or chart for lists,
dates and figures; cite every claim; say plainly when the documents do not state something.

### The Durham run: what to check

All 8 cards done with no error; no write tool offered or called; each cites at least one fact and every block line
resolves; Gates cites every current mandatory G/X fact; Submission and Key dates show the current `proposal.due`; no card
only "not stated"; count unchecked prose lines; total about $0.15 or less and 4 minutes or less; a second run spends
nothing. Recorded in DECISIONS Measurements.

### Risks

- Prose is no longer row-checked: only blocks and the prose figure check stand between a wrong figure and the page.
- Cards are written fresh, so two runs can differ more often.
- "What changed" as a prompt card may be weaker than today's code-built count (no read tool exposes document changes).
- The job's own thread and loop: the hand-off and the CLI's inline path must both be tested.
- A restart loses the queue and buffers; cards stay "Not written" or stale until the next run.
- Existing e2e specs (`overview-agent`, `widgets`, `pages`, `screenshots`, `pictures`) will break; they are not run.

### Questions for the owner

1. A stale card re-runs on its own (debounced, about $0.01 a card), or waits for a button? F9's rule 8 says on its own.
2. Keep "left off" (hide a card whose answer cites nothing, after the first batch), or always show all 8?
3. "What changed": add a read tool for the documents' changes, or rely on search?
4. Drop the library auto-pick in favour of suggestions? Recommended: yes.
5. Existing bids: no automatic spend, one "Write the cards" button? Recommended: yes.
6. Delete `chat/widget_lookup.py` and `eval widgets` now? Recommended: yes.
7. Should `fact-extractor bid run` (CLI) write the cards too?
8. Keep per-bid editing of system card prompts, with reset? (F6 says yes.)
9. 3 cards at once per bid?
10. The e2e specs that break: delete, mark skipped, or leave failing?

## F10. Conflicts become ask cards

### Design

- **One card, three places:** a `ConflictAsk` card on the Conflicts page, in the chat (in place of `ConflictCard`) and on
  the Overview ("Needs your answer"). A question written by code from the conflict's origin; a description: for each
  source the document, page, quoted fact and who said it; for each answer what it would change; one toggle per answer
  (several may be picked; "Ask the buyer" stands alone); an own-words field; Answer.
- **Clashes, decided by code** (new pure `ledger/clash.py`, no model). Each answer claims something about each fact or
  value it touches (gone, edited, flagged, stands; key = value). Two picks clash when: one is "Ask the buyer"; the
  conflict is a source conflict (only one citation can win); one pick changes nothing ("Keep…") and the other changes
  something; or both claim the same fact or key with different results. The server sends the clashing pairs with the
  conflict, so the card knows before sending; the answer route checks again (409).
- **On a clash:** nothing is recorded. Answer becomes "Talk it through in the chat": the dock opens with a code-written
  message and the picks; a note tells the chat to ask the user what to do next (as the outline's click note does,
  DECISIONS 9.47).
- **Answers that carry their own changes need no agent.** Code writes them inside `resolve`, as today
  (`ledger/service.py:417-419`) and as the outline does (9.48). The agent runs only for own words (with or without picks;
  picks are applied first and the agent is told so). "Ask the buyer" and "Keep…" start no run.
- **The run:** a headless chat turn (F8) offered only `search`, `get_fact`, `get_values`, `about`, `list_conflicts`,
  `edit_fact`, `add_fact`, `delete_fact`, `set_value`; it cannot resolve, raise or ask. Every write is tagged with the
  answer it belongs to and refused once that answer is taken back. Its last line is `APPLIED` or
  `NOT APPLIED: <reason>`, read by code. One run at a time per bid.
- **Progress:** each run is a JSON record (`ledger/conflict-runs/<id>.json`: status, tool step labels, entries written in
  words, Overview cards re-run, closing line, cost, error, times). The conflict carries its latest run; the card polls
  while a run is going, as the widget queries already poll.
- **Overview:** after an answer, a run or a take-back, the cards whose answer went stale (F8's answer hash) are re-run
  with the reason "conflict <id>", and show "Rewritten after your answer to '<title>'"; the conflict card lists them.
- **Ledger:** one `resolve` entry with `options: [i, j]` (and `option` kept for old readers), own words, run id; then each
  pick's changes, each tagged with an explicit `choice` (the resolve's id); the agent's entries too.
- **Take back:** `reopen` undoes the latest answer and every entry it owns, the agent's included, and cancels a running
  run.

### Found while planning (bugs today)

- Taking an answer back does not take back an added fact: `add` is missing from `CHOICE_OPS` (`bid/team.py:43`).
- Which answer owns a change is decided by log order (`team.py:51-63`), so a late write from an old run would be adopted
  by a newer answer. WP1 must make ownership explicit before any run writes.
- "Ask the buyer" says the conflict "stays open" (`domain/words.py:24`) but replay marks it resolved
  (`replay.py:247-257`).
- Some write-tool notes name tools a restricted run will not have (`chat/tools_write.py` 28-30, 82-83, 171-180), against
  DECISIONS 9.38.

### Work packages

Done for each: `OPENAI_API_KEY= uv run pytest -q`, mypy, `npm --prefix web run typecheck/lint/test/build`. No e2e.

| Package | What | Needs | Size |
| --- | --- | --- | --- |
| WP1 | Ledger: several picks, explicit ownership (`choice`, `run` on entries; `add` owned), `ledger/clash.py`, changes feed and replay for several picks | — | M |
| WP2 | API: `POST …/conflicts/{id}/answer` (409 on a clash), the conflict view gains question, clashes, exclusive answers, run, and each source's page and quote; regenerate types | WP1 | S/M |
| WP3 | Web: `ConflictAsk` everywhere; `AskCard` gains several picks and own words (the chat's card unchanged); logic in `lib/conflictsView.ts` with vitest | WP2 | M |
| WP4a | The run's message (`chat/conflict_message.py`), prompt `chat/prompts/conflict-decision.md`, a restricted tool mode (offered tools, write tag, refusals that name only offered tools) | F8 | M |
| WP4b | The runner (per-bid queue), run records, routes; a run left running at a restart becomes failed; scripted-model tests | F8, WP1, WP2, WP4a | M/L |
| WP5 | Handover to the chat on a clash: `conflict_choice` on the chat message, a note from `chat/prompts/plan-conflict-picked.md` | WP1, WP2 (web part after WP3) | M |
| WP6 | Overview: re-run stale cards after an answer, the "Rewritten after your answer" chip, the "Needs your answer" strip | F8, WP4b | M |
| WP7 | Docs and eval cases (new `evals/conflicts/` with a small runner; not run) | all | S (runner S/M) |

Order: WP1 → WP2 → WP3 and WP5's backend in parallel → WP5's web part. These four do not need F8 and can ship first
(until WP4b, own words are only recorded, as today). After F8: WP4a → WP4b → WP6. WP7 last.

### What F10 needs from F8's headless turn

The offered tools as a parameter (so write tools can be offered); no plan, approval or ask stage; a round limit; the
caller sets the system prompt, the question and the `Ctx` (write tag, guard); a progress callback per tool event; a
result (text, steps, entries written, cost); clean cancel; nothing written to the bid's chat session; an injectable model
client for scripted tests; and from the card runner: stale cards, `queue(ids, reason)`, and per card when and why it was
rewritten.

### Prompts (general wording, in the prompt snapshots)

- `conflict-decision.md`: apply the customer's decision to the facts; change only what it covers and every fact that
  states the changed thing; never resolve or raise a conflict; cite IDs from tools; change nothing when the words do not
  say what to change; end with APPLIED or NOT APPLIED.
- `plan-conflict-picked.md`: the customer picked these answers and they clash on these things; do not choose for them,
  ask what they want to do next.

### Eval cases (written, not run)

Own words that set a value; own words that keep both; vague words (NOT APPLIED, nothing written); a pick plus a note; words
that contradict the pick; take back after a run (facts as before).

### Docs

New DECISIONS 9.52 (the card, the run, clash rules, handover), 14.19 (one card on three pages); amend 9.1 (take back
includes the run's changes and adds), 9.40, 7.36, 9.38; `docs/CHAT.md`, `docs/WEB_UI.md`.

### Questions for the owner

1. Should a pick that carries its own changes also run the agent, to bring other facts that state the losing value into
   line? Recommended: no (a model call per click; values already follow).
2. "Ask the buyer" together with another answer ("use X for now and ask")? Recommended: no, it stands alone.
3. Which conflicts show on the Overview: all open ones, or only those a card's facts touch?
4. When a run fails or says NOT APPLIED: offer "Try again", or only "Take back" and "Continue in the chat"?
5. "Ask the buyer": should the conflict stay open (as its wording says) or count as resolved (as replay does)?
