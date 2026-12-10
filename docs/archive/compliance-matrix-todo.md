Archived 2026-12-10: the open items are in docs/todo.md.

# Compliance matrix: to-do

What is left after the second model draft of `caldera-2` and the chat tools (2026-12-02). The scores, the runs and the
reasons are in `compliance-matrix-proposal.md` ("Built", "In the chat"). Score a draft with no model:
`OPENAI_API_KEY= uv run fact-extractor eval matrix caldera-2 evals/matrix/caldera.json --store runs`. Every model run needs the
user's OK.

Where it stands: 93 of 94 requirements in the matrix, 76 of 93 places right (ceiling 83), 39 of 39 blocks, 12 of 13
parts. The chat reads and changes the matrix; its nine eval cases pass 25 of 27.

## Chat

- [ ] **A plan lists only some of the rows it changes.** Once in three, the plan for "confirm T-1 to T-4" listed T-1
      and T-2 and put the other IDs in its findings, so the guard refused the four-row call (the chat said so). A
      plan's steps may name only a few fact IDs; the model seems to apply that to the changes list. Say in the plan
      prompt that changes name every row, however many. Then run `evals/chat/caldera-matrix.yaml`.
- [ ] **Check the new guard with a model run.** A plan's answer can no longer claim a change no tool made (428cf6f);
      run `matrix-confirm` and the Durham cases to see it hold and cost nothing extra.
- [ ] **An ambiguous request is sometimes answered without asking** (1 of 3 on the energy-references case). Watch it
      over more runs before changing anything.
- [ ] **ambiguous-user-count** (Durham) fell from 3 of 3 to 1 of 3 when the matrix tools were added, with no matrix tool
      called. Run it five times to tell noise from an effect of the longer prompt.
- [ ] **Fact cases on a full Durham bid in `runs/`.** `runs/durham` holds only the RFP; the chat eval needs the
      three-document bid (a copy is in `fact-extractor-rewrite/runs`).

## Rows

- [ ] **CAL-009 is missed: the 90-day parallel run (2.2).** Its fact is C in a background block, where only R, G and X
      become rows. Taking every C or D there would add noise: it needs a better label, not a broader rule.
- [ ] **A row's key ends in `#n` when two rows share words**; if the first goes, the second takes its key and its team
      decision. Needs the user's decision.

## Places and blocks

- [ ] **The volume collapse costs 5 places** against the reference: T-1 to T-4 read "All of Volume 2" and CAL-030
      "Whole proposal" where the reference names one part. Decide whether the reference or the collapse is right.
- [ ] **Three blocks of another kind** on the second draft. Read them against the kind principles before any prompt
      change.
- [ ] **The Volume 3 forms package** is one part in the reference and three in the draft. Decide which is right.

## Measurement

- [ ] **The user checks the Caldera reference row by row** (`evals/matrix/caldera.md`).
- [ ] **Reference sets for Ulster and Durham**, then their oracle and model runs.
- [ ] **A hold-out RFP** from the user: a federal one with Sections L and M, and one with an addendum.
- [ ] **Stability:** draft caldera-2 twice and compare blocks and places.

## Later

- [ ] **Addenda:** blocks and rows of a change document; mark rows "new" or "changed, check".
- [ ] **Writing into the buyer's own form** (Attachment A) from the team's answers.
- [ ] **Editing the outline** on the page, for an RFP that prescribes none.

## Done (2026-12-01 to 2026-12-02)

- Places: R-30 goes to Section 7; M-1 to M-5 keep the cover letter; rows of a confirmed block follow it; parts named
  in two documents are one part; a place covering every part of a volume reads as the volume.
- Rows: T-1 to T-4 are rows; the contract is two rows; lead-ins are not rows.
- Blocks: kind principles in the prompt (6 kinds wrong to 3); the confidentiality notice is a block; parts with no
  label are named by their title.
- Two reviews took out what was over-built (see the proposal's "Built").
- The chat: `get_matrix`, `place_matrix_rows`, `answer_matrix_rows`, `exclude_matrix_rows`; one decision check for the
  page and the chat; a plan lists the rows it changes; the chat eval checks matrix rows, and every case fails when a
  row changes that it does not name.
