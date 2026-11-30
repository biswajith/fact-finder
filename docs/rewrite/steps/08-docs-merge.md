# Step 7: docs and merge

Goal: docs that describe the code as built, then `rewrite` merged into `main`.

## Docs

- **README.md.** Short:
  - what it does and for whom (bid manager and bid writer)
  - setup, `./start.sh`
  - the CLI, the package map (one table)
  - gotchas: text PDFs only, cost, caching, run-to-run noise
  - links to the files below
- **docs/DECISIONS.md.** The ledger from `docs/rewrite/DECISIONS.md`, with:
  - every entry's source updated to the new file:line
  - the "Changed on purpose" table from PLAN.md folded in, as entries marked
    `[REWRITE]`
  - the gate results as the newest measurements

  It replaces REVIEW.md.
- **docs/WEB_UI.md.** Replaces WEB_UI_SPEC.md:
  - routes and pages as built
  - the chat's tools and turn
  - the ledger ops
- **GOAL.md.** "Where it stands" updated:
  - the chain still to be run live
  - precision now planned against a new hand-labelled sample of the new
    pipeline's output (decision 3)
- **docs/archive/.** The old design docs (moved in step 0), with a note at the
  top of each saying it describes pre-rewrite code.
- **docs/rewrite/.** Deleted after the merge.

## Merge

1. Run the full gate once more on `rewrite`:
   - pytest, mypy strict on all of `src/fact_extractor`, the layer test
   - vitest, Playwright, tsc, build
2. `git merge --no-ff rewrite` into `main` in the main checkout, then push. This
   is the one merge commit; after it, back to committing straight to main.
3. Optional, on `main`: the live checks in `00-baselines.md`.
4. Tell the harness side what moved. `fact_extractor.api`, `.llm` and `.models`
   keep their names, so `unit_facts` needs no change. Run the harness's
   `test_unit_facts.py` against the merged main to prove it.
5. Remove the worktree.

## Memory

Update the memory notes:
- the deal-graph note: `keyed.py` now lives in `bid/keys.py`
- the harness note: the rules the rewrite adopted
- the commit-to-main note: the one exception, and that it is over
