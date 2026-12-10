# Overview sections chosen by the bid: proposal

First version, 2026-12-04; must-know checklist added 2026-12-05; revised the same day after an independent review (see
"What the review changed"). Not accepted yet; nothing built.

> **Status 2026-12-08:** the assistant now lays out a new bid's first Overview: cards kept or left off by a code-decided "usable" status, cards by document type, role order, "Why these cards" (DECISIONS 10.11, 10.12). Still not built: the must-know checklist, the closed stated field, the buyer type, the standard-key cross look and the "Not found in what was read" line.

## The idea

Today every bid's Overview shows the same eight sections, in the same order, whatever the bid holds (DECISIONS 10.1:
"the same shape for every RFP"; since 2026-12-08 a new bid's first layout is the exception, DECISIONS 10.11). An RFP with no real scoring method still gets a Scoring criteria card, filled with
"not stated". Deal notes give us competitors and actions for our team, but no section shows them.

The proposal: **what was put into the bid decides which sections the Overview shows, and each card says what a bid
manager needed from it but did not find.** Three things decide it:

1. **The documents uploaded at intake.** Known before any token is spent. This decides whether a section can exist at all.
2. **The buyer type, confirmed at intake** (public or private). This decides which questions a section must answer.
3. **What each section's must-know questions found once the bid is read.** This decides what each card lists as not
   found, and whether a card with nothing usable is hidden.

This reverses DECISIONS 10.1 on purpose, and it changes behaviour the Java port copies (DECISIONS 14.12: a bid with no
widget shows and stores exactly what it did). It lands only as a recorded decision, with the port told, one build step at
a time.

## What already exists

- **Document types from intake:** RFP, reissued RFP, change addendum, Q&A addendum, call transcript, deal notes and
  fill-in template. Every document's type is confirmed before reading.
- **Labels that no section shows:** competitor intelligence and actions for our team, both only from deal notes.
- **Standard keys** every bid has (DECISIONS 8): proposal due, questions due, contract start and term, bid validity,
  page limit, price weight, payment terms, termination notice, bid and performance bonds, insurance limits, buyer contact
  and more. A value stated under one of them is found by the key alone, wherever it was labelled.
- **A per-row "not stated":** the section writer says when a row has nothing behind it. Today that is free text, read
  only when an item ends in "not stated"; nothing of it is kept.
- **The figure check:** each row is marked checked or not; an unchecked row shows its facts as "Not verified".
- **A Changes page** that already lists what an addendum changed (DECISIONS 14.8).
- **Per-bid layout:** order, width and hidden, set by the reader. A card in no saved column is put back at the foot,
  so a card is never hidden without the reader choosing.

## Signal 1: the documents in the bid

| If the bid has | It gains | Built from |
| --- | --- | --- |
| Only an RFP (and its addenda) | The core sections, nothing extra | As today |
| A call transcript or deal notes | **What the buyer told us**: priorities, who decides, budget, as said in the call or notes | PRIORITY, DECIDER, BUDGET facts from those documents |
| Deal notes | **Competitors and next steps** | COMPETITOR and ACTION facts |
| A change addendum or reissued RFP | **What changed**: a short card with a count and a link to the Changes page, not a second summary | The Changes page's data |
| A fill-in template | **Forms to complete**: each form and what it asks for | The template's facts |

A section a bid cannot have is not shown. These cards are not judged against a checklist: they show when they have
facts.

## Signal 2: the buyer type

Public tenders and private RFPs differ in what they state. UK and EU public tenders must publish weighted criteria; US
federal RFPs may give only an order of importance; private RFPs often state no scoring at all and leave liability to a
draft contract that is not uploaded. One checklist for all of them would call most private RFPs weak.

So intake asks one more thing, once per bid: **public or private buyer**. The model proposes it from the first document,
like the document type, and the reader confirms it. It picks which questions are musts (below). Nothing else depends on
it.

## Signal 3: what a bid manager needs from each section

