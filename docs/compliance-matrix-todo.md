# Compliance matrix: to-do

What is left after the first model run on `caldera-2` (2026-12-01). The scores and the reasons are in
`compliance-matrix-proposal.md` ("Built"). Score a change with no model:
`OPENAI_API_KEY= python evals/matrix/score.py runs caldera-2 evals/matrix/caldera.json`. Every model run needs the
user's OK.

## Places

- [x] **R-30 goes to Section 2, not Section 7.** PLACE now gets the buyer's out-of-scope sentences and is told to place
      a row that asks for something out of scope in the exceptions part. *Waits for a model run to check.*
- [x] **M-1 to M-5 are not also placed in the cover letter (Tab 1).** The repeat in 4.2 merged into the form row and
      lost 4.2's place. A form row now keeps the places of every block that restates it (places 76 to 80 on the
      stored draft).
- [x] **Rows of a block a person confirmed** follow the block. Per-row suggestions for broadly placed blocks were
      removed (review, 2026-12-02), so this is now the rule everywhere except form rows.

## Rows

- [ ] **CAL-009 is missed: the 90-day parallel run (2.2).** Its fact is C in a background block, where only R, G and X
      become rows. 2.2 also holds C and D facts that are only background ("will not renew"), so taking every C or D
      there would add noise. *Left open: it needs a better label, not a broader rule.*
- [x] **T-1 to T-4 of the price form are missed.** The BLOCKS prompt now says a table inside a form that the proposer
      answers row by row (accept, comment) is a buyer form block of its own. *Waits for a model run.*
- [x] **The contract is one row, not the two the user chose.** A document a contract block names that is not in the bid
      is a row of its own: "Contract on Attachment D, or redline it" (`rows.agreements`).
- [x] **14 rows match nothing.** A unit that ends in a colon (a lead-in, or a field label such as "Proposer name:") is
      not a row. 12 are left on the stored draft: limit rules and notes the team marks Not a requirement.

## Blocks

- [x] **Kinds.** The BLOCKS prompt now judges kind by what most of the block is for, not its heading; contract covers
      terms that bind the proposer whatever the heading; a part the proposer writes from a description is
      instructions; how to fill in a form is instructions. *Waits for a model run.*
- [x] **The confidentiality notice** is not cut as a block. The prompt now says a notice set apart is a block of its
      own. *Waits for a model run.*
- [ ] **Two Volume 3 parts labelled "-"**: fixed in the parser (3d4ad8a); check it on the next draft.

## Measurement

- [ ] **The user checks the Caldera reference row by row** (`evals/matrix/caldera.md`); the judgement calls are
      answered.
- [ ] **Reference sets for Ulster and Durham** (rewrite worktree, `runs-live/`), then their oracle and model runs.
- [ ] **A hold-out RFP** from the user: a federal one with Sections L and M, and one with an addendum.
- [ ] **Stability:** draft caldera-2 twice and compare blocks and places (needs the user's OK).

## Later

- [ ] **Addenda:** blocks and rows of a change document; mark rows "new" or "changed, check".
- [ ] **Writing into the buyer's own form** (Attachment A) from the team's answers.
- [ ] **Editing the outline** on the page, for an RFP that prescribes none.

## Review (2026-12-02)

An independent review found parts of the matrix code over-built. Done:

- One `place_of` with a written precedence, in place of five functions.
- Removed: per-row PLACE for broadly placed blocks, `named_places`, the "same" and "add" decisions, the citation
  wording check (`names_block`), the plan fields and the cost bookkeeping in the view.
- Fixed: only the last PLACE batch's cost was kept; a block a person confirmed could still get added places.
- One list of places for both prompts and the page (the PLACE prompt showed raw codes such as `none`).
- The oracle writes the answers from the reference directly, with the scorer's mapping, so a prompt edit cannot move
  the ceiling.
- Shared helpers for unit references and the kinds that make rows.

Left as they are: `rows.agreements` (the user's two-row contract decision; unmeasured), `lineage`, `lost`.

## Second review (2026-12-02)

Fixed: a form row keeps the places of the blocks that restate it; a form block placed nowhere takes its rows out; a
place no longer in the outline is dropped and its team decision listed as lost; a background row placed `none` is
outside; drafting again keeps the last draft when a call fails; two rows with the same words get their own keys;
"R-1.2:" is not read as R-1; "Attachment 1" is not held by "Attachment 10"; placing needs its targets; the scorer counts
places beyond the reference's.

Removed: cost bookkeeping (nothing read it), the "team" row origin, `Row.extra` (only `source` was read), `fact_ids` on
the wire (the page never used it), a stale crosswalk docstring, unused imports.

Open: a row's key ends in `#n` when two rows share words; if the first goes, the second takes its key and its team
decision. Needs a decision.
