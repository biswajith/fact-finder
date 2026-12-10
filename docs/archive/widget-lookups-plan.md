Archived 2026-12-10: replaced by the Overview cards (F8); the current description is DECISIONS 10.13 to 10.16.

> Replaced by F8 (Overview cards, 2026-12-09): see DECISIONS 10.13 to 10.16. The text below is the old design.

# Plan: make a widget the way the chat answers

Status: built for the eval only (2026-12-07): `fact-extractor eval widgets` reaches it; the app (API and pages) does not use it
yet. Written 2026-12-03. It replaces how a widget picks its facts (DEFINE and REFINE). The table shape,
Try it and the list of facts each correction left out stay as they are.

## The problem, stated once

A widget has to pick **the facts the reader means** from **the reader's words**, on this bid and on any other bid it is
added to.

Today a model that never sees the facts guesses a filter: categories, flags and words. Code then applies the filter.
Every failure seen on Durham comes from that one design:

- "cover" matched "recovery" and "covers". "insur" missed the facts that say only "coverage".
- REFINE narrowed by listing exceptions one by one, then cut the limits out, then let off-topic facts back in.
- DEFINE picked the post-award flag, then restated its topic in words ("commit", "oblig"…), which cut 40 facts to 3, then
  to 23.

The fixes so far were prompt rules, each tuned to the last bad run and each checked on one run. They moved the error
rather than removing it, and nothing measured whether picking got better in general.

## The idea

The reader already gets the right facts from the chat. The chat starts from their words, breaks them into parts, looks the
facts up with its read tools, reads what it found, and only then writes. A widget should be made the same way. The model
picks facts it has **read**, and writes the widget's task (its prompt) **from what it found**, not from the words alone.

### 1. Break the request down (reused: `chat/breakdown.py`)

The request becomes the parts its answer is made of, and the request and its parts run as the first search. This is the
same as a chat question.

### 2. Look up (reused: the chat's read tools and its EXPLORE loop)

The tools are `search` (by words and by meaning, with category, flag and section filters), `get_fact` (with the other facts
of its section), `about` and `get_values`. There are up to 4 rounds, and only tools that read may run. This loop is what
already finds "the target ARR" and "all five mandatory requirements" in the chat. Nothing new is learnt here.

### 3. Propose the widget (new: one tool, `propose_widget`, in place of `propose_plan`)

| Field | What it is |
| --- | --- |
| `title`, `shape`, `columns` | As now: a write-up or a table, from the reader's words |
| `fact_ids` | The facts it uses: only IDs a tool returned this session, and only facts it saw (the `propose_plan` rule) |
| `task` | **The optimised prompt**: what the writer is told, sharpened by what was found but **generic**: it names kinds of fact, never this bid's names, figures or items. For example: "A table of every obligation the winning vendor takes on after award: what it must do, keep, provide or pay, with the detail and when it applies. One row for each obligation." |
| `left_out` | Facts it read and chose not to use, each with a reason in a few words. The reader sees them, as today's correction lists |
| `lookups` | The searches that found the facts (queries and filters), kept for other bids (step 6). Generic too: no names or figures of this bid |

Code checks it, as `propose_plan` is checked: unknown or unseen IDs are refused, and the counts come from the IDs, not from
the model.

**A widget must never become bid-specific.** It belongs in the library, so it has to run on any bid. What is stored is the
title, task, shape, columns and lookups, and none of them may hold this bid's names or figures. The fact IDs are this bid's
result, found again on every other bid and never part of the definition. Code checks the task, title, columns and lookup
queries before it accepts the proposal. Any figure (a digit), or any name the bid records (the buyer, people,
organisations, systems: `about`'s names), sends the proposal back once with what to take out. A proposal that still fails
is refused.

### 4. The reader checks it (the dialog as now)

The dialog shows how many facts, from where, a few of them, what was left out and why, how it is drawn, and Try it. A
correction in words ("only the insurance ones", "add the term and renewals") **continues the same conversation**: the
model gets the correction, looks up again if it needs to, and proposes again. REFINE and its prompt rules go.

### 5. Writing (as now)

The write-up or table is written from `task` and `fact_ids`. Nothing here changes: the row and claim checks, Try it, out of
date and the facts in no row.

### 6. On another bid (library widgets)

A fact list belongs to one bid. On another bid the widget is made again from its `task`, starting from the stored
`lookups` as the first search, so it needs fewer rounds. The result is kept until that bid's facts change (the
fingerprint, as now). This costs a few calls the first time a library widget is shown on a bid, and nothing after that.

## Measure before choosing (step 0)

An eval set, `evals/widgets/*.yaml`, in the chat eval's format (a fact is named by its document and a piece of its text):

- About 10 requests over Durham and Caldera, in a bid manager's words. Durham:
  - the post-award commitments table;
  - each insurance cover with its limit;
  - key deadlines;
  - what we must submit and how;
  - the evaluation criteria and their weights;
  - risks we would have to price;
  - open questions for the buyer.

  Caldera:
  - who decides and who influences;
  - the commercial terms;
  - what the customer cares about most.
- For each request, the facts it should use. **I draft them offline from the facts; you check them.** The labels are the
  measure, so they must be yours.
- A runner (`fact-extractor eval widgets`) reports, per request and approach, precision and recall of the chosen facts,
  calls, seconds and dollars. Repeat runs to see the noise.

The approaches compared on the same set:

1. **Today's DEFINE** (a filter guessed blind): the baseline.
2. **Lookups** (this plan).

Build the winner, not the plan, if the numbers say otherwise.

## What goes away if lookups win

- The scope as a filter for new widgets: `codes`, `words`, `without`, `flags` and `skip_levels`. They are kept only to
  read old widgets until those are made again.
- `define.py`'s DEFINE and REFINE calls, their prompts, and the patch rules in them, including the DEFINE flag rule
  committed last (c947f36), which did not work. The `difference` list stays: it moves to the new proposal.
- `REFINE_SHOWN`, `flags_block`, `categories_block`, `form_of`, and the word matching in `widgets._fits`, if nothing else
  uses them.

## Cost

DEFINE is 1 call. Lookups are 1 breakdown call, 2 to 5 rounds, and the proposal: about 4 to 7 calls and 15 to 40 seconds,
like a chat question. A correction is 1 to 3 calls. Writing is unchanged.

## Steps

1. The eval set: I draft the requests and expected facts; you check them.
2. The runner, and the baseline numbers for today's DEFINE.
3. `propose_widget` and the widget loop, reusing breakdown, the read tools and the EXPLORE guard; its prompt.
4. Run the eval and compare. Stop here if it does not win.
5. Corrections as a continued conversation, library widgets made again per bid, and the dialog's "left out, and why".
6. Remove what it replaces (above), docs, e2e tests, then commit.

## Questions for you

1. Is 15 to 40 seconds and a few calls to propose a widget acceptable? That is about the cost of a chat question.
2. Library widgets on another bid: made again from the task (better facts, a few calls once per bid), or the stored
   lookups replayed in code with no model call (cheaper, but blind again)? I'd make them again.
3. The eval labels: should I draft them for you to check, or would you rather name the requests yourself?