Every core section gets a fixed list of questions, written once by us from the bid manager's chair and checked against
what the bid writer reads the section for:

- **Must know**: without the answer the bid manager cannot decide go/no-go or plan the response, and an RFP of that
  buyer type normally states it.
- **Useful**: it helps, but RFPs often leave it out. A useful question is never listed as not found.

### The checklist

Each question is one row, so its status can be read from the row alone (a row such as "format and page limits" with
only a format would otherwise read as answered).

| Section | Must know (public) | Must know (private) | Useful |
| --- | --- | --- | --- |
| Buyer information | Who is buying; what they are buying; scale of the work; who to contact | Same | Why they are buying; what they use today; the incumbent; budget |
| Submission | Proposal deadline (date and time); how and where to submit; page or format limits; required response structure; when questions close | Proposal deadline; how and where to submit | Required forms by name; bid validity period |
| Go/no-go gates | Who may bid; what gets a bid rejected | None | Experience required; lots and partial bids; consortium and subcontracting rules; bid bond; minimum turnover or insurance |
| Scoring | How the winner is chosen; the criteria; their weights | None | How price is weighed; price formula; stages; minimum scores; who evaluates |
| Contract terms | Length (a duration or an end date) | None | Renewals; liability and indemnity; insurance levels; payment terms; termination; contract value |
| Requirements | Scope of work; mandatory requirements | Scope of work | Deliverables or service levels; technical requirements; staffing and key people |
| Key dates | Proposal deadline; question deadline | Proposal deadline | Contract start (a date or "on award"); award date; site visits; presentations |

Notes:

- "The criteria" and "their weights" are separate. An RFP that lists six described criteria with no weights answers the
  first: the card shows them, because that list is the bid writer's response structure, and lists only the weights as
  not found.
- A question asked by two sections (the proposal deadline is in Submission and Key dates) is one question with one
  status, shown on both cards and listed once.
- Clarifications is never judged: an empty list there is good news.

The list is ours and fixed; a team cannot edit it in the first version. The questions become the sections' rows, so the
wording needs the user's approval as prompt wording.

### The status of a must

Each must ends in one of three statuses, decided by code:

- **Stated**: the row cites at least one fact, passes the figure check, and passes its own check where it has one:
  - weights: a percentage or points next to a criterion, not any number ("5 criteria" is not a weight);
  - a deadline: a date and a time;
  - length: a duration or an end date.
- **Unverified**: the row cites facts but fails a check. Never treated as missing: the facts are there and are shown as
  "Not verified", as today.
- **Not found**: the section writer answered the row as not stated, **and** nothing else in the bid answers it: no
  value under the matching standard key, wherever it was labelled. A key holding "to be confirmed" counts as stated, and
  is listed as "not yet set" rather than not found.

The section writer answers each row with a closed field, `stated` or `not stated`, beside its text. Free text such as
"No weights are given" can no longer read as an answer.

The cross-bid look is what keeps a labelling miss from becoming a false gap. Labels differ on about one unit in ten,
with contract/requirements and requirements/submission the common swaps (DECISIONS 2.6). Without the look, an insurance
clause filed under gates would leave Contract "not found", and the bid manager would ask the buyer something the RFP
already answers. Where a must has no standard key, a not-found claim rests on the section writer and its section's facts
alone; that is said in the wording ("in what was read") and measured (below).

Example (public buyer): an RFP says "proposals will be evaluated on quality and price" and nothing more. "How the winner
is chosen" is stated; "the criteria" and "their weights" are not found. The Scoring card shows the method and lists
"Not found in what was read: the criteria, their weights".

### When a card is hidden

**A core card is hidden only when none of its rows is stated or unverified**: there is nothing on it a reader could use.
There is no cutoff share of musts, so there is nothing to tune and no card sits near a line where one rewrite shows it and
the next hides it.

