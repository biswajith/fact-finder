# Overview widgets: design

First version, 2026-12-03. A proposal, not accepted. Nothing here is built.

## The idea

Today the Overview shows eight summary sections that the code fixes (`summaries/sections.py`). Their prompts, rows and fact
categories are the same for every bid. The reader can only arrange them (`summaries/layout.py`, DECISIONS 10.11).

The proposal: every card on the Overview is a **widget**, a summary written by the model from a prompt. Nothing about which
widgets exist is fixed in code. The reader can add a widget on demand, keep it on the bid, and save it to a library that
every bid can use. What a bid shows first follows the reader's preferences (bid manager or bid writer).

One rule does not change: **the model writes a widget's content, never its UI.** A widget is drawn by one of a small set of
components we own, and every figure it shows passes the figure check. That keeps the Overview something the team can trust.

## What already exists

| Needed | Already in the app |
| --- | --- |
| A card written from a prompt | The eight sections, each from `summaries/prompts/` (`rows-system.md`, `dates-system.md`, `sections.md`) |
| A summary made on request | The chat's `summarise` tool: plan, check, write (`summaries/writeup.py`), stored as `chat/writeups/<id>.json` |
| Other shapes | Charts (`chat/charts/<id>.json`, `ChartBlock.tsx`) and timelines (`Timeline.tsx`) |
| Trust | The figure check: a row is checked only if every figure is in the facts it cites (`summaries/check.py`); a write-up's table comparisons are recomputed (`summaries/compare.py`) |
| Knowing when to rewrite | A fingerprint of the facts and conflict decisions a section was written from (`summaries/fingerprint.py`) |
| Rewriting in the background | One queue per bid, one section at a time, a failed rebuild keeps the old rows (`summaries/service.py`) |
| A layout per bid | `overview.json`: order, width, hidden (`summaries/layout.py`, `web/src/lib/overviewLayout.ts`) |
| Which prompt gave an answer | Every stored answer records its prompt's hash (DECISIONS, prompt records) |

The parts exist; what is missing is one idea that joins them: a widget **definition** apart from its **content**.

## The model

### Definition

What a widget is, with nothing from any one bid in it. Stored as JSON.

| Field | What it holds |
| --- | --- |
| `id` | `wd_<hash>`; the built-in ones keep today's keys (`buyer`, `submission`, ... `dates`) |
| `title` | The card's heading |
| `about` | What to summarise, in the reader's words: the prompt's task |
| `scope` | Which facts it is written from: categories and flags (as `Section.codes`, `unclear_too`), or a search query, or one document |
| `shape` | `rows` (fixed row names, as today), `list`, `dates`, `writeup`, `chart` or `table` |
| `rows` | For `rows` only: the row names and what goes in each, as `sections.md` gives them |
| `refresh` | `on_read` (written as part of reading a bid, as today), `on_open` (written the first time it is shown) or `by_hand` |
| `origin` | `builtin`, `library` or `bid` |

The eight sections become eight built-in definitions, built from `sections.md` exactly as now. Their prompts do not change.

### Instance

A definition on one bid, with what the model wrote: the rows or sections, the facts they cite, the fingerprint, the prompt
hash, the time, the error if the last write failed. Today's `summaries.json` sections are instances of the built-ins; a
custom widget's instance lives beside them.

### Layout

`overview.json` names instances instead of fixed card keys. The rules of DECISIONS 10.11 stay: a widget added later goes at
the end of a saved layout; one that no longer exists is dropped on read; saves are kept in order.

### Library

Definitions saved for every bid, in the workspace beside `_bids/` (for example `_widgets/<id>.json`). A saved definition
keeps `about`, `scope` and `shape`, never the fact IDs it cited on the bid it came from: on another bid it is written again
from that bid's facts. A definition whose scope is a fact list cannot be saved to the library; it must be turned into a
query or categories first.

## How a reader gets a widget

1. **Pin from the chat.** A write-up, chart or timeline the chat made gets a "Pin to Overview" button. The pinned widget
   is a `bid` definition whose `about` is the customer's request and whose content is the stored write-up, as checked.
2. **Save to the library.** From a pinned or custom widget: "Use on every bid". The definition is copied with its scope
   made portable (see above).
3. **Add from a description.** "Add widget" on the Overview: the reader says what they want. One model call (DEFINE)
   proposes a definition (title, scope, shape); the page shows it, the reader edits or accepts, and only then is it written.
   The reader sees which facts it would use before any money is spent on writing.
4. **Add from the library.** A picker lists the library's definitions; adding one writes it for this bid.

## How the Overview is planned

A **profile** (bid manager, bid writer, or one the team saves) lists definitions in order with widths. A new bid takes the
profile's layout; the reader can still move, hide and add. The profile is chosen by the reader, not guessed.

