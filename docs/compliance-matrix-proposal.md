# Compliance matrix: design

Fourth version, 2026-12-01, revised after an independent review of the third. Accepted on 2026-12-01 with the
recommended answers (last section). The earlier matrix code is set aside in `git stash` ("compliance matrix v3 code"),
not committed.

## What a bid manager builds

General practice (Shipley, APMP), from general knowledge:

1. **Shred the RFP**: every statement that binds the bidder becomes a row, in the buyer's words, with its RFP reference.
2. **Build the proposal outline** from the instructions: volumes, sections, page and word limits, the criteria scored
   in each.
3. **Map** each row to where it is answered: one or more sections, the whole proposal, the forms package, or nowhere
   (acknowledge only).
4. **Track** a compliance answer (comply, partial, exception, roadmap), a writer and a status, then check before
   submission. Fill in the buyer's own compliance form if one is supplied.

The value is completeness with traceability. A matrix the team cannot trust to be complete is worse than none.

## What went wrong in the earlier versions

| Version | Idea | Why it fails |
| --- | --- | --- |
| 1 | A list of R, G and X facts | No outline and no mapping, so it is not a matrix |
| 2 | Outline read from facts; a model assigns every row | The outline is mostly in headings, list items and table rows, which are rarely facts. Every row would be guessed where the RFP had already said |
| 3 | Outline from units; four placement levels; rows from fact categories | Rows were the weakest part, and nothing measured them. Placement spans had end points that code cannot check. Decisions were keyed on IDs that change |

## What the three RFPs show

Read unit by unit. Caldera's data is on `main`; Ulster's and Durham's are in the rewrite worktree, `runs-live/`.

**Where each RFP prescribes the outline**

| RFP | How the outline is given |
| --- | --- |
| Caldera | A table in 5.3, one row per section. The Cover Letter is also defined in 5.5. Limits are given in words, as "not counted", and as a combined 20 pages |
| Ulster | Headings SECTION I to V. SECTION IV has no heading of its own: it is glued into the sentence p9.10, so the stored section of p9.10 to p9.14 wrongly says SECTION III |
| Durham | A numbered list in 3.17. The Executive Summary is only in its lead-in sentence. A list in 3.15 disagrees with it on attachment letters |

**Candidate rows (buyer facts S, R, G, X, E)**

| RFP | Rows | What is wrong with them |
| --- | --- | --- |
| Caldera | 166 | The go-live commitment (p5.5) is labelled D, so it drops out. Scoring-scale table rows (7.3) are not requirements |
| Ulster | 260 | 65 are fragments of return forms (p35+, "E-MAIL: ____"), where a bid manager wants about one row per form. 40 R facts sit inside contract articles, and 29 C facts sit outside them |
| Durham | 243 | Context sentences ("Testing … will be critical"). Durham's 3.17 asks for the functional requirements in Excel templates that are not in the bid |

**How much of each RFP the RFP itself places**

The independent review drew the spans by hand. These are estimates:

| RFP | Rows the RFP itself places | Share | What is left |
| --- | --- | --- | --- |
| Caldera | 54 | 33% | The 35 form rows, where the buyer asks the bidder to pick the section, and about 60 rows that span the whole proposal |
| Ulster | 103 | 40% | 63 of these are form fragments. 23 qualification rows have no stated home |
| Durham | 140 | 58% | Almost all land on three Excel-template items |

No fact in the three bids has `replaced_by` set, so nothing stored tests how an addendum changes a row.

## The lesson

The unit of work is the **RFP block** (a numbered section, a form, a contract article, an evaluation table), not the
sentence and not the fact. A bid manager reasons in blocks:

- "Section 2.0 Scope of Work is answered in our Section III."
- "The return forms go in the forms package."
- "The contract articles are acknowledged, with exceptions in Section 7."

Ulster has about 20 to 45 blocks per RFP and 260 candidate facts; the other two are similar. A person can check 40
block decisions, but not 260 row decisions.

## Design

### 1. Blocks: cut the RFP into its parts

- One model call, BLOCKS, over the tagged units of a buyer document. It answers one line per block, giving the unit
  where the block **starts**. A block ends where the next one starts, so there are no end points to check.
- Code checks that each start unit exists and is in order, and that the block's label is in the start unit's text. This
  catches the glued "SECTIONIV" and Durham's headings "4." that were labelled "-".
