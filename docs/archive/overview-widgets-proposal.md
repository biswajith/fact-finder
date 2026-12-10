Archived 2026-12-10: replaced by the Overview cards (F8); the current description is DECISIONS 10.13 to 10.16.

> Replaced by F8 (Overview cards, 2026-12-09): see DECISIONS 10.13 to 10.16. The text below is the old design.

# Overview widgets: design

First version, 2026-12-03; revised the same day so the reader sees the facts a widget uses, not its filter. Accepted the
same day; the first slice is built (see "Build plan").

> **Status 2026-12-08:** profiles, suggestions, planned widgets and a code-built "changes" shape are built, and the chat can add, hide, show and move cards (DECISIONS 10.11, 14.12, 14.16). Still not built: a library page of its own, columns edited by hand, selection by meaning.
 A clickable mock is in `web/mock` (`/bids/durham/board`, `/library`).

## The idea

Today the Overview shows eight summary sections that the code fixes (`summaries/sections.py`). Their prompts, rows and fact
categories are the same for every bid. The reader can only arrange them (`summaries/layout.py`, DECISIONS 14.11).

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
| `scope` | Which facts it is written from: categories and flags as a coarse first cut (as `Section.codes`, `unclear_too`), a search by meaning (the chat's search), facts or sources left out, or one document. Saved so it runs on any bid; never shown to the reader as such (see below) |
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

`overview.json` names instances instead of fixed card keys. The rules of DECISIONS 14.11 stay: a widget added later goes at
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
   proposes a definition (title, scope, shape); the page shows it, the reader corrects or accepts, and only then is it
   written. The reader sees which facts it would use before any money is spent on writing.
4. **Add from the library.** A picker lists the library's definitions; adding one writes it for this bid.

## What the reader sees of the scope

The facts, never the filter. Categories, codes and keywords are how the app selects facts, not how a bid manager or writer
thinks: asking for them makes the reader say twice what they already said in words, in labels that are ours ("Exclusions"
or "Gates"?), and keywords miss the fact that says "fees" where the reader thought "price". What a reader can judge is the
result. So the add and edit dialogs show:

- **What it uses**: "Uses 16 facts on Durham", with a few of them and a way to see all;
- **Where they come from**: "12 from the RFP and addenda, 3 from the call, 1 from our notes", since whether a point is the
  buyer's word or our own note does matter to them, and each sample fact carries its source;
- **A correction in words**: "also include cyber insurance", "leave out our notes". One model call (REFINE) turns it into
  a change of scope; the count and the samples update, and each correction is listed with its effect ("16 → 17 facts").

The card's "How this is made" says the same: what it asks for, how many facts it uses and from where. The filter itself is
shown only to whoever looks after the library, behind "Show the filter it runs on every bid", because a library widget
runs it on bids nobody has checked yet.

Selection leans on the chat's search by meaning, with the categories as a coarse first cut, not on keyword matching: that is
what makes it reasonable to hide the filter.

## How the Overview is planned

A **profile** (bid manager, bid writer, or one the team saves) lists definitions in order with widths. A new bid takes the
profile's layout; the reader can still move, hide and add. The profile is chosen by the reader, not guessed.

Until 2026-12-08 the model did not rearrange the Overview per bid; since then it lays out a new bid's first Overview only (DECISIONS 10.11), and the rest of this paragraph holds for every other case. Fixed rows were chosen so the screen has the same shape for every RFP
(DECISIONS 10.1): a layout that moves on its own loses that. At most, the model may *suggest* widgets a bid seems to need
("this bid has 40 insurance facts; add Insurance and bonds?"), and the reader accepts or not.

## Writing a widget

One path for every shape, generalising `SummaryService`:

1. **Select** the facts: by scope. Categories and flags as `section_facts`; a query through the chat's search by
   meaning; facts or sources left out; a document as `writeup.select`. Deleted and replaced facts never join (DECISIONS 10.8). Capped as write-ups are.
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
| `summaries/define.py` + `prompts/define.md`, `prompts/refine.md` (new) | DEFINE: a description to a proposed definition; REFINE: a correction in words to a change of scope |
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
4. **Add from a description.** DEFINE and REFINE, with the reader checking the facts and shape before writing.
5. **Profiles.** Bid manager and bid writer layouts; a saved team profile.
6. **Suggestions** (optional). The model proposes widgets for a bid; the reader accepts.

Phases 1 and 2 mostly join existing parts. Phases 3 and 4 are the real new work. Phase 6 should wait until 1 to 5 are used.

## Build plan: the first slice (2026-12-03)

Accepted to build. The first slice gets widgets working end to end; the rest of the phases follow. Built 2026-12-03:
DECISIONS 14.12 records what was built and why.

**Parity first.** The built-in cards stay on today's code path: `SummaryService`, its prompts and `summaries.json` are not
touched, so phase 1's refactor is not needed for parity and is dropped. Widgets are a layer beside the summaries. A bid
with no widget reads and shows exactly as before; the prompt snapshot test proves no existing prompt changed.

**In this slice**

| Part | What |
| --- | --- |
| Storage | `_bids/<bid>/widgets.json`: the bid's own definitions, the library widgets it shows, and what was written for each. `<runs>/_widgets/library.json`: the library |
| `summaries/widgets.py` | Definitions, scope selection (categories, words, sources left out, or a fact list for a pinned widget), sources, the stores |
| `summaries/define.py` + `prompts/widget-define.md`, `prompts/widget-refine.md` | DEFINE (a description to a definition) and REFINE (a correction in words to a new scope) |
| `summaries/widget_service.py` | Writes a widget with the chat's write-up pipeline (plan, check, write), one at a time per bid in the background; stale by fingerprint or definition version |
| `summaries/layout.py` | A layout may name the bid's widgets as cards; old layouts read as before |
| `api/widgets.py` | List, propose, refine, preview, try a draft, create, edit, write, pin a write-up or chart, save to the library, add from it, remove, delete from it |
| Overview | A widget card (status, menu, "How this is made"), the Add widget dialog (describe, check the facts, correct in words; or from the library), the edit dialog |
| Chat | "Pin to Overview" and "Save to library" on a write-up; "Pin to Overview" on a chart |
| Tests | Unit and API tests with scripted model answers; Playwright: add from a description, pin from the chat, save to and add from the library |

**Not in this slice:** profiles, suggestions, a library page of its own (the Add dialog holds it), shapes the model writes
other than a write-up (table, list, chart), and selection by meaning (DEFINE picks categories and words; the reader checks
the facts). A pinned chart is kept as drawn: out of date when its facts change, redrawn by asking the chat again.

## Questions, with recommended answers

1. **Can a reader change a built-in's prompt or rows?** Decided (2026-12-03): no, and there is no copy to edit either. The
   page shows a built-in as text, never as fields. Its prompt is the app's prompt file, changed only in code with the
   parity replay, so the built-ins stay the parity reference and the same on every bid. A reader who wants a different
   summary adds a widget of their own from a description.
2. **Who may save to the library?** Recommended: anyone, for now; the app has no users or roles yet. Revisit with the Java
   port's permissions.
3. **Is a library definition copied onto the bid or referenced?** Recommended: referenced, with the bid's instance
   recording the definition's hash. An edited library widget makes its instances stale, as a changed prompt would.
4. **Can the model emit a new shape?** Recommended: never. A shape is a component we own; a new one is a code change.
5. **Does a pinned write-up refresh?** Recommended: it is `by_hand` by default, since the customer asked for it at one
   moment; it shows "out of date" when its facts change, and the reader rewrites it with one press.
6. **Do chat answers see widgets?** Recommended: yes, read only, through the same `[[summary:ID]]` marker, so the chat can
   point at a card rather than restating it.
