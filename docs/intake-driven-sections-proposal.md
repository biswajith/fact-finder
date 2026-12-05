# Overview sections chosen by the bid: proposal

First version, 2026-12-04. Not accepted yet; nothing built.

## The idea

Today every bid's Overview shows the same eight sections, in the same order, whatever the bid holds (DECISIONS 10.1:
"the same shape for every RFP"). An RFP with no real scoring method still gets a Scoring criteria card, filled with
"not stated". Deal notes give us competitors and actions for our team, but no section shows them.

The proposal: **what was put into the bid decides which sections the Overview shows.** Two signals decide it:

1. **The documents uploaded at intake.** Known before any token is spent. This decides whether a section can exist at all.
2. **How much each section has to say once the bid is read.** This decides whether a section that can exist is shown.

A section with too little behind it is **hidden** (decided 2026-12-04). The gap it leaves still reaches the reader as a
clarification (see "A hidden gap is not lost").

This reverses DECISIONS 10.1 on purpose, and it changes behaviour the Java port copies. It lands only as a recorded
decision, with the port told.

## What already exists

- **Document types from intake:** RFP, reissued RFP, change addendum, Q&A addendum, call transcript, deal notes and
  fill-in template. Every document's type is confirmed before reading.
- **Labels that no section shows:** competitor intelligence and actions for our team, both only from deal notes.
- **A per-row "not stated":** the section writer already says when a row has nothing behind it. We drop those items
  today and keep nothing of the count.
- **The figure check:** each row is marked checked or not.
- **A Changes page** that already lists what an addendum changed (DECISIONS 14.8).
- **Per-bid layout:** order, width and hidden, set by the reader.

## Signal 1: the documents in the bid

| If the bid has | It gains | Built from |
| --- | --- | --- |
| Only an RFP (and its addenda) | The core sections, nothing extra | As today |
| A call transcript or deal notes | **What the buyer told us**: priorities, who decides, budget, as said in the call or notes | PRIORITY, DECIDER, BUDGET facts from those documents |
| Deal notes | **Competitors and next steps** | COMPETITOR and ACTION facts |
| A change addendum or reissued RFP | **What changed**: a short card with a count and a link to the Changes page, not a second summary | The Changes page's data |
| A fill-in template | **Forms to complete**: each form and what it asks for | The template's facts |

A section a bid cannot have is not shown and is not written: no model call is spent on it.

## Signal 2: how strong each section is

After reading, each section the bid can have gets a strength:

- **Strong**: enough of its rows are filled from checked facts. Shown as today.
- **Weak**: too few rows filled, or rows filled only from unchecked facts. **Hidden.**
- **Empty**: no facts reach it. **Hidden**, and not written.

The score comes from what the section writer already gives us: which rows it filled, which it said were not stated, and
which rows passed the figure check. No new model call.

Example: an RFP says "proposals will be evaluated on quality and price" and nothing more. Scoring criteria gets 1 of 5
rows (Method) with a vague answer and no weights. It is weak, so it is hidden.

**Where the line sits** has to be measured, not guessed: score every section of the eval bids, look at where the
sections a person would call useless fall, and set the line there. Open question 1.

### Core sections are held to the same rule

Buyer information, Submission, Go/no-go gates, Scoring, Contract, Requirements, Key dates and Clarifications can all be
hidden when weak. Two exceptions are worth discussing (open question 2): Submission and Key dates. A bid with no
deadline found is more likely a reading failure than an RFP without one.

## A hidden gap is not lost

Hiding a section also hides the fact that it is missing. For a bid manager, "this RFP gives no scoring method" is a
finding in itself: a risk, and a question to put to the buyer. So:

