> Archived (2026-12-05): built, or superseded. The code as built is described in DECISIONS 9.39 and 14.12.

# Plan: a table widget (#2)

Status: built (2026-12-03) with the defaults below: columns in words only, a row merges facts only when they state the same item, no tables in the chat at first (built 2026-12-04, DECISIONS 9.39). DECISIONS 14.12. Follows `docs/overview-widgets-proposal.md` and DECISIONS 14.12.

## The problem

A widget is always written as a write-up: 3 to 6 sections of prose, 1 to 4 claims each. Asked for "a table of all vendor
commitments that apply post award", it gives prose, and at most 24 points from Durham's 41 post-award facts. Two reasons:

- The planner (`writeup-plan.md`) can only *show* a table the documents already have (T1, T2…). It cannot make one.
- Its sections and claim limits are for a summary: they merge and drop items by design. "All" is lost.

## What the reader gets

They ask in words, as now. DEFINE sees "a table of…" and proposes a table with its columns:

> **Post-award commitments**: a table, columns *Commitment · Detail · When*. Uses 41 facts: 41 from the RFP and addenda.

They correct it in words, as now ("add a column for who checks it", "only the insurance ones"), and **Try it** shows the
table before it is added. On the Overview the card shows:

| Commitment | Detail | When | Source |
|---|---|---|---|
| General liability insurance | $1,000,000 each occurrence, $2,000,000 aggregate | Throughout the contract | Contract · p.10 |
| Monthly status report | … | By the 5th of each month | Contract · p.14 |

Then a footer: **✓ Checked: every figure is in the facts cited · 41 facts, 38 rows · 2 facts in no row (show them)**.
Copy as CSV sits next to Copy.

## How it works

### 1. DEFINE picks the shape (prompt change)

DEFINE gains two fields: `"shape": "writeup" | "table"`, and for a table `"columns": ["...", ...]`. There are 2 to 5
columns, the first naming the item. It picks a table when the request asks for one or for a list of every X ("all",
"each", "list"). The reader never sees the word "shape". The dialog shows "A table: Commitment · Detail · When", and
REFINE can change the columns in words.

### 2. Writing a table (new call, new prompt `widget-table.md`)

`write_table(client, paths, ask, columns)` sends one TABLE call. The input is the task, the columns, and the facts in
the write-up's catalogue form (IDs, category and text). It answers:

```json
{"title": "...", "rows": [{"cells": ["General liability insurance", "$1,000,000 each occurrence…", "Throughout"], "fact_ids": ["f_…"]}]}
```

The prompt's rules:
- one row for each thing the task asks for, with nothing merged away;
- every row cites the facts it rests on;
- a cell holds only what its facts say, and an empty cell is fine;
- rows come in document order unless the task asks otherwise.

More than about 60 facts are sent in batches of 60 (`asyncio.gather`), and the rows are joined in fact order. A 41-fact
table is one call. A write-up takes two.

### 3. The check (code, reused)

- **Each row** is checked with `summaries/check.passes`, the check every write-up claim already gets. It runs on the
  row's cells joined, against its cited facts. A row that cites no known fact, or has a figure not in its facts, is
  dropped and counted, as a write-up claim is.
- **Facts in no row**: the facts the scope picked that no kept row cites are listed, so the reader sees what "all"
  missed. This check is new and cheap: it compares two sets of IDs.
- **The columns** must be the ones asked for; extra cells are cut and missing cells are left empty.

### 4. Storing and showing

- A table is stored like a write-up: `chat/tables/t_<hash>.json` holds the title, columns, rows (cells and fact IDs),
  checks (rows, dropped, facts in no row) and the prompt hash. A route `GET /bids/{bid}/chat/tables/{id}` reads it.
- What was written for a widget gets `table_id` next to `writeup_id` and `chart_id`. Staleness, versions, the queue,
  Try it, "add it as tried" and errors stay as they are. `WidgetService.build` and `attempt` call `write_table` when
  the shape is `table`.
- `TableBlock.tsx` draws the table, with a source chip in each row that opens the fact (as the write-up's citations do),
  the checks footer, a "show" list of the facts in no row, and Copy as CSV. It is used by `WidgetCard` and by Try it.

### 5. Parity and docs

The new prompt goes in the prompt snapshot (`tests/prompt_snapshot/build.py`), so it is pinned byte for byte for the
Java port. Built-in Overview cards are untouched. DECISIONS 14.12 and `WEB_UI.md` gain the table shape.

## Tests

- **Unit:**
  - parse a table answer, and cut or pad its cells;
  - a row with a figure not in its facts is dropped and counted;
  - facts in no row are listed;
  - batches are joined in fact order;
  - DEFINE's shape and columns are checked: a known shape, 2 to 5 columns, short names.
- **API:**
  - try a table draft, then add it as tried;
  - a table widget is written in the background and goes out of date when a fact changes.
- **e2e** (scripted model, one row per fact):
  - "A table of every deadline" is proposed as a table and tried, and the card shows rows with sources and the checks
    footer;
  - a correction changes a column.
- **Break checks:** turn off the row check, and drop the in-no-row list. Each must turn its test red.
- **One real-model run on Durham** (about 3 calls): the post-award request, to check that the rows cover the 41 facts
  and that the figures hold.

## Steps

1. Backend shape and columns: definition, scope check, DEFINE and REFINE prompts, wire types, snapshot.
2. `write_table` with its prompt, check and store, the read route and unit tests.
3. WidgetService: write, attempt and adopt for tables; API tests.
4. Front end: `TableBlock`, the card, Try it, and the dialog line "A table: …"; e2e tests.
5. Real-model run on Durham, docs, then commit.

## Questions for you

1. **Columns:** DEFINE proposes them and you correct them in words, as with the facts. Or should the dialog also let
   you rename and reorder them directly? (I'd start with words only.)
2. **One row for each fact, or rows the model merges?** Merging makes a shorter table, but it is how "all" gets lost.
   (I'd say a row may cite several facts only when they state the same thing.)
3. **Should the chat get tables too?** The pipeline would allow it ("table the commitments" in the chat, then pin it).
   (I'd leave that for later.)
