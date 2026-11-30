# Goal

Written 2026-11-20, "Where it stands" updated 2026-11-26 after the rewrite. This is where the project is heading. Change the
goal only when the goal itself changes; record progress in [docs/DECISIONS.md](docs/DECISIONS.md).

## The goal

Evaluate the fact extractor on any RFP without a person writing the reference list.

```
RFP PDF --> golden-dataset builder (goldset) --> reference fact list
RFP PDF --> fact extractor                   --> extracted facts
reference list + extracted facts --> DeepEval --> pass or fail per fact, with a reason
```

1. **goldset generates the reference data.** For an RFP it builds a checked list of the facts the extractor should find
   (`fact-extractor eval golden`).
2. **The fact extractor produces its facts** for the same RFP (`fact-extractor extract`, or `fact-extractor bid run` for a bid).
3. **DeepEval evaluates the second against the first** (`deepeval test run evals/`), and judges whether each found fact says what
   its reference fact says.

One command should run all three for a new RFP.

## Done means

- A new RFP gets a reference list and an evaluation report with no hand-written input.
- The goldset reference list is shown to be a fair yardstick: on the two RFPs that have hand-written lists, a person accepts its
  lines, and the extractor's recall against it is close to its recall against the hand-written list.
- The judged metrics agree with hand labels well enough to be trusted without a person re-checking them. The labels are those of a
  **new hand-labelled sample of the new pipeline's output**: the old labels in `poc/ablation/labels/` grade a pipeline that no
  longer exists and are kept only as archived data (docs/DECISIONS.md 17.9).
- The cost per RFP is measured and acceptable.

## Where it stands (2026-11-26)

The extractor was rewritten (branch `rewrite`; docs/DECISIONS.md, sections 17 to 19). The chain below has still not been run
live: every check so far used a scripted model.

| Piece | State |
| --- | --- |
| The rewritten extractor and bid pipeline | Built, 2,224 tests pass, mypy strict. Never run live. Its prompts are those of the last pre-rewrite version byte for byte |
| Durham and Ulster read again under the new pipeline | Not done. `scripts/rebuild_bid.py` does it and spends tokens |
| goldset copied into the repo, `evals` extra | Done. Refactored into one module per stage, under mypy strict, tests pass |
| `fact-extractor eval golden` (RFP to reference list) | Built, tested on a scripted model, never run live |
| DeepEval metric for "reference fact found" | Done, agrees with `fact-extractor eval score` |
| DeepEval judged metric for "same fact" | Built, never run live |
| Judged metrics for "supported" and "useful", and `precision` | Removed with the old pipeline. Precision is planned against a new hand-labelled sample of the new pipeline's output |
| One command for the whole chain | Not built |
| Goldset reference list checked against hand-written lists | Not done |

## What could make the result misleading

- **Same model on both sides.** goldset and the extractor use the same model and the same category definitions, so a shared
  misreading scores as correct.
- **The reference list is a sample the planner picks.** It may favour clear-cut units, which would make recall look better than
  it is.
- **Recall only.** goldset's "this unit is not a fact" cases are dropped today. Keeping them would give a precision check, and the
  hand-labelled sample would check that check.
- **Contradictions (Q) are not covered** by goldset.
- **Cost is an estimate:** 1,300 to 1,600 model calls per RFP for all eight categories, from reading the code.
- **Recall is by source ID.** `eval score` finds a reference fact when a fact cites its main unit, and does not compare values.

## Next steps, in order

1. On `main`, read Durham and Ulster again with `scripts/rebuild_bid.py`, and score the RFPs by source ID against
   `poc/durham/gold/gold_draft.txt` and `poc/gold/` to compare with the figures in docs/DECISIONS.md section 20. Run
   `fact-extractor eval chat evals/chat/durham.yaml --repeat 5` and compare it with the 137 of 170 recorded before the rewrite.
2. Run `fact-extractor eval golden` live on one category of the Ulster RFP. Read the output and measure the cost.
3. Compare the goldset list with the hand-written list for that category: lines a person accepts, and the extractor's recall on
   each list.
4. If the sample is too easy, give goldset every unit, or a random sample of units, so the planner does not choose.
5. Hand-label a new sample of the new pipeline's facts (supported, and useful to a bid manager; the rubric is in
   docs/DECISIONS.md 16.1), then run the judged metric and compare it with those labels.
6. Keep goldset's "not a fact" cases and score precision against them and the new labels.
7. Add the single command that runs the whole chain.
8. Add contradiction (Q) cases.
