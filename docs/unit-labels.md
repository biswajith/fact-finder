# The unit label set: exact precision and recall

Written 2026-11-30. Code: `src/fact_extractor/eval/label_file.py`, `annotate.py`, `label_score.py`, `label_review.py`, `label_run.py`; commands under `fact-extractor eval`.

**Status: no label here has been checked by a person.** The `human` column of both files is empty. Every figure below is PROVISIONAL: it is computed over the units where the hand-written reference list and a second model agree. Nobody has looked at the disagreements, and they are exactly the units where the extractor is most likely wrong, so the figures flatter the extractor. Do not quote them as precision or recall.

## Why

`eval score` measures recall of the hand-written reference lists. Precision was never measured: a fact the extractor found that is not in the list may be right or wrong, and the lists only hold positives. A random sample of units, labelled by a person (point or no point, which code), gives both, exactly, because the identity of every candidate is a unit ID.

## The label file

`evals/labels/<document>.tsv`, committed to git (the `.gitignore` pattern `labels*.json` does not match `.tsv`; checked with `git check-ignore`). Lines starting `#` before the header are metadata (source file, its SHA-256, playbook, seed, sample size, annotator model, effort and cost). Then, one line per sampled unit in document order:

| Column | Meaning |
| --- | --- |
| `unit_id` | the unit's ID (`p3.7`) |
| `page` | the page label |
| `text` | the unit's text, tabs and line breaks turned into spaces |
| `reference` | codes of the hand-written reference facts whose first (main) unit this is. Empty means "no reference fact has this as its main unit", not "no point": the lists hold only positives |
| `second` | the second annotator's label |
| `unsure` | `1` when the second annotator said it was not sure |
| `human` | a person's label; empty until filled. Only this column makes a unit reviewed |
| `note` | free text. The seeder writes "cited in the reference only as support of a X fact" for a unit the reference cites after its first ID |

The extractor's own label is not in the file: the file is the yardstick, the extractor is measured against it.

A label cell is `-` (no point), `=` (continues the point of the unit before) or category codes joined by `/`, main one first. Any code listed is accepted as right (`C/R` accepts C or R, as the `alt` codes of `eval score` do). Codes: B C G X D S E R. Q is not a unit label (a contradiction spans two places).

## The sample

150 units per document, drawn at random with a fixed seed (`--seed`, default 1, mixed with the file name) over ALL units. Not chosen by any model, not stratified by what the extractor said, so precision and recall measured on it are unbiased. Same document, `--n` and seed give the same units; the sample is in the file, so it never changes by accident. Durham RFP: 150 of 572 units (59 have a reference label). Ulster RFP: 150 of 849 (54).

## The commands

```bash
# 1. draw the sample and seed `reference` (no model call). Refuses to overwrite an existing file unless --force.
fact-extractor eval label-sample "RFP24 0031 for Oracle ERP Implementation Partner - Addendum 1.pdf" \
    --gold poc/durham/gold/gold_draft.txt --out evals/labels/durham-rfp.tsv
fact-extractor eval label-sample "RFP-UC26-039 ACTUARIAL SERVICES FOR ULSTER COUNTY SELF INSURANCE PLAN.pdf" \
    --gold poc/gold/gold_bdgsx.txt poc/gold/gold_c.txt poc/gold/gold_r.txt --out evals/labels/ulster-rfp.tsv

# 2. the second annotator (spends tokens; FACT_EXTRACTOR_ANNOTATOR_MODEL or --model)
FACT_EXTRACTOR_ANNOTATOR_MODEL=gpt-6.2-sol fact-extractor eval label-annotate evals/labels/durham-rfp.tsv "RFP24 0031 ....pdf"

# 3. score a run (no model call). --result is a stored result's folder or its labels.json; repeat for several runs
fact-extractor eval labels evals/labels/durham-rfp.tsv --result runs-live/_docs/<doc>/<res_...> [--json FILE]

# 4. the rows a person must decide, and putting them back
fact-extractor eval label-review evals/labels/durham-rfp.tsv --result <res...> --out /tmp/durham-sheet.tsv [--show-extractor]
fact-extractor eval label-merge  evals/labels/durham-rfp.tsv /tmp/durham-sheet.tsv
```

The scorer reads `labels.json` of a stored result (what `extract` stores: one row per unit with its voted `label` and `also`). Facts files do not carry the units labelled `-`, so they cannot be scored this way.

## What is measured, and the rules