The model does not rearrange the Overview per bid. Fixed rows were chosen so the screen has the same shape for every RFP
(DECISIONS 10.1): a layout that moves on its own loses that. At most, the model may *suggest* widgets a bid seems to need
("this bid has 40 insurance facts; add Insurance and bonds?"), and the reader accepts or not.

## Writing a widget

One path for every shape, generalising `SummaryService`:

1. **Select** the facts: by scope. Categories and flags as `section_facts`; a query through the chat's search; a
   document as `writeup.select`. Deleted and replaced facts never join (DECISIONS 10.8). Capped as write-ups are.
2. **Write**: `rows` and `dates` use today's prompts and parsers; `writeup` uses today's plan, check and write; `chart`
   and `table` use the chat's chart tool rules (each value cites facts holding its figures).
3. **Check**: the figure check for every shape. A row that fails shows its facts as "Not verified", as today; a write-up
   claim that fails is dropped; a chart value that fails is listed under "not drawn".
4. **Store** with the fingerprint of the selected facts and decisions, and the prompt hash.

**Stale**: as today, by fingerprint. For a query scope the fingerprint covers the facts the search returned, and the
search runs again when the bid's facts change; a different result makes the widget stale.

**Cost**: built-ins keep `on_read`. Custom widgets default to `on_open`, and are rewritten only when stale and shown. The
developer report counts each widget's calls, as it does the summaries' cost now.

## What changes in the code

| Area | Change |
| --- | --- |
| `summaries/sections.py` | `Section` becomes a definition; the eight are the built-ins. A loader adds bid and library definitions |
| `summaries/service.py` | Builds instances by definition, not by `SECTIONS`; scope selection and shape dispatch |
| `summaries/layout.py` | Cards are instance IDs; the known set comes from the bid's definitions, not `CARDS` |
| `summaries/widgets.py` (new) | Definitions: read, save, check, copy to the library, make portable |
| `summaries/define.py` + `prompts/define.md` (new) | DEFINE: a description to a proposed definition |
| `store/layout.py` | `_widgets/` in the workspace; `widgets/` in the bid folder |
| `api/` | List, create, update, delete definitions; pin from a write-up or chart; add from the library; profiles |
| `web/src/overview/` | One card component per shape (reusing `SectionCard`, `WriteupBlock`, `ChartBlock`, `Timeline`); "Add widget"; the library picker |
| `web/src/chat/` | "Pin to Overview" on write-ups, charts and timelines |

And, as every change does, delete what this makes obsolete: the hard-coded `CARDS` and `DEFAULT_LAYOUT` lists, `ON_READ`
as a constant, and any section-only path in the service.

## Parity with the Java port

This app is the reference for the Java port, and its behaviour is frozen until the parity baseline is recorded. The
proposal keeps parity only if:

- the eight built-in definitions are built from the same prompt files and give byte-identical prompts, parses and stored
  sections on the recorded answers;
- a bid with no custom widgets and no profile shows exactly today's Overview and `overview.json` reads as before;
- everything else is new behaviour with its own tests and recordings.

Phase 1 below is a refactor that the parity replay must prove changes nothing. If that cannot be shown, the work waits
until after the port's baseline.

## Phases

1. **Definitions under the hood.** The eight sections become built-in definitions; service and layout use them. No visible
   change. Done when the parity replay gives the same Overview on all three bids.
2. **Pin from the chat.** Write-ups, charts and timelines can be pinned to a bid's Overview. No new model call.
3. **The library.** Save a definition for every bid; add one from the library; `on_open` writing.
4. **Add from a description.** DEFINE, with the reader confirming scope and shape before writing.
5. **Profiles.** Bid manager and bid writer layouts; a saved team profile.
6. **Suggestions** (optional). The model proposes widgets for a bid; the reader accepts.

Phases 1 and 2 mostly join existing parts. Phases 3 and 4 are the real new work. Phase 6 should wait until 1 to 5 are used.

## Questions, with recommended answers

1. **Can a reader change a built-in's prompt or rows?** Recommended: no. Copy it to a custom widget and change the copy, so
   the built-ins stay the parity reference and the same on every bid.
2. **Who may save to the library?** Recommended: anyone, for now; the app has no users or roles yet. Revisit with the Java
   port's permissions.
3. **Is a library definition copied onto the bid or referenced?** Recommended: referenced, with the bid's instance
   recording the definition's hash. An edited library widget makes its instances stale, as a changed prompt would.
4. **Can the model emit a new shape?** Recommended: never. A shape is a component we own; a new one is a code change.
5. **Does a pinned write-up refresh?** Recommended: it is `by_hand` by default, since the customer asked for it at one
   moment; it shows "out of date" when its facts change, and the reader rewrites it with one press.
6. **Do chat answers see widgets?** Recommended: yes, read only, through the same `[[summary:ID]]` marker, so the chat can
   point at a card rather than restating it.