**Go/no-go gates, Submission and Key dates are never hidden.** Missing a gate is the costliest miss (DECISIONS 2.5), and
a bid with no deadline found is more likely a reading failure than an RFP without one. When they are empty they show
their musts as not found.

Example: a private RFP with no scoring facts. Scoring is hidden. It has no musts for a private buyer, so nothing is
listed as not found either.

## What the reader sees of the gaps

- **On each card:** one line under its rows, "Not found in what was read: …", naming the card's not-found musts, and
  "Not yet set: …" for the to-be-confirmed ones.
- **One list for the bid,** "Not found in what was read", built by code at view time: one line per must, each once, in
  section order, musts of the shown cards and the hidden ones alike. It shows the first five and "and N more". It is its
  own card beside Clarifications, not lines inside it: Clarifications is written by the model from contradictions and
  unclear facts, and a code-built gap that cites no fact cannot pass the figure check. The wording is fixed ("No
  weighting stated for the scoring criteria"), never model text, so it needs no check.
- A hidden card can still be opened from the layout menu, showing the rows it has.

Sections that exist only because of a document type add no gaps: their absence just means the document was not uploaded.

## When the facts change

Nothing in the background rewrite changes. A section with no facts is not written and costs nothing today, and a section
whose facts change is already rewritten; a card hidden for having nothing usable comes back when a rewrite gives it a
stated or unverified row.

Statuses are worked out in code each time the Overview is read, from the stored rows and the current keyed values, so a
value set in the chat or a conflict decided changes the gaps at once, before any rewrite.

**The reader's choice wins, and is stored as a choice.** Today the layout has one hidden list, and a card in no column is
put back. That cannot tell "the reader opened this card" from "it was never hidden". The layout gains an explicit
"keep shown" list; strength itself is never stored in the layout, which stays a view preference (DECISIONS 14.11):

- a card the reader hid stays hidden, whatever its rows;
- a card the reader chose to keep shown stays shown, whatever its rows;
- every other card follows the rule above.

The chat keeps reading and citing every section, hidden or not: hiding is a view of the Overview, not of the bid.

## Bids already read

Stored rows are never rewritten by a prompt change (DECISIONS 3.11). A bid whose sections were written before the new
rows have no closed status per question. Such a bid shows its Overview exactly as today, with no gaps and nothing hidden,
until its sections are rewritten for another reason. There is no automatic paid re-run.

## Measuring it

There is no cutoff to set, so the measurement checks the statuses themselves:

- A person goes through each eval RFP and marks, per must, whether the RFP states it.
- For each must, count **false not-found** (the RFP states it, the app says not found: the costly one, since it sends
  the bid manager to ask the buyer for nothing) and **false stated** (the app says stated, the RFP does not).
- The eval set today is two US public RFPs, both used to build the prompts. Add at least one private RFP and one UK or EU
  public tender that no prompt was written from, before step 1 is accepted.
- One run per side; a single run is noisy, and a must that flips once is reported as such, not re-run until it settles.

## Sub-labels: deferred

Some sections hold many topics under one label (contract terms: insurance, liability, payment, termination; requirements:
staffing, security, social value). Topic cards for them ("this bid has 18 insurance facts: Insurance and bonds") are
deferred until step 1 proves itself, and when they come:

- **First use what exists:** the standard keys already mark insurance limits, bonds, payment terms and termination
  notice, and a widget's scope covers a topic by search.
- **A topic card is suggested, not added.** The widgets proposal says the model does not rearrange the Overview and the
  reader accepts a suggestion or not; topic cards follow that.
- Only if keys and widgets fall short, a sub-label step after labelling (never in the labelling vote, which is measured
  against the person-checked label set), with its own check set. It is a new model call per bid with its own noise, so it
  needs its own case.

## What we would not do

- **Let the model invent sections per bid.** A reader could not tell a missing section from one that was never
  thought of, and the cards would change name from bid to bid.
- **Decide sections from intake answers alone.** Intake knows document types and the buyer type, not content. "Does this
  RFP state its weights?" can only be answered after reading.
- **Hide a card at a share of musts.** It flickers between rewrites and hides real facts behind a label miss.
- **Put the gaps into the model-written Clarifications.** They are code facts about the bid, not the model's reading.

## What the review changed

An independent review (2026-12-05) of the first checklist version found that it was not ready to build. What changed:

- "Answered" read free text: a row saying "No weights are given" with a cited fact counted as answered. Now a closed
  stated / not stated field per row, and code decides the status.
- Rows held two musts each. Now one must per row.
- A weight check that took any number. Now a percentage or points next to a criterion.
- A cutoff share of musts, which flickers and had only four possible values to tune. Now: hide only a card with nothing
  usable, never Gates, Submission or Key dates.
- "Missing" was often a labelling miss. Now a not-found claim looks across the bid's keyed values first, and says "in what
  was read".
- A failed figure check counted as missing. Now it is "unverified", never a gap.
- One checklist was too strict for US and private RFPs, and Scoring would hide a list of criteria the writer needs. Now
  musts by buyer type, and criteria and weights apart. Lots, consortium rules, bid validity, bid bond and the incumbent
  were added as useful.
- Gaps as model-written Clarifications lines could not pass the figure check, came twice for the deadline, and could bury
  real contradictions. Now one code-built list, each must once.
- The layout could not tell "the reader opened it" from "never hidden". Now an explicit keep-shown list.
- Two claims were wrong: empty sections already cost nothing, and they are already rewritten when their facts change.
  Both removed.
- Old bids, the Java parity promise, the chat reading hidden sections and the thin eval set were not addressed. Now they
  are (above).
- Sub-labels: deferred behind the standard keys and widgets.

## Build plan

1. **Checklist, statuses and gaps.** Approve the row wording. One row per must, the closed stated field, the code checks
   (weights, deadline, length), the cross-bid look through standard keys. The not-found line on each card and the bid's
   not-found card. Buyer type at intake. Nothing hidden yet. Measure false not-found and false stated on the larger eval
   set.
2. **Hide cards with nothing usable**, with the keep-shown list in the layout.
3. **Sections from document types.** What the buyer told us, Competitors and next steps, What changed (link card),
   Forms to complete.
4. **Topic cards** (deferred; see Sub-labels).

Each step is a separate decision for the Java port. Step 1 changes every core section's rows, so the recorded answers and
prompt fixtures change with it.

## Open questions

1. Whether a must with no standard key and no cross-bid look (who may bid, scope of work) should be listed as not found
   at all, or only as "check".
2. Whether the buyer type needs a third value: US federal, whose weighting rules differ from UK and EU public tenders.
3. Whether What the buyer told us is its own card or new rows in Buyer information. A separate card keeps "the RFP says"
   apart from "the buyer said", which a bid writer cares about.
4. How many facts a topic needs before a topic card is suggested.

## Details

- Fixed sections and their rows: `summaries/sections.py`, words in `summaries/prompts/sections.md`; the row format and
  the "Row|not stated|" rule: `summaries/prompts/rows-system.md`.
- Not-stated items are dropped in `summaries/parse.py` (`NOT_STATED`, `_collect`); repeated rows are joined there.
- Figure values are bare numbers, dates and times (`text/normalize.py`); the unit checks for weights and durations are
  new.
- Standard keys: `extract/label.py` `STANDARD_KEYS`.
- A section with no facts makes no call: `summaries/service.py` `_answer`; stale sections rebuild: `notify_change`.
- Layout and its put-back rule: `summaries/layout.py` `_settled`.
- The chat reads sections in `chat/tools_read.py`.
- Document types: `playbooks/*.md` (`codes:` line); COMPETITOR and ACTION are only in `deal-notes.md`.
- Changes page for addenda: DECISIONS 14.8, `docs/archive/document-changes-plan.md`.
- Widgets: `docs/archive/overview-widgets-proposal.md`, DECISIONS 14.12.