- **Yardstick** of a unit is `human` when filled; otherwise it is "unreviewed" and left out of the REVIEWED figures.
- **PROVISIONAL**: the same figures over the units where `reference` and `second` agree (an empty `reference` reads as `-`; both must share a label; the annotator must not have been unsure). Not a substitute for the above.
- **Point at all**: precision = of the units the extractor calls a point, the share the yardstick calls a point; recall = of the yardstick's points, the share the extractor calls a point.
- **Continuation rule**: a unit the extractor labels `=` is part of the fact of the coded unit before it and takes that unit's code(s); a chain of `=` takes the code of the unit that opens it. A `=` after a `-` or unanswered unit, or at the start, states no point. A yardstick `=` counts as a point for "point at all", but names no category, so such units are left out of every per-category figure and the confusion table (the unit before is usually not in the sample).
- **Per category**: the extractor's codes of a unit are `label` and `also`. Precision of C = units whose extractor codes hold C and whose yardstick accepts C, over units whose extractor codes hold C. Recall of C = the same numerator over units whose yardstick accepts C.
- **Confusion**: (yardstick, extractor) for units with a yardstick other than `=`; right units are counted under their shared code, wrong ones under the yardstick's main code and the extractor's main label (`-` for none).
- Units the run has no label for are left out and counted.

## The second annotator

Model: **gpt-6.2-sol**, reasoning effort **high**, a different and larger model than the extractor's `gpt-6-luna` (the account's `models.list()` showed gpt-5.x, gpt-6, gpt-6.1 and gpt-6.2 families; gpt-6.2-sol is the newest "sol"). Its price was read from the OpenAI model page on 2026-11-30 (input $2, cached $0.10, output $10 per million tokens) and added to `llm/cost.py`; the page names no long-context surcharge, so none is applied. Its prompt holds the playbook's category definitions and precedence, the whole tagged document and the 50 unit IDs it must label per call, plus `=`/`-` and a sure/unsure flag. It does not see the extractor's prompt, labels or votes. A unit it leaves unanswered is asked once more.

It is a second opinion from a model of the same family, so its errors may correlate with the extractor's. Where it agrees with the reference it is more credible than either alone; where it agrees with neither, a person decides.