- Each block gets the buyer's own label ("2.0 Scope of Work", "SECTION III", "Attachment A"). The label is the block's
  identity, so it survives a re-read and a reissue. A model-made ID would not.
- Each block gets a **kind**:

  | Kind | What its facts become |
  | --- | --- |
  | instructions | Rows, and they define the outline |
  | scope or requirements | Rows |
  | evaluation | Criteria and points on proposal sections; scoring scales are not rows |
  | buyer form | One row per form row, keyed by the form's IDs (M-1, R-07) |
  | return form | **One row per form**; its fill-in fields are details, not rows |
  | contract | One "acknowledge, or list exceptions" row, with the risky terms listed under it |
  | schedule | Dates; a date that commits the bidder (go-live) becomes a row |
  | background | No rows |

- This fixes what was wrong with the rows: kind comes from where a fact is, not from its label, which flips about 1 in
  10. The form fragments collapse into one row per form, contract terms are judged by the article they sit in, and the
  go-live date in a scope block is a row.

### 2. Rows

- A row is a buyer fact in a block that yields rows (with `also`, and without the post-award filter unless the team
  turns it on), or a form row. It shows the buyer's words and the RFP reference (block label, page).
- The team can mark a row **not a requirement**, merge two rows as the **same**, or **add** a row the shred missed.
  Each is a ledger entry: logged and undoable.
- **Identity**: a row is keyed by (document lineage, block label, form ID or the source text). Document lineage follows
  `previous` through reissues. A decision that cannot be re-attached after a re-read is listed as lost, never dropped
  silently.

### 3. The outline

- The same BLOCKS call names the proposal's parts. Each part cites the unit that names it, and code checks its title and
  limit there. A limit that cannot be checked is dropped from the part; the part itself is kept.
- Each part has its own limits (pages, words, not counted), any combined limit, and the criteria and points that score it.
- The parts are keyed by the buyer's labels (Tab 1, Section 3).
- If the buyer prescribes no outline, the team writes one, or starts from the evaluation criteria with one click.

### 4. The crosswalk: where each block is answered

- Each block that yields rows gets a **target**: one or more proposal parts, the **whole proposal**, the **forms
  package**, or **acknowledge only**.
