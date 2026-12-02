# Goal

Written 2026-11-20, rewritten 2026-11-30. This is where the project is heading. Change the goal only when the goal itself
changes; record progress in [docs/DECISIONS.md](docs/DECISIONS.md).

The first version of this goal was a chain: a model builds a reference list, DeepEval scores the extractor against it. It was
removed on 2026-11-30 (docs/DECISIONS.md 17.16). Both sides used the same model and the same category definitions, the cost
was an estimated 1,300 to 1,600 model calls per RFP, and it never ran live. The unit label set replaces it.

## The goal

Measure the fact extractor's precision and recall exactly, by unit, against a label set that a person has checked.

```
RFP --> random sample of units (150 per document) --> label file: reference, second annotator, human
RFP --> fact extractor                            --> a label for every unit
label file + extractor labels                     --> precision and recall, by category
```

1. **A random sample of units.** Drawn over all units with a fixed seed, not chosen by any model and not by what the extractor
   said (`fact-extractor eval label-sample`). The sample lives in `evals/labels/<document>.tsv`.
2. **A person labels each unit**: a point or not, and which code. Only the `human` column makes a unit reviewed. A second model
   labels the same units first (`eval label-annotate`), so the person has less to decide.
3. **The extractor is scored against the person's labels** (`eval labels`). Every candidate is a unit ID, so precision and recall
   are exact on the sample, not matched by wording.

The method and the commands are in [docs/unit-labels.md](docs/unit-labels.md).

## Done means

- Every row of the label files for the RFPs in the set has a `human` label, so the figures are over reviewed rows and not
  provisional.
- Precision and recall are reported as "point at all" and by category, with the sample size beside every figure.
- At least one RFP that the pipeline has not seen is labelled and scored, so the figures are not only for documents the prompts
  were developed against.
- Calls and notes are labelled too, or the figures say plainly that they cover RFPs only.

## Where it stands (2026-11-30, checked 2026-12-01)

| Piece | State |
| --- | --- |
| Label file format, sampling, second annotator, scorer, review sheet and merge | Built and tested (`eval label-sample`, `label-annotate`, `labels`, `label-review`, `label-merge`) |
| Label files for Durham RFP and Ulster RFP | Sampled: 150 of 572 units and 150 of 849 units, before pictures became units (the documents now have 574 and 851). The `human` column of both is empty |
| Second annotator | Run once on both files: gpt-6.2-sol at high effort. 40 and 44 rows marked unsure |
| Figures | PROVISIONAL only: over the units where the hand-written list and the second annotator agree. Not precision or recall |
| Rows a person must decide | About 172 (Durham 77, Ulster 95), roughly 1 to 2 hours |
| An RFP the pipeline has not seen | None in the set |
| Calls and deal notes | Not covered |
| Hand-written reference lists in `poc/` and `eval score` | Kept until the label set covers them |

## What could make the result misleading

- **Every figure so far is provisional.** No label has been checked by a person. The provisional figures leave out the units
  where the reference list and the annotator disagree, which are where the extractor is most likely wrong, so they flatter it.
- **The second annotator is from the same model family** as the extractor, so its errors may correlate with the extractor's. It
  helps the person decide; it is not the yardstick.
- **Only documents the pipeline has seen.** Durham and Ulster are the RFPs the prompts were developed against. The figures say
  how well the extractor does on documents it was tuned on.
- **Calls and notes are not covered.** Their playbooks use other codes, and the second annotator prompt was only run for the RFP
  playbook.
- **Small samples.** 150 units per document gives a margin of roughly plus or minus 8 points for the whole document, and more for
  one category. The small categories (G, X, E, D) have 1 to 3 units each, so one unit moves a rate by 1 to 10 points.
- **One open rule.** Whether a unit that only repeats a fact stated elsewhere is a point or a continuation changes the figures,
  and most reference-versus-annotator disagreements come from it. Decide it before labelling.
- **Picture readings are not in the sample.** A picture's `reading` units are the model's words, not the document's, and
  were added after the sample was drawn. Decide whether they belong in the label set before scoring facts read off pictures.
- **Contradictions (Q) are not a unit label**, because a contradiction spans two places.
- **Run-to-run noise.** Two extractions of the same RFP agree on about 0.90 of the categories of the units both cite
  (docs/live-run-2026-11-30.md). Read a difference between two configurations against that.

## Next steps, in order

1. Decide the rule for a unit that repeats a fact stated elsewhere, before anyone labels.
2. A person fills the `human` column of the rows in the review sheets (`eval label-review`, then `eval label-merge`): about 172
   rows. Then label the remaining rows too, so the figures cover all 300 units.
3. Run `eval labels` on both stored runs of each RFP and replace the provisional figures in docs/unit-labels.md with reviewed ones.
4. Add one or two RFPs the pipeline has not seen to the set: sample, annotate, review.
5. Grow the sample where a category has 1 to 3 units, if a per-category claim is needed.
6. Cover calls and deal notes: run the second annotator with their playbooks and label a sample.
7. Retire the hand-written lists in `poc/gold/` and `poc/durham/gold/` once the label set covers them.