Cost (estimate from the project's price table): Durham $0.2191, Ulster $0.2887, total about $0.51. Durham: 150 of 150 labelled, 40 unsure. Ulster: 150 of 150, 44 unsure. About 80 s per document.

## Provisional figures

Runs scored: `runs-live` (first run) and `runs-live-b` (second extraction), both RFPs. "Units" = units where reference and second agree (Durham 79 of 150, Ulster 65 of 150). Unit-level, so counts are small: one unit moves a rate by 1 to 10 points. Read the large differences only.

### Is the unit a point at all

| | Units | Precision | Recall | Counts (true / false positive / missed / true none) |
| --- | --- | --- | --- | --- |
| Durham, first | 79 | 0.932 | 1.000 | 41 / 3 / 0 / 35 |
| Durham, second | 79 | 0.932 | 1.000 | 41 / 3 / 0 / 35 |
| Ulster, first | 65 | 0.927 | 0.974 | 38 / 3 / 1 / 23 |
| Ulster, second | 65 | 0.884 | 0.974 | 38 / 5 / 1 / 21 |

### By category (precision / recall; extractor units / yardstick units)

| Code | Durham first | Durham second | Ulster first | Ulster second |
| --- | --- | --- | --- | --- |
| B | 0.818 / 0.900 (11 / 10) | 0.818 / 0.900 (11 / 10) | 1.000 / 1.000 (1 / 1) | 0.500 / 1.000 (2 / 1) |
| C | 1.000 / 1.000 (7 / 7) | 1.000 / 1.000 (7 / 7) | 0.909 / 0.833 (11 / 12) | 0.917 / 0.917 (12 / 12) |
| D | 0.500 / 1.000 (2 / 1) | 0.500 / 1.000 (2 / 1) | 1.000 / 0.667 (2 / 3) | 1.000 / 0.667 (2 / 3) |
| E | 1.000 / 1.000 (1 / 1) | 1.000 / 1.000 (1 / 1) | 1.000 / 1.000 (3 / 3) | 1.000 / 1.000 (3 / 3) |
| G | 0.000 / n/a (1 / 0) | none | none | none |
| R | 0.947 / 1.000 (19 / 18) | 1.000 / 1.000 (18 / 18) | 0.812 / 0.929 (16 / 14) | 0.929 / 0.929 (14 / 14) |
| S | 1.000 / 0.667 (2 / 3) | 0.750 / 1.000 (4 / 3) | 0.500 / 1.000 (6 / 3) | 0.429 / 1.000 (7 / 3) |
| X | 1.000 / 1.000 (1 / 1) | 0.500 / 1.000 (2 / 1) | 1.000 / 0.667 (2 / 3) | 0.667 / 0.667 (3 / 3) |

The two Durham runs also have identical per-unit figures except G, R, S and X, which is the run-to-run noise at this sample size.

### Largest wrong-code pairs (yardstick -> extractor, units)

- Durham first: none -> B 2; B -> D 1; S -> R 1; none -> G 1.
- Durham second: none -> B 2; B -> S 1; none -> X 1.
- Ulster first: C -> R 2; none -> S 2; R -> S 1; none -> C 1; X -> none 1; D -> R 1.
- Ulster second: none -> S 3; R -> S 1; none -> B 1; C -> R 1; none -> C 1; X -> none 1; D -> X 1.

What recurs, with the caveat that the counts are tiny: the extractor labels some units S (submission) that the reference and annotator both call no point, in the Ulster RFP in particular (precision of S 0.43 to 0.50); C versus R in Ulster; and a few B units in Durham that both call no point.

## Why the provisional figures flatter the extractor

Rows left out of them are those where the reference and the annotator disagree (Durham 58, Ulster 77) and those where they agree but the annotator was unsure (Durham 13, Ulster 8). Of the 135 disagreements, 77 (Durham 37, Ulster 40) are on a unit the reference cites only as support of another fact (it lists several IDs per fact and only the first counts as the fact's own unit) while the annotator gives it a code or `=`; 37 are reference-empty units where the annotator gives a code or `=` and the reference does not cite the unit at all; 17 are different codes; 4 are a reference code where the annotator says none. Whether the annotator or the reference is right on these is what a person has to answer, and these are the units where measured precision drops if the extractor also codes them.

## What a person still has to do

Sheet sizes with both stored runs of each RFP supplied (a row is in the sheet when the person has not labelled it and: the annotator was unsure, or the reference and the annotator differ, or an extractor run differs from what they agreed on):

| Document | Rows in the label file | Rows to decide |
| --- | --- | --- |
| Durham RFP | 150 | 77 (40 annotator unsure, 31 reference and annotator differ, 9 extractor differs from both) |
| Ulster RFP | 150 | 95 (44 unsure, 41 reference and annotator differ, 17 extractor differs, with some rows on two grounds) |

About 172 rows in all. At 20 to 40 seconds a row (the unit text is on the sheet; the document is open beside it) that is roughly 1 to 2 hours. The remaining 128 rows (where the reference and the annotator agree and the extractor agrees too) can be taken as provisional only; to have exact figures over all 300 units the person must also label those, about 20 minutes more if they only skim and correct.

```bash
fact-extractor eval label-review evals/labels/durham-rfp.tsv --result runs-live/_docs/<doc>/<res> --result runs-live-b/_docs/<doc>/<res> --out durham-sheet.tsv
# fill the `human` column (code, `C/R`, `-` or `=`), and `note` where it helps; leave unsure rows empty to skip them
fact-extractor eval label-merge evals/labels/durham-rfp.tsv durham-sheet.tsv   # a bad cell or an unknown ID is refused, nothing is written
fact-extractor eval labels evals/labels/durham-rfp.tsv --result <res> --result <res-b>
```

The sheet does not show the extractor's label unless `--show-extractor` is given: it would pull the reviewer towards it and flatter the extractor. To have a real number over all 150 units, label every row of the file, not only the sheet's: open the file, fill `human` for the others, then run `eval labels`. Reviewed figures use only rows with `human` filled.

Decide one thing before starting, since the figures depend on it: whether a unit that only repeats a fact stated elsewhere (a contact block repeated on later pages, a deadline restated) is a point (the extractor's rule today: the unit is coded) or `=`/`-`. The reference lists treat them as support, not as facts, which is where most reference-versus-annotator disagreements come from.

## Open points

- **Documents the pipeline has not seen**: the todo asks for one or two RFPs that are not Durham or Ulster. There are none in the repository and none were downloaded, so the label set covers only the two RFPs the prompts were developed against. Until another RFP is labelled the figures say how well the extractor does on documents it was tuned on.
- The set is two RFPs. The call transcripts and deal notes are not covered (their playbooks use other codes; `--playbook` takes them but the second annotator prompt was only run for the RFP playbook).
- `poc/gold/` and `poc/durham/gold/` stay until the hand-checked set covers them.
- 150 units per document gives rate estimates with a margin of roughly plus or minus 8 points for the whole document, more for a single category. For per-category claims the set needs to grow (the small categories G, X, E, D have 1 to 3 units each here).