- The target is proposed together with **the unit that says so**, when the RFP says so (Ulster p9.1 for the Scope of
  Work; Caldera's "Evaluated under" column). Without such a unit it is marked as a suggestion.
- **Nothing is settled until a person confirms it.** Confirming is one click per block, not per row. A citation makes a
  proposal easy to check; it does not make it right. The traps found so far:
  - A Volume 3 instruction that says "Section 7 of Volume 1".
  - "Section 4" meaning the proposal's part in one place and the RFP's own section in another.
- Rows take their block's target. The team can override any row.
- Rows of the buyer's form, and rows the block does not settle, get a per-row suggestion from a second call. This is
  the only per-row judgement, and it is still confirmed by a person.

### 5. Responses and export

- Each row has a compliance answer: comply, partial, exception or roadmap, or the choices of the buyer's form. It also
  has an owner and a comment.
- The Excel export columns: Ref, RFP reference, Requirement (the buyer's words), Kind, Target, Confirmed, Response,
  Owner, Comment, Source. An export meant for the buyer leaves out internal citations, owners and comments.
- Writing into the buyer's own form comes after its prerequisites.

### 6. When documents change

- An addendum's new or changed facts are placed by their block, and marked "new" or "changed, check".
- A reissue's blocks match the old ones by label, so their decisions carry over.
- None of this has a stored test case yet (no `replaced_by` anywhere). A bid with an addendum is needed before it can
  be trusted.

## Prerequisites

These change unit IDs, so they come first and the reference set is built after them. Studied on 2026-12-01 against
Caldera's stored reading.

### 1. Sheet header (done, not committed)

- **Found.** The first non-empty row was the header. Every sheet of Caldera's workbook starts with a title, so:
  - the title was never a unit;
  - the real column header became a data row;
  - every form row was labelled with the title, not the column names. Stored M-1 reads "Attachment A. Requirements
    Compliance Matrix: M-1 | Column 2: Hosting | …", so the model never saw "Req ID", "Priority" or "Related challenge".
- **A plain "two values or more" rule is also wrong.** A fill-in line above the table ("Annual increase cap (%): |
  Enter as a percentage") has two values.
- **Fixed** (`read/sheet.py`). The header is the first row with two values or more that fills at least three quarters of
  the widest row. Rows above it are sentences. M-1 now reads "Req ID: M-1 | Category: Hosting | Requirement: … |
  Priority: Mandatory". Tested with a generic form; `docs/DECISIONS.md` item 11 updated.

### 2. A reference to another buyer document reported as missing (done)

- **Found.**
  - Caldera's bid has 25 Q facts from the workbook: 21 say "refers to "C-4", which is not in the document", and four
    name "Volume 1", "RFP Section 1.4" or "Section 2.1".
  - All but "Volume 1" are headings of the main RFP (document 2). "Volume 1" is the bidder's own volume.
- **Why.**
  - XREF checks each document alone.
  - A reference with no target is held for the bid stage only on a document whose playbook role is not "base"
    (before this fix): an addendum.
  - The workbook is a second base document, the RFP's own attachments, so nothing holds its references.
- **Fixed** (`bid/process.py`, `bid/relate.py`; `docs/DECISIONS.md` section on change documents, item 12):
  - A section reference with no target is held on every buyer document issued after another, not only on addenda.
    This is decided by the manifest, so a reference held before its target is read is settled when RELATE runs again.
  - Code settles a held reference, with no model, when an earlier buyer document has a heading, list item or table row
    that starts with the reference's identifier ("C-4", "1.4", "Section L"). What code cannot settle goes to RELATE as
    before, then becomes a Q fact.
  - Checked offline on Caldera's stored data: 23 of the 24 settle on the right heading (C-1 to C-5, 1.4, 2.1).
    "Volume 1" stays a Q fact, which is the cautious result.
  - Stored readings are not changed. The fix applies when a document is read again.
  - Tests: the matching rule, and a two-document bid with no model.

### 3. The playbook of a buyer form

- **Found.** The model proposed `fill-in-template` for Caldera's workbook. `rfp` was confirmed at intake, so the workbook
  ran XREF (which caused prerequisite 2) and none of the form reading.
- **Not a code fix.** The proposal was right. What remains:
  - `fill-in-template` has no G or X code, while the form's M-1 to M-5 are pass-or-fail gates. In the matrix, a buyer
    form's rows take their kind from the block, so this matters less there than in the facts.
  - Re-read the workbook with `fill-in-template` after 1 and 2. That is one document, about 11 model calls (80k tokens
    in, 17k out last time), and it **needs your OK**.
  - Compare its rows with the reference set (step 2 of the build), not by eye.

- **Re-read on 2026-12-01** in a copy of the bid, `caldera-2`, so `caldera` is unchanged. 14 model calls (9 to
  read, 5 RELATE), about 115k tokens in and 16k out.
  - The workbook's Q facts: 25 → 0. This is because `fill-in-template` runs no XREF, so fix 2 was not exercised here.
  - M-1 to M-5 are all R, flagged mandatory, including the go-live commitment (M-5). It had dropped out as D.
  - The form rows carry their column names: "Req ID: M-1 | Category: Hosting | Requirement: … | Priority: Mandatory".
  - The price lines are labelled C (24 facts such as "Provide a unit price for 18 full user licenses"). The playbook
    says a row to fill in is S or R. Note it for the prompt, as a principle; it matters less for the matrix, where the
    price form is one row.
  - The deal notes' 10 links into the workbook were made against the old unit IDs, and 8 pointed at another row or at
    nothing. RELATE was run again for the notes (3 calls). Their links now land on the right rows (SOC 2 on M-2 and
    R-26, the references note on R-27).
  - One RELATE batch of the workbook kept failing, even after a retry (2 calls), leaving 14 units unanswered. The cause
    was in our parser, not the model. The prompt says "write the kind and no target"; the model wrote the words "no
    target", which the parser read as a target ID and dropped the line. Fixed in `bid/relate.py`: a field that names
    no target ID is no target. A field naming an ID that was not a candidate is still dropped.

## Measurement, before any prompt is trusted

**The reference.** For each RFP, a person writes:

- the requirements as a bid manager would list them, with the units each comes from (not taken from our facts, so a
  requirement that never became a fact is still counted);
- the blocks, with their labels, kinds and targets;
- the outline.

**The scores.**

| What | How it is reported |
| --- | --- |
| Requirement recall | Reference requirements that have a row. Every miss listed |
| Row precision and granularity | Rows a bid manager would keep; rows per reference requirement |
| Blocks | Starts found; kind right; target right, with the citing unit |
| Outline | Parts found; limits right |
| Stability | Blocks and targets across two runs |

**Sets.** Caldera, Ulster and Durham are the design set. At least one **hold-out RFP** is needed before results are
believed: a federal one with Section L and M, and one with an addendum. With 50 to 250 rows per RFP, report counts
and list every error, not percentages that cannot tell 95% from 98%.

## Decisions, second round (2026-12-01)

Answered by the user before the build of steps 3 to 6.

1. **The matrix is buyer-facing.** It lists what the proposal must answer and where: the requirement in the buyer's
   words, its RFP reference, the proposal part that answers it, and the compliance answer. Delivery rules (due time,
   portal, file names), actions before the due date (intent to bid, questions) and conduct rules (contact,
   confidentiality) are not rows; no part of the proposal answers them. Dates stay on the Overview. The export has no
   owners and no internal citations. This replaces "an export meant for the buyer" as one of two versions: it is the
   only one.
2. **Targets** are outline parts, the whole of Volume 1, and the whole proposal. There is no "acknowledge only" and no
   "forms package" beyond the forms the outline names. A block whose rows no part answers yields no rows.
3. **Grain**: one row per binding sentence and one per enumerated item, repeats merged.
4. **Desired outcomes** that a criterion scores are rows, even in a block that otherwise yields none.
5. **A buyer form's rows** go to the form's part, and to a Volume 1 part by topic (a judgement, confirmed by a person).
6. **An out-of-scope form row** is answered in the form and explained in the exceptions part.
7. **Contract**: two rows, accept the general terms or list exceptions, and contract on the named agreement.
8. **Build all of steps 3 to 6 now**, model runs only on request and with the user's OK, each step committed when its
   tests pass.

The reference (`evals/matrix/caldera.json`) follows these: 94 rows in the matrix and 13 kept under `outside`.

## Built (2026-12-01)

Steps 3 to 6 are built: `src/fact_extractor/matrix/`, `api/matrix.py`, the Matrix page (`web/src/matrix/`), the scorer
(`eval/matrix_score.py`, `evals/matrix/score.py`). No model has run on a real bid yet.

- **BLOCKS** (one call a buyer document), **CROSSWALK** (one call a bid) and **PLACE** (batches of 60 rows) ask the
  model only from the page, after a dialog with the number of calls. Answers are kept in `answers/matrix.json` with
  what they were asked about; a re-read document is asked again, nothing else is.
- **Where a row is answered** is one function, `service.place_of`, first match wins: the team placed the row; a person
  placed its block (nowhere: all its rows are out; elsewhere: every row but a form row follows); the row was read from
  the unit that names a part (that part, cited); a form row: the form's place, the places of the blocks that restate
  it, and PLACE's suggestion; a requirement in a background block: PLACE's suggestion (`none` is outside); its block's
  place. A place that is no longer a part of the outline is dropped, and a team decision naming one is listed as lost.
- **Drafting again** replaces each step's answer only when the step succeeds; a failed call keeps the last draft.
- **PLACE asks only about** the buyer form's rows and requirements in background blocks. Asking also about rows of a
  block placed broadly was tried and removed (2026-12-02): 65 of 105 answers for one place more, and every such row
  became a per-row confirmation.
- **"Cited"** means the model pointed to a unit of the instructions or evaluation text it was shown. Whether that unit
  says so is for the person who confirms the block.
- **Team decisions** are `matrix` ledger entries (place a block or a row, exclude, include, answer), undone on the
  Changes page. One whose block or row is gone is listed. Merging two rows and adding a row were built and removed
  (2026-12-02): nothing used them.

**The ceiling** (`evals/matrix/oracle.py`, which writes the answers from the reference directly): on Caldera, 93 of 94
requirements in the matrix, 83 of 93 places right (29 places beyond the reference's), 39 of 39 blocks and 13 of 13
parts (2026-12-02). The scorer counts places beyond the reference's apart from "right", since a row put everywhere
would otherwise score right. What is
left is the code's, not the model's:

| Gap | Why |
| --- | --- |
| CAL-009, the 90-day parallel run (2.2) | Its fact is C in a background block; only R, G and X there become rows |
| CAL-002 (1.2 Purpose) | A background row with no place: the oracle cannot place a row that is not a form row |
| T-1 to T-4 of the price form | A return form is one row; its accept-or-comment terms are not told apart from its price lines |
| Contract: one row, not the two the user chose | The row covers the whole block (CAL-075 and CAL-076); "contract on Attachment D" is not a row of its own |
| 13 rows that match nothing | Lead-ins ("must meet the following"), limit rules (p8.12, p8.13), workbook fill-in notes |

**The first model run** (`caldera-2`, 2026-12-01, with the user's OK): 5 calls, 22.6k tokens in, 5.5k out, 34 seconds,
about half a US cent. 93 of 94 requirements in the matrix; 77 of 93 places right; 38 of 39 blocks (6 of another kind);
13 of 13 parts, with the criteria and points that score each. What differs:

- Places: M-1 to M-5 are not also placed in the cover letter (Tab 1); R-30 goes to Section 2, not Section 7 as the
  user decided (PLACE does not see that 4.1 puts it out of scope); the certification rules go to Section 4, not the
  whole proposal (arguably better).
- Kinds: 8. General Terms read as rules, 5.5 Cover Letter as a return form, the workbook's instructions as background.
- Two Volume 3 parts were both labelled "-", so one was dropped; fixed (named by title) for the next run.

Scored again on 2026-12-02 after two reviews, with no new model call: 93 of 94 found; 80 of 93 places right; 57 places
beyond the reference's on 32 requirements. Most of those are the model placing the challenges in the Executive Summary
too (5.3 asks for it; the reference lists only Section 2), and requirements matched by more than one row, whose places
are added together.

**In the chat** (2026-12-02): `get_matrix` reads the rows (by place, by words, or the rows no person confirmed,
outside, unplaced or excluded), and `place_matrix_rows`, `answer_matrix_rows` and `exclude_matrix_rows` make the
team's decisions (`chat/tools_matrix.py`). Places are named by the codes the drafting steps use (P1, W1, ALL, NONE).
The page and the chat go through one check, `matrix/decide.py`: a call with one wrong row or place writes nothing.
A plan lists every row it changes (`{op: matrix, id: row ID}`), only those can change while it runs, and a plan that
changes more than one row waits for a yes. Drafting is not a chat tool: it asks the model, and runs from the page's
button. Measured on 2026-12-02 with `fact-extractor eval chat evals/chat/durham.yaml --repeat 3` (Durham, which has no
matrix drafted, on a copy of the full three-document bid): 89 of 102 passed against 85 of 102 for the commit before
(919ec07), $0.40 against $0.45. The chat read the matrix in one case only (which mandatory requirements are at risk),
got "not drafted" and still passed. ambiguous-user-count fell from 3 of 3 to 1 of 3 with no matrix tool called: the
chat set one user count without asking; at three runs a case that may be noise.

The matrix cases are `evals/chat/caldera-matrix.yaml` (on `caldera-2`): two that only read, two that place, two that
answer, one that excludes, one where two rows fit and the agent must ask, and one where the answer must go in the matrix
and not in a fact. A case names a row by the buyer's ID or a piece of its text, and says how it must end
(`eval/chat_matrix.py`); every case, the Durham ones included, fails when a row changes that it does not name.

First run of the matrix cases (2026-12-02, three times each, $0.09): 22 of 27. Both read cases, the exception with
its comment, the exclusion and the answer that is not a fact passed every time. Four failures were the search: a query
with several IDs ("M-1 M-2 M-3 M-4 M-5") matched no row, since a row had to hold every word, and "tracking" did not
match "Track". The query now names rows by the buyer's IDs when it holds any, and otherwise by word stems. The fifth:
"the SharePoint requirement" fits R-03 and R-22, and the chat changed R-03 without asking; rule 15 now says to ask when
more than one row fits.

Second run (2026-12-02, $0.08): 21 of 27. The search fix worked (M-1 to M-5: 3 of 3, from 1 of 3). Left:
- matrix-move, 1 of 3: twice the chat kept Section 2 although the customer said "not in Section 2"; it read
  place_matrix_rows as adding places. The tool description does not say the places replace the row's own.
- matrix-confirm, 2 of 3: once, after the customer approved the plan, the chat said the four rows were confirmed and
  never called place_matrix_rows. A reply that claims a change no tool made.
- matrix-ambiguous-sharepoint, 0 of 3: the chat chose R-22 (SharePoint sync) every time without asking, though the
  new rule says to ask. R-22 is arguably the natural reading, so the case may not be ambiguous enough to test asking.

Fixed after the second run, not run yet: the place_matrix_rows description says the places replace the row's own; the
SharePoint case is replaced by one where two rows fit equally (5.4 asks for at least one energy-sector reference, R-27
for at least two). The reply that claimed a change no tool made is a gap of the chat as a whole, left for its own
change.

Third run (2026-12-02, at 23072fe, $0.08): 25 of 27. matrix-move 3 of 3 (from 1 of 3); the new ambiguous case 2 of 3
(once the chat chose R-27 without asking). matrix-confirm 2 of 3: once the plan listed only T-1 and T-2 among its
changes and put the other two row IDs in its findings, so the guard refused the four-row call; the chat then said
plainly that nothing was confirmed and asked again. No change was claimed that was not made. A plan's steps may name
at most a few fact IDs, and the model seems to apply that limit to the changes list as well.

## Build order

1. The prerequisites.
2. The reference sets and a scorer that makes no model call. Caldera drafted on 2026-12-01 (`evals/matrix/caldera.json`, readable as `caldera.md`): 107
   requirements, 39 blocks, 13 outline parts, 3 conflicts; waiting for the user's check. The scorer waits for BLOCKS output.
3. BLOCKS: blocks, kinds and outline. Then rows from blocks, curation and identity. Score rows first.
4. The crosswalk, with block confirmation. Score it.
5. Per-row suggestions for the buyer's form and leftovers. Score them.
6. Responses and the Excel export.

## The code built so far

| Code | What happens to it |
| --- | --- |
| Row selection by category (`ledger/matrix.py`) | Replaced by rows from blocks |
| OUTLINE over facts (`matrix/outline.py`) | Replaced by BLOCKS over units |
| ASSIGN for every row (`matrix/assign.py`) | Kept in form, reduced to step 5 |
| Ledger entries for outline and assignment, and their undo; the page frame; the API shape | Kept, adapted |

Recommended: revert the uncommitted matrix code now, keep this document, and build from step 1.

## Decisions (accepted 2026-12-01)

1. **Where the matrix lives.** The app produces the draft and the team confirms it here. Owners and status move to Excel.
   Keeping the whole lifecycle in the app can come later.
2. **Contract terms.** Judged by the article they sit in: one "acknowledge, or list exceptions" row, with the risky
   terms under it.
3. **When the model is asked.** On request from the page, until the scores are known.
4. **The reference sets.** Drafted for Caldera, Ulster and Durham from the documents themselves, not from our facts,
   and checked by the user.
5. **A hold-out RFP.** Still needed: a federal RFP with Section L and M, and one with an addendum.
6. **The earlier code.** Set aside in `git stash`, not committed. Building starts at step 1.

### The second model run (2026-12-02)

`caldera-2` drafted again from scratch with the revised prompts, with the user's OK: 4 calls, 20.4k tokens in, 4.1k out,
26 seconds, $0.004. Scored with the code at the end of that day:

| | First run | Second run |
| --- | --- | --- |
| Requirements in the matrix | 93 of 94 | 93 of 94 |
| Blocks found | 38 of 39 | 39 of 39 (the confidentiality notice) |
| Kinds that differ from the reference | 6 | 3 (General Terms is contract, 5.5 is instructions) |
| Places right | 80 of 93 | 76 of 93 |
| Places beyond the reference's | 57 | 57 |
| Outline parts | 13 of 13 | 12 of 13 (Volume 3's forms are named one by one, not as one part) |

- R-30 now goes to Section 7 (the out-of-scope sentence reaches PLACE), and M-1 to M-5 to the cover letter.
- Two code fixes came out of this run, with no further model call. The RFP and the workbook both named Attachments A
  and B, worded differently, so each was two parts and every form row got both; a later document's part now joins the
  earlier one with the same volume and identifier. The model placed 5.1 on every part one by one; every part of a
  volume is now that volume, and every volume the whole proposal.
- That second fix explains the fall from 80 or 81 to 76: five places counted as right only because they covered every
  part (T-1 to T-4 on both Volume 2 parts; CAL-030 on all of them). They now read "All of Volume 2" and "Whole
  proposal", and the scorer marks them wrong.
