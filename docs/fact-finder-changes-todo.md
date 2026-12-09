# To-do: bring over the changes made on the other machine (2026-12-09)

Work done in another copy of this app (the "fact-finder" folder on the owner's Mac, started from main at d925787) and
described in its change log (`fact-finder-changes.html`, seen as photos, 2026-12-09). None of it is on GitHub. Each item
below is to be built here. A line marked "(not legible)" could not be read in the photos: check the change log before
building it.

Order: F1 to F5 are small and stand alone. F6 to F8 are one piece of work (the Overview cards) and go in that order.
F10 builds on F8's headless chat turn.

## F1. Home page greeting by the hour

| Hour | Before | Now |
| --- | --- | --- |
| 05:00–11:59 | Good morning. | Good morning. |
| 12:00–16:59 | Good afternoon. | Good afternoon. |
| 17:00–20:59 | Good afternoon. (until 18:00) | Good evening. |
| 21:00–04:59 | Good evening. | Working late? |

File: `web/src/home/HomePage.tsx`.

## F2. Bids-page chat: the bid record, CSV, outputs, calendar grid (replaces most of C8 and C9)

- **Bid record:** each bid's block for the combining call starts with a RECORD (what `list_bids` keeps: status, dates,
  stage), so the Bids-page chat can say the current state of a bid. Files: `chat/home/bidtool.py` (`bid_record`),
  `chat/home/lookups.py`, `prompts/home-combine.md`. Still check C8's due-date case: the record must carry the documents'
  `proposal.due` when nobody typed a due date.
- **CSV download:** a chat table downloads as `.csv`: its columns, then a Sources column of fact IDs; UTF-8 with BOM for
  Excel; every cell quoted; no row limit. `summaries/table.py` (`table_csv`, `csv_name`); route
  `GET /api/bids/{bid}/chat/tables/{id}/file`. Excel (C9) is not in it.
- **Outputs in the Bids-page chat:** charts (Gantt too), calendars, tables and summaries that a bid lookup made show in
  the Bids-page answer, with a MADE list. New `chat/home/outputs.py`; `home/state.py`, `home/turn.py`, `home/blocks.py`,
  `HomeMarkdown.tsx`, `homeBlocks.ts`.
- **Calendar grid:** a calendar block can show a month grid as well as a list. New `ui/CalendarGrid.tsx`,
  `lib/calendarView.ts`, `chat/CalendarBlock.tsx`.
- **Chat rule 19:** "a CSV file or a spreadsheet" leads to the `table` tool. `prompts/system.md`, `prompts/tools.md`.

## F3. "Read as" role lock on the Overview

- (Title and problem not legible.) Fix: "Back to the assistant's layout" now sets `standard: false` and
  `arranged_by_reader: false`. The lock note tells the user this way back.
- Files: `summaries/arrangement.py` (`back_to_planned`), `lib/arrangementView.ts`, DECISIONS §14.11. Tests:
  `test_overview_arrangement…` (name cut off), `test_api_arrangement.py`, `arrangementView.test.ts`.

## F4. Outline page: Back during a run

- Problem: while the outline was being made, Back from a part did not leave the run view; the history held duplicate
  `view=drafting` entries.
- `OutlinePage.tsx`: a run start pushes `view=drafting` only when the page is not on it already.
- `ChangeBox.tsx`: `chat=1` is added once. A message sent replaces the entry; only "open the dock" pushes one.
- New e2e test in `web/e2e/outline-live.spec.ts`.

## F5. Small citation labels

- A citation chip in a card shows the document and place, for example `RFP p7.6` (page 7, unit 6).
- Files: `lib/factsView.ts` (`unitLabel`), `chat/CiteChip.tsx`, `chat/compactCites.tsx` (one more file name cut off).
- Caldera's long document label was changed to "Attachments" (bid data, not code).

## F6. The 8 Overview sections become system widgets (replaces O1's design)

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
- Known gaps there: Reset has no confirm step (rest cut off); no e2e test for "Update summaries"; the `ayar` skill was only
  partly reworded.

## F7. The Overview streams in, and widget writes are logged

- After a read, the job queues the cards and reports done. The Overview opens at once, and each card fills in as it is
  stored.
- Each widget write logs bid, widget, reason and state to the server's stderr (`api/app.py` `_log_widget_writes`).
- Files: `api/jobs.py`, `summaries/widget_service.py`.

## F8. System cards are written by the chat's own turn

Replaces F6's fixed-row writing for the 8 system cards. All 8 are of shape `chat`; a user widget of shape `rows` still
uses the old row prompt.

- New `chat/headless.py`: one chat turn on a fixed question, with no web session. It offers read tools and
  chart/calendar/table/summarise only (`OFFERED`).
- Each card's question is in new `summaries/prompts/system-questions.md`.
- New `summaries/answer_hash.py`: a card is out of date when a fact its answer cites changes, or the documents change.
- Card cost is in the dev tab (`api/dev.py`).
- Measured there: a real run on Caldera, 8 cards in about 3 minutes, $0.075; the Gates card covers all 5 mandatory gates.
  Here: a model run, so ask first.

## F9. Chat rules about the response

| Rule | Change |
| --- | --- |
| 2a (new) | An instruction about the response is recorded with a tool. The chat does not only agree to it. |
| 6 | Say only what you did. Never promise an action with no tool call. |
| 8 | Cards are rewritten on their own when what they rest on changes. Call `generate_summary` only on request. |

File: `chat/prompts/system.md`; prompt snapshots updated. General words, no example from one bid (prompt wording: needs the
owner's approval).

## F10. Conflicts page as ask cards (in progress there)

User picks an option → `ledger.resolve` records it → a run is queued (`api/conflict_runs.py`) → a headless agent edits the
facts (ACTING tools).

- Route `POST /api/bids/{bid}/conflicts/{id}/answer`. An "Ask the buyer" option starts no run.
- The agent may use only read tools plus `edit_fact`, `add_fact`, `delete_fact`, `set_value`. It never resolves a
  conflict.
- Its message: new `chat/conflict_message.py` and `prompts/conflict-decision.md`.
- Web: new `conflicts/ConflictAsk.tsx`, `ConflictsPage.tsx`, `lib/conflictsView.ts`; e2e `conflict-ask.spec.ts`.
- DECISIONS §38 there. Not yet run on a real model.
- Also wanted (the owner, 2026-12-09): the card has a detailed description; the user may pick more than one answer; the
  Overview cards change after the answer.
