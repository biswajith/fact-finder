# Compliance matrix: to-do

What is left after the first model run on `caldera-2` (2026-12-01). The scores and the reasons are in
`compliance-matrix-proposal.md` ("Built"). Score a change with no model:
`OPENAI_API_KEY= python evals/matrix/score.py runs caldera-2 evals/matrix/caldera.json`. Every model run needs the
user's OK.

## Places

- [ ] **R-30 goes to Section 2, not Section 7.** The user decided that an out-of-scope form row is answered in the form
      and explained in the exceptions part. PLACE does not see that 4.1 puts it out of scope. Give PLACE the scope
      exclusions, or place a row that conflicts with a scope block in the exceptions part in code.
- [ ] **M-1 to M-5 are not also placed in the cover letter (Tab 1).** 5.5 asks the cover letter to confirm them. A
      block that names other rows ("confirm M-1 to M-5") should add its own place to those rows.
- [ ] **Rows of a block the person confirmed** follow the block, with no per-row suggestion. Check this is what the
      team wants when a section is placed on a whole volume.

## Rows

- [ ] **CAL-009 is missed: the 90-day parallel run (2.2).** Its fact is C in a background block, and only R, G and X
      become rows there. Decide whether a binding C in background is a row, or fix its label.
- [ ] **T-1 to T-4 of the price form are missed.** A form to return is one row. Tell its accept-or-comment terms apart
      from its price lines (B-1 to O-3).
- [ ] **The contract is one row, not the two the user chose.** "Contract on Attachment D" should be a row of its own.
- [ ] **14 rows match nothing:** lead-ins ("must meet the following"), limit rules (p8.12, p8.13), workbook fill-in notes
      ("Enter proposer input in yellow cells", "Proposer name:"). Decide which are noise in the shred and which the
      team marks Not a requirement.

## Blocks

- [ ] **Kinds:** 8. General Terms read as rules (should be contract), 5.5 Cover Letter as a return form (instructions),
      the workbook's instructions as background. Fix the principle in the BLOCKS prompt, with no example from the test
      RFPs.
- [ ] **The confidentiality notice** is not cut as a block of its own.
- [ ] **Two Volume 3 parts labelled "-":** fixed in the parser (3d4ad8a); check it on the next draft.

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