- **A hidden core section adds one line to Clarifications.** Example: "No scoring method stated: 2 facts mention
  evaluation (#41, #77). Ask the buyer how proposals are scored." The line cites the facts that did reach the section, so it
  passes the figure check like any other row.
- The reader can still open a hidden section from the layout menu, as they can today with one they hid themselves.
  It shows the rows it has, marked as weak.

Sections that exist only because of a document type (Competitors and next steps, for example) add no such line. Their
absence just means the document was not uploaded.

## When the facts change

A section's strength is worked out again whenever its facts change: after a new document is read, after the chat adds or
edits facts, after a conflict is decided. A hidden section that becomes strong shows up again and is written then.

Today only sections that already have rows are rewritten in the background. A hidden section has no rows, so the
rewrite rule has to become "sections the bid can have whose facts changed", not "sections with rows".

The reader's own choice wins: a section the reader hid stays hidden, and one they opened stays open, whatever its strength.

## Sub-labels (later)

Some sections hold many different topics under one label:

- **Contract terms**: insurance and bonds, liability, payment, termination, TUPE, data protection.
- **Requirements**: scope, staffing and key personnel, security, social value, accessibility, reporting.
- **Scoring**: method, weights, price formula, stages, presentations.

A sub-label lets a topic become its own card when a bid is heavy on it. Example: "18 insurance and bond facts →
Insurance and bonds gets its own card." It also gives sharper strength scores, because each row's facts can be counted
without asking a model.

**Sub-labels are given in a separate step after labelling, not in the labelling vote.** The labelling vote is what we
measure against the person-checked label set. Adding codes to it would mean checking that set again, and any change in its
accuracy would block the feature. A separate step:

- runs once over one category's facts, like grouping does;
- picks from a fixed list per parent label, or "other";
- is measured on its own against a small hand-checked set, and can be dropped without touching anything else.

A sub-section shows when its sub-label has at least N facts (open question 3). Its parent section keeps the rest.

## What we would not do

- **Let the model invent sections per bid.** A reader could not tell a missing section from one that was never
  thought of, and the cards would change name from bid to bid.
- **Decide sections from intake answers alone.** Intake knows document types, not content. "Does this RFP have strong
  scoring?" can only be answered after reading.
- **Change the labelling vote** for sub-labels (see above).

## How it fits the widgets work

The widgets proposal says the model may *suggest* a widget a bid seems to need ("this bid has 40 insurance facts; add
Insurance and bonds?"). Sub-sections are that suggestion made automatic, for a fixed list of topics we wrote and checked.
Library widgets stay as the reader's own additions and follow the reader's profile, not these rules.

## Build plan

1. **Strength per section, and hide when weak.** Keep the not-stated count and checked count per section. Hide weak and
   empty sections. Add the Clarifications line for hidden core sections. Change the background rewrite rule. No new
   labels, no extra model cost, and a saving where empty sections are no longer written.
2. **Sections from document types.** What the buyer told us, Competitors and next steps, What changed (link card),
   Forms to complete.
3. **Sub-labels** under Contract, Requirements and Scoring, with their own check set and sub-section cards.

Each step is a separate decision for the Java port.

## Open questions

1. Where the weak line sits, measured on the eval bids.
2. Whether Submission and Key dates are ever hidden, or shown weak because "not found" probably means a reading failure.
3. How many facts a sub-label needs before it becomes its own card.
4. Whether What the buyer told us is its own card or new rows in Buyer information. A separate card keeps "the RFP says"
   apart from "the buyer said", which a bid writer cares about.

## Details

- Fixed sections and their rows: `summaries/sections.py`, words in `summaries/prompts/sections.md`.
- Not-stated items are dropped in `summaries/parse.py` (`NOT_STATED`, `_collect`); the strength count would be kept there.
- Background rewrite of sections with rows: `summaries/service.py`; fingerprint: `summaries/fingerprint.py`.
- Per-bid layout: `summaries/layout.py`, `web/src/lib/overviewLayout.ts`.
- Document types: `playbooks/*.md` (`codes:` line); COMPETITOR and ACTION are only in `deal-notes.md`.
- Changes page for addenda: DECISIONS 14.8, `docs/document-changes-plan.md`.
- Widgets: `docs/overview-widgets-proposal.md`, DECISIONS 14.12.
