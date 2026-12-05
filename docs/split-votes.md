# Split votes: where the labels disagree, and what would fix it

Written 2026-11-30. Analysis only: no code, prompt, playbook or test was changed and no model was called. Every figure is computed from stored files (`labels.json` of each result, `facts.json`, `evals/labels/*.tsv`) with throwaway scripts outside the repo.

## Summary

1. The individual votes are stored (`votes` per unit in `labels.json`), so every figure below is per unit and exact.
2. The disagreement is mostly "is this a point at all", not "which category". Between two runs of the same RFP, 57% (Durham) and 71% (Ulster) of the units that differ are code versus none or code versus continuation. Only 43% and 29% are code versus code.
3. The code-versus-code part is concentrated, not even: C/R (18 units, both RFPs), R/S (9), C/D (9), B/R (5), E/R (5) are 46 of the 58. The pairs overlap in the definitions (two definitions name the same kind of unit), they are not only noise. The label files point the same way for C/R and B/R.
4. Merging the most confused codes helps little: C+R+S one code lifts run-to-run agreement from 0.906 to 0.925 (Durham) and from 0.858 to 0.878 (Ulster). Even one single "point" code, with `=` and `-` kept, gives 0.942 and 0.900. The 0.97 target is far away by merging alone.
5. A split vote predicts a flip: of units unanimous in the first run, 95.5% to 98.0% keep their label in the other run; of units split in the first run, 58% to 64%. The most useful sharpening is on `-` versus a code (blank form rows, standard legal sentences) and on fact boundaries (`=` versus a code), which is a different problem from the categories.

## Data used

| Document | Run | Stored result | Units |
| --- | --- | --- | --- |
| Durham RFP | A | `runs-live/_docs/RFP24_0031_.../res_20261130215211_6b23d8` | 572 |
| Durham RFP | B | `runs-live-b/_docs/RFP24_0031_.../res_20261130215816_3a9c36` | 572 |
| Ulster RFP | A | `runs-live/_docs/RFP-UC26-039_.../res_20261130215511_b5d41a` | 849 |
| Ulster RFP | B | `runs-live-b/_docs/RFP-UC26-039_.../res_20261130215837_ef4482` | 849 |
| Durham call | one | `runs-live/_docs/durham-call-2024-07-24/res_20261130215247_17d11f` | 100 |
| Durham deal notes | one | `runs-live/_docs/durham-deal-notes/res_20261130215318_50e124` | 81 |
| Ulster call | one | `runs-live/_docs/ulster-call-2026-08-12/res_20261130215542_817c16` | 133 |
| Ulster deal notes | one | `runs-live/_docs/ulster-deal-notes/res_20261130215616_2d96dc` | 71 |

Every unit has exactly 3 votes (checked). `_label_rows` (`extract/pipeline.py`) writes, per unit: `label` (winner), `also`, `flags`, `votes` (the main code of each pass, `?` for no answer), `key`, `key_votes`. Votes hold the main code only: the second code after `+` is not in them.

Words used:

- **Split**: the three votes are not all the same. A 2-1 split gives one pair (winner, minority). A 3-way split (three different labels) gives three pairs, so pair counts can be higher than split-unit counts.
- **Group**: code/code (both labels are category codes), code/none (a code against `-`), code/continuation (a code against `=`). A fourth group, none/continuation (`-` against `=`), is also shown, since it is not any of the three.
- **Winner**: the label after the vote. On a 3-way tie the code first in the precedence wins (`extract/label.py`, `_main_label`).

## 1. Split votes within a run

| Document, run | Units | Split units | Share | 3-way | Pairs | code/code | code/none | code/continuation | none/continuation |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Durham RFP, A | 572 | 116 | 20.3% | 17 | 150 | 41 (27.3%) | 22 (14.7%) | 66 (44.0%) | 21 (14.0%) |
| Durham RFP, B | 572 | 103 | 18.0% | 9 | 121 | 45 (37.2%) | 15 (12.4%) | 50 (41.3%) | 11 (9.1%) |
| Ulster RFP, A | 849 | 228 | 26.9% | 29 | 286 | 69 (24.1%) | 106 (37.1%) | 82 (28.7%) | 29 (10.1%) |
| Ulster RFP, B | 849 | 294 | 34.6% | 18 | 330 | 94 (28.5%) | 107 (32.4%) | 103 (31.2%) | 26 (7.9%) |
| Four RFP runs together | 2842 | 741 | 26.1% | 73 | 887 | 249 (28.1%) | 250 (28.2%) | 301 (33.9%) | 87 (9.8%) |

Largest pairs, four RFP runs together (887 pairs): `-/S` 125, `=/C` 111, `=/R` 93, `C/R` 93, `-/=` 87, `-/C` 61, `R/S` 58, `=/S` 37, `=/E` 27, `-/B` 25, `=/B` 22, `-/R` 21, `C/D` 19, `B/R` 15.

By run (top pairs):

- Durham A: `=/R` 27, `-/=` 21, `=/C` 15, `R/S` 14, `=/B` 10, `B/R` 9, `=/E` 8.
- Durham B: `=/R` 22, `=/C` 18, `-/=` 11, `C/R` 11, `R/S` 8, `=/B` 7.
- Ulster A: `-/S` 63, `-/=` 29, `=/R` 27, `C/R` 27, `=/C` 25, `R/S` 19, `-/C` 17, `-/R` 14.
- Ulster B: `-/S` 56, `=/C` 53, `C/R` 51, `-/C` 34, `-/=` 26, `=/R` 17, `R/S` 17.

Ulster B has 294 split units against 228 in A. The rise is in C: `=/C` 25 to 53, `C/R` 27 to 51, `-/C` 17 to 34. This is what the live-run note "191 against 131 split facts, not explained" saw at the fact level. It is still not explained (no setting differs; the second run found the prompt cache warm), but it sits in C.

The calls and deal notes (one extraction each, other playbooks and codes; numbers are small):

| Document | Units | Split | Share | 3-way | Pairs | code/code | code/none | code/continuation | none/continuation |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Durham call | 100 | 39 | 39.0% | 2 | 43 | 8 (18.6%) | 8 (18.6%) | 22 (51.2%) | 5 (11.6%) |
| Ulster call | 133 | 40 | 30.1% | 2 | 44 | 11 (25.0%) | 10 (22.7%) | 17 (38.6%) | 6 (13.6%) |
| Calls together | 233 | 79 | 33.9% | 4 | 87 | 19 (21.8%) | 18 (20.7%) | 39 (44.8%) | 11 (12.6%) |
| Durham deal notes | 81 | 25 | 30.9% | 7 | 39 | 31 (79.5%) | 6 (15.4%) | 2 (5.1%) | 0 |
| Ulster deal notes | 71 | 21 | 29.6% | 2 | 25 | 18 (72.0%) | 7 (28.0%) | 0 | 0 |
| Notes together | 152 | 46 | 30.3% | 9 | 64 | 49 (76.6%) | 13 (20.3%) | 2 (3.1%) | 0 |

- Calls: top pairs `-/=` 11, `=/C` 10, `=/R` 8, `=/QUESTION` 7, `-/QUESTION` 6, `=/S` 5, `-/B` 4, `D/R` 4. The call looks like the RFP: mostly continuation and none.
- Deal notes: top pairs `ACTION/R` 10, `-/ACTION` 8, `B/DECIDER` 6, `ACTION/B` 4, `B/E` 3, `-/R` 3, `BUDGET/C` 3, `ACTION/C` 3. Notes have almost no continuations (each line is its own field), so splits are mostly code against code, and ACTION is in three of the four largest pairs.

## 2. Between the two runs of the same RFP

The winning label of each unit in run A against run B. `=` and `-` are labels here.

| | Durham RFP | Ulster RFP |
| --- | --- | --- |
| Units | 572 | 849 |
| Same winner in A and B | 518 = 0.9056 | 728 = 0.8575 |
| Units that differ | 54 | 121 |
| Same winner, excluding units both runs call `-` | 389 of 443 = 0.8781 | 539 of 660 = 0.8167 |
| code/code | 23 (42.6%) | 35 (28.9%) |
| code/none | 13 (24.1%) | 41 (33.9%) |
| code/continuation | 14 (25.9%) | 33 (27.3%) |
| none/continuation | 4 (7.4%) | 12 (9.9%) |

Pairs that differ (unordered):

- Durham (54): `-/C` 9, `R/S` 8, `=/C` 7, `B/R` 5, `=/R` 5, `-/=` 4, `E/R` 3, `-/D` 2, `D/R` 2, `C/R` 2, one each of `B/X`, `-/B`, `C/D`, `B/S`, `=/G`, `-/R`, `=/B`.
- Ulster (121): `=/C` 22, `-/S` 21, `-/C` 16, `C/R` 16, `-/=` 12, `C/D` 8, `=/S` 4, `=/B` 3, `S/X` 2, `-/E` 2, `D/X` 2, `=/E` 2, `E/R` 2, then one each of `-/R`, `G/R`, `D/S`, `-/B`, `B/C`, `=/D`, `R/S`, `=/R`, `R/X`.
- Both together (175): `=/C` 29, `-/C` 25, `-/S` 21, `C/R` 18, `-/=` 16, `R/S` 9, `C/D` 9, `=/R` 6, `B/R` 5, `E/R` 5.
- Code against code only, both together (58): `C/R` 18, `R/S` 9, `C/D` 9, `B/R` 5, `E/R` 5, `D/R` 2, `S/X` 2, `D/X` 2, then six pairs of 1.

Full confusion table, Durham RFP (rows run A, columns run B):

| A \ B | - | = | B | C | D | E | G | R | S | X |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| - | 129 | 1 | 1 | 6 | 1 | 0 | 0 | 1 | 0 | 0 |
| = | 3 | 36 | 1 | 3 | 0 | 0 | 0 | 4 | 0 | 0 |
| B | 0 | 0 | 71 | 0 | 0 | 0 | 0 | 0 | 1 | 0 |
| C | 3 | 4 | 0 | 39 | 0 | 0 | 0 | 1 | 0 | 0 |
| D | 1 | 0 | 0 | 1 | 11 | 0 | 0 | 0 | 0 | 0 |
| E | 0 | 0 | 0 | 0 | 0 | 30 | 0 | 1 | 0 | 0 |
| G | 0 | 1 | 0 | 0 | 0 | 0 | 4 | 0 | 0 | 0 |
| R | 0 | 1 | 5 | 1 | 2 | 2 | 0 | 157 | 7 | 0 |
| S | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 34 | 0 |
| X | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 7 |

Full confusion table, Ulster RFP (rows run A, columns run B):

| A \ B | - | = | B | C | D | E | G | R | S | X |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| - | 189 | 6 | 1 | 6 | 0 | 1 | 0 | 0 | 16 | 0 |
| = | 6 | 83 | 3 | 13 | 0 | 0 | 0 | 0 | 4 | 0 |
| B | 0 | 0 | 25 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| C | 10 | 9 | 0 | 185 | 3 | 0 | 0 | 0 | 0 | 0 |
| D | 0 | 1 | 0 | 5 | 16 | 0 | 0 | 0 | 1 | 0 |
| E | 1 | 2 | 0 | 0 | 0 | 26 | 0 | 2 | 0 | 0 |
| G | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 |
| R | 1 | 1 | 0 | 16 | 0 | 0 | 1 | 109 | 0 | 1 |
| S | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 80 | 1 |
| X | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 1 | 14 |

The run-to-run 0.90 of DECISIONS and the live-run note (0.901 and 0.895) is a different measure: same set of codes on the units both runs cite in a fact (`eval stability`). I reproduced it (381 of 423, 546 of 610). It includes a Q fact that cites a unit in one run only: 11 of the 42 Durham differences and 14 of the 64 Ulster differences are that, not a code flip (the stability table prints them as "none to Q"; the unit has a code in both runs). Without them the figure is 392 of 423 = 0.927 and 560 of 610 = 0.918. The per-unit figure above (0.906, 0.858) counts all units, including those both runs leave without a point, and uses the winning label before facts are built.

Continuation changes less than it looks. After the continuation rule is applied (a `=` takes the code of the coded unit up to 3 units before it, as `extract/facts.py` does), the "effective code" of each unit agrees on 522 of 572 = 0.913 (Durham) and 748 of 849 = 0.881 (Ulster). Of the 14 (Durham) and 33 (Ulster) units where one run says `=` and the other a code, 11 and 27 get the same effective code in the end: the unit joins a fact of the same code or is a fact of its own.

## 3. Does a split vote predict a flip?

Share of units whose winner is the same in the other run.

| | Durham A to B | Durham B to A | Ulster A to B | Ulster B to A |
| --- | --- | --- | --- | --- |
| Unanimous in the first run | 444 of 456 = 97.4% | 458 of 469 = 97.7% | 593 of 621 = 95.5% | 544 of 555 = 98.0% |
| Split in the first run | 74 of 116 = 63.8% | 60 of 103 = 58.3% | 135 of 228 = 59.2% | 184 of 294 = 62.6% |
| Unanimous in the first run, winner not `-` | 319 of 330 = 96.7% | 333 of 339 = 98.2% | 442 of 465 = 95.1% | 393 of 403 = 97.5% |

- Unanimous in both runs: Durham 416 units, 416 same (100%); Ulster 501 units, 498 same (99.4%). Split in at least one run: Durham 156 units, 102 same (65.4%); Ulster 348 units, 230 same (66.1%).
- All 54 Durham differences and 118 of the 121 Ulster differences are on units split in at least one run.
- Compare DECISIONS Measurements M1 and M2: 97.6% of units with three equal votes in both runs kept their code (373 of 382), and 54% of split facts were stable. Here: Durham 97.4% and 97.7% (consistent), Ulster 95.5% and 98.0% (A to B is lower), split units 58% to 64% (the earlier 54% was over facts and a different run pair). The earlier figure was over final codes of facts, this one is over unit labels, so the two are close but not the same measure.
- A split vote is a good marker: about 1 split unit in 3 flips. But a unanimous unit also flips about 1 time in 22 to 1 in 50, which is a floor.

## 4. Against the label files (not human-checked)

`evals/labels/durham-rfp.tsv` and `ulster-rfp.tsv`: 150 sampled units each. `reference` is the hand-written list's code (empty when no reference fact has the unit as its main unit; that does not mean "no point"). `second` is the second annotator (gpt-6.2-sol). The `human` column is empty: nothing here is checked by a person. A code with alternates such as `C/R` accepts either. A disagreement is no shared code.

Units where the reference has a code (Durham 59 of 150, Ulster 54 of 150) and the second annotator does not share it:

| | Durham RFP | Ulster RFP |
| --- | --- | --- |
| Units with a reference code | 59 | 54 |
| Disagree | 9 | 12 |
| code/code | 7 | 10 |
| code/none | 2 | 2 |
| code/continuation | 0 | 0 |
| Pairs (reference, second) | B,R 3; B,E 1; R,E 1; C,E 1; R,C 1; C,- 1; E,- 1 | R,C 7; R,S 2; S,- 2; G/R,C 1 |

Units with no reference code are not comparable (Durham: second says `-` 42, `=` 15, a code 34; Ulster: `-` 31, `=` 19, a code 46). The reference list only holds points, so they say nothing about overlap.

The extractor against the second annotator on all 150 sampled units (units where the extractor's winner is not among the annotator's codes):

| Run | Differ | code/code | code/none | code/continuation | none/continuation | Largest pairs |
| --- | --- | --- | --- | --- | --- | --- |
| Durham A | 31 | 12 | 8 | 11 | 0 | `=/R` 4, `-/B` 4, `C/R` 4, `=/C` 3 |
| Durham B | 32 | 13 | 7 | 10 | 2 | `-/B` 5, `C/R` 5, `=/R` 3, `=/S` 3 |
| Ulster A | 45 | 15 | 13 | 6 | 11 | `-/=` 11, `C/R` 7, `R/S` 5, `-/R` 5 |
| Ulster B | 55 | 13 | 20 | 15 | 7 | `=/C` 10, `-/=` 7, `-/R` 7, `-/S` 5 |

Reading: C against R is the code pair that shows up in every comparison in Ulster (7 of the 12 reference-versus-annotator disagreements; 7 and 4 of the extractor-versus-annotator ones; 16 between runs; 93 within runs). B against R is the one in Durham (3 of 9; 5 between runs; 9 and 5 within runs). R against S appears in all three (2 in Ulster, 8 between Durham runs, 58 within runs). That is what overlap in the definitions looks like: two independent sources (a person's list, a larger model) split on the same pairs as the extractor's own votes. The counts are very small (9 and 12 units) and the second annotator is the same model family as the extractor, so this supports the reading, it does not prove it.

## 5. By category

Units whose winner is the code in either run (the union). **Same** = the two runs give the same winner. **Stable** = unanimous in both runs and the same winner. Sorted from the weakest.

Durham RFP (572 units):

| Code | Units in union | Same winner | Stable |
| --- | --- | --- | --- |
| `=` | 54 | 36 (66.7%) | 19 (35.2%) |
| S | 43 | 34 (79.1%) | 19 (44.2%) |
| C | 58 | 39 (67.2%) | 27 (46.6%) |
| E | 33 | 30 (90.9%) | 19 (57.6%) |
| G | 5 | 4 (80.0%) | 3 (60.0%) |
| D | 16 | 11 (68.8%) | 10 (62.5%) |
| R | 183 | 157 (85.8%) | 129 (70.5%) |
| B | 80 | 71 (88.8%) | 61 (76.3%) |
| `-` | 146 | 129 (88.4%) | 122 (83.6%) |
| X | 8 | 7 (87.5%) | 7 (87.5%) |

Ulster RFP (849 units):

| Code | Units in union | Same winner | Stable |
| --- | --- | --- | --- |
| S | 109 | 80 (73.4%) | 32 (29.4%) |
| E | 32 | 26 (81.3%) | 12 (37.5%) |
| `=` | 128 | 83 (64.8%) | 51 (39.8%) |
| D | 28 | 16 (57.1%) | 13 (46.4%) |
| G | 2 | 1 (50.0%) | 1 (50.0%) |
| R | 132 | 109 (82.6%) | 73 (55.3%) |
| `-` | 242 | 189 (78.1%) | 139 (57.4%) |
| X | 19 | 14 (73.7%) | 11 (57.9%) |
| C | 248 | 185 (74.6%) | 145 (58.5%) |
| B | 30 | 25 (83.3%) | 21 (70.0%) |

Does "D and Q are weakest" hold per unit?

- D: partly. By "same winner" D is the weakest code in Ulster (0.571) and second weakest in Durham (0.688, after C at 0.672). By "stable" D is not the weakest: S and E are lower in Ulster, S and C in Durham. D has only 16 and 28 units, so a few units move it a lot. The D flips are almost all against C (Ulster `C/D` 8 between runs and 19 within runs; the examples below show why).
- S and C are the weakest large codes. S is the least stable in Ulster (0.294) because of blank form rows. C is the least stable code with many units (Durham 58, Ulster 248).
- Q is not a unit label. Q facts come from separate CHECK and XREF calls (`origin` CHECK 4 / XREF 1 / CHECK,XREF 3 in Durham A; 7 / 5 / 3 in Ulster A) and are not in the vote, so they are not in the tables above. Q facts: Durham 8 in A and 8 in B; Ulster 15 and 11. The units they cite: Durham 17 and 16, 10 in both (0.435); Ulster 38 and 27, 23 in both (0.548): these are the live-run figures and I reproduce them. Q facts with exactly the same cited units in both runs: 1 of 8 (Durham), 7 of 15 against 11 (Ulster). Q facts that share at least one unit with a Q fact of the other run: 6 of 8 and 10 of 15. So Q is unstable as a set of units but its facts overlap by two thirds to three quarters; it is a recall question of the checking calls, not a category question.

## 6. Examples: what the confused units are

For each of the five largest between-run pairs (both RFPs together), I read 13 or 14 units (all 21 for `-/S`). Text is from the documents; the label order is run A, run B, with the three votes. In each section the first quote is the definition text that fits one reading, the second the one that fits the other. Definitions are those of `playbooks/definitions.py`; the sentence "A POINT" and "form blanks" are in `playbooks/rfp.md`.

### 6.1 `=/C` (29 units: 7 Durham, 22 Ulster): the second, third or fourth sentence of a contract clause

Units read (13): Durham p10.2, p10.5, p10.6, p10.23, p12.9; Ulster p23.13, p23.19, p24.3, p25.18, p26.7, p27.11, p28.7, p31.23, p32.14. Examples: "The legal counsel shall be limited to attorneys reasonably acceptable to the City Attorney." (A `=`, B `C`), "Such insurers shall be of recognized financial standing, satisfactory to the County." (A `C`, B `=`), "This provision shall survive completion of the Services and/or the expiration or termination of this Agreement." (A `=`, B `C`).

What it is: a sentence in the middle of a contract clause (indemnity, insurance, force majeure, remedies) that adds a detail to the sentence before it. The previous unit is already `C`.

Both fit: the point definition, "A unit that only continues, qualifies, or repeats the point of a unit shortly before it belongs with that unit" (`=`), and the C definition, "keep every clause with an amount, a deadline, a required action, or a risk" (C). Each sentence has a duty or a limit of its own, so each is also a clause. Over all `=`/code units (any code), the final code of the unit is the same either way in 27 of 33 (Ulster) and 11 of 14 (Durham). The disagreement is about the fact boundary: one longer fact or two facts, not about the category.

### 6.2 `-/C` (25 units: 9 Durham, 16 Ulster): a legal sentence that may or may not put a duty on the bidder

Units read (14): Durham p5.15, p5.19, p9.2, p9.17; Ulster p8.5, p18.20, p18.26, p27.6, p29.3, p29.4, p29.7, p29.8, p29.9, p33.15. Examples: "This RFP, any addenda to it, and any attached schedules, constitute the entire RFP." (A `C`, B `-`); "All addenda shall become part of the RFP." (A `-`, B `C`); the numbered drafting prompts of a contract template such as "3. State WHERE the Services shall be performed by the Firm." (A `C`, B `-`); a notice-address block with blanks "[Insert Firm Name]".

What it is: three kinds. Standard legal text with no duty (entire agreement, definitions, addenda are part of the RFP). Contract-template text written for the buyer's staff to fill in (drafting steps, address blanks). And a coverage clause with an amount where one run lost the point.

Both fit: the C definition says "Skip standard legal text that puts no specific duty, cost, limit, or risk on the bidder" (`-`) and also "required terms and conditions" (C). "Standard" and "specific" are not defined, so a one-line legal sentence can be read either way.

### 6.3 `-/S` (21 units, all Ulster): the blank rows of a form

Units read (all 21): Ulster p35.h3, p35.h4, p35.1, p35.h9, p37.9, p39.t1r1, p42.8, and p44.t2r5 to p44.t2r17. Examples: "E-MAIL: ____________", "AUTHORIZED SIGNATURE: ____________", "Insurance Certificate filed on ______ DATE", and the rows of an insurance table that each begin "BIDDER NAME: ______, if a successful bidder, agrees to provide an:" and end in a field name ("Insurance Agency", "Phone Number of Agency", "G/L Aggregate").

What it is: the rows of a form the bidder must fill in and return. 17 of the 21 have a blank line in the text. The runs disagree on whether each row is its own S fact or nothing.

Both fit, and the two texts contradict each other. S definition: "every form, certificate, or signature the package must hold. Write one S fact per required form, so the list works as a submission checklist." The playbook's A POINT paragraph: "Most headings, tables of contents, page furniture, courtesy text, and form blanks state no point." A blank row of a required form is a "form blank" (no point) and also part of "every form ... the package must hold" (S). Within runs this is the biggest single pair: 125 pairs over four runs, 38 and 36 units with a blank line in Ulster A and B.

### 6.4 `C/R` (18 units: 2 Durham, 16 Ulster): "the Firm shall" in the contract's own terms

Units read (14): Durham p12.8, p13.12; Ulster p11.13, p12.2, p19.7, p19.8, p19.15, p19.16, p19.19, p20.12, p20.21, p21.6, p21.18. Examples: "The Firm shall not assign any of its rights, interests, or obligations under this Agreement ... without the prior express written consent" (A `R`, B `C`); "The Firm shall deliver Confidential Information and all copies thereof to the County upon request." (A `R`, B `C`); "The responder(s) agree that they will fully comply with all applicable Federal, State and County policies" (A `R`, B `C`); "The Firm will not in any way be relieved of any responsibility under this Agreement by any subcontract." (A `R`, B `C`).

What it is: an obligation of the winner written as a clause of the sample contract (assignment, confidentiality, representations, independent-contractor wording, compliance with laws). In the whole Ulster confusion table all 16 units are A `R`, B `C` (none the other way), so in the second run the model took the contract section as C more often.

Both fit: C "required terms and conditions ... keep every clause with ... a required action, or a risk"; R "Each "shall", "must", "will provide", or "mandatory" item is one requirement." A "shall" in a clause of the contract is both. The precedence puts C before R, so a tie goes to C, but the votes mostly are not ties. The data in 4 above shows a person's list and a second model split on the same pair.

### 6.5 `-/=` (16 units: 4 Durham, 12 Ulster): a heading, a link or a leftover line

Units read (13): Durham p10.3, p11.24, p17.11, p22.14; Ulster p14.9, p16.4, p17.18, p17.19, p18.18, p18.19, p21.15, p29.2, p45.h3. Examples: "(c) Defense of City." (A `=`, B `-`); "Alternatively, a hard copy of the Plan will be provided upon the Firm's request." (A `-`, B `=`); "The Plan can be viewed at https://..." ; "Notwithstanding any other provision herein to the contrary:"; "AGENCY/COMPANY NAME".

What it is: a heading of a sub-clause, a web address or "hard copy on request" sentence, or a form label. It carries no point of its own, and it sits next to a coded unit.

Both fit: "A unit that only continues, qualifies, or repeats the point of a unit shortly before it belongs with that unit" (`=`) and "Most headings, ... courtesy text ... state no point" (`-`). Cost of the choice: a `=` unit within 3 units of a coded unit is added to that fact (and its source text); a `-` is not. The category does not change.

### 6.6 Next two code/code pairs (below the top five; every unit of them read)

`R/S` (9 units; 8 Durham): "When asked, proposers shall also include their answers to the questions listed in this RFP using the same answering sequence as put forth in the RFP." (A `R`, B `S`), "Where multiple organizations are providing a proposal as a partnership, a single primary proponent must represent the partnership." (A `R`, B `S`), "Verbal communication shall not be effective unless formally confirmed in writing" (A `R`, B `S`), "A pricing sheet template is provided for Proponents to price the implementation activities." (A `R`, B `S`). These are rules about how the proposal is organised or how the process runs. Both fit: S "volume structure and section order" and "every form ... the package must hold" against R "something the bidder's ... proposal must do or include". The definitions even point at each other ("R is about content; how the proposal is packaged and delivered is an S fact" and "S is about the package; what a section or an answer must say is an R fact"), which is clear for a table of required forms and unclear for a rule about the form of answers.

`C/D` (9 units; 8 Ulster): "The Impacted Party shall give written notice within thirty (30) days of the Force Majeure Event" (A `D`, B `C`); "Accounting for and refunding to the County within ten (10) days, any unearned ... funds" (A `C`, B `D`); "Contractor agrees to notify the City within five (5) business days" (A `D`, B `C`). A contract duty with a time limit. Both fit: D "Also every relative deadline, for example "within 5 working days of receipt" or "within ten days of award"" and C "keep every clause with an amount, a deadline, a required action, or a risk". Both definitions name a deadline. The precedence gives D the tie, but a vote of C, D, C goes to C.

## 7. The options, with measured effect and cost

All agreement figures below are run A against run B, over all units, with the votes mapped first and the vote taken again on the mapped labels (ties by the precedence). Mapping the winners instead gives nearly the same figures (within 0.4 points). Raw agreement: Durham 0.9056, Ulster 0.8575.

### (a) Merge the most-confused codes

| Codes treated as one | Durham agreement | Durham without both-`-` | Ulster agreement | Ulster without both-`-` |
| --- | --- | --- | --- | --- |
| none (raw) | 0.9056 | 0.8781 | 0.8575 | 0.8167 |
| C+R | 0.9126 | 0.8871 | 0.8740 | 0.8379 |
| R+S | 0.9196 | 0.8962 | 0.8587 | 0.8182 |
| C+D | 0.9073 | 0.8804 | 0.8657 | 0.8273 |
| C+R+S | 0.9248 | 0.9029 | 0.8775 | 0.8424 |
| C+R+S+D | 0.9266 | 0.9052 | 0.8893 | 0.8576 |
| every code one "point" code (`=` and `-` kept) | 0.9423 | 0.9255 | 0.8999 | 0.8712 |

- Merging one pair buys 0.1 to 1.7 points; three codes (C+R+S) buy 1.9 and 2.0. Even merging every code gives 0.942 and 0.900.
- Within-run split units fall as well: Durham A 116 to 101 and Ulster A 228 to 197 with C+R+S+D merged.
- The remaining loss is `-` and `=` against a code. A merge cannot touch it.

Cost, from the code:

- Where codes are used: the vote precedence (`playbooks/definitions.py`, `extract/label.py`); `text/modal.py` (`BINDS_BIDDER` holds R, S, G, C, X: mandatory and desirable are read for these only); the summary sections (`summaries/sections.py`: C is the contract section "Contract terms and risks", R is the section "Requirements", S and D feed "Submission instructions" and "Key dates"); the overview lists (`ledger/listing.py`: B, G, X, S, E, D lists; C and R have no list there); the facts page category toggles (`web/src/lib/categories.ts`, `web/src/facts/FilterBar.tsx`, `FactsPage.tsx`) and the chat search filter `category` (`chat/search.py`); `eval score` (`eval/score.py`: "same code" recall); the label files and their scorer (`eval/label_score.py`); the playbook headers of seven playbooks and the prompt snapshot test (`tests/test_prompt_snapshot.py`, `tests/fixtures/prompts/`). DECISIONS 2.20 lists the places a code touches.
- C+R: the two summary sections have to become one or be split by something other than the code (their rows differ: insurance, liability, termination against scope, deliverables, staffing). The bid manager "must not miss ... a risky contract term" (`playbooks/rfp.md`, THE READER): contract risk would be mixed into a list of 100+ requirements; the `risk` and `post-award` flags could carry part of the separation but they are flags voted at 2 of 3 and are less stable than the code. For a bid writer the compliance matrix is R; contract clauses are not matrix rows. `eval score` same-code recall would rise: Ulster's 0.64 is mostly R (reference) against C (extractor), and the reference lists would have to be recoded or read with C and R as alternates.
- R+S: the writer's submission checklist (S: one fact per required form) would be mixed with content requirements; the Submission section would lose its list of forms.
- C+D: the key-dates section would hold contract deadlines, or contract duties lose their deadline. This is not worth doing as a merge; it is a rule question (below).
- Codes are in stored results: facts and ledgers carry the old code. A merge needs a pipeline version bump and a rebuild; stored results under another version are not reused (DECISIONS 3.11).

### (b) Make "is this a point" the stable answer and treat the category as a tag

Agreement on the label, with the category removed:

| What is compared | Durham | Ulster |
| --- | --- | --- |
| Three classes: point (any code), `=`, `-` | 0.9423 (539 of 572); without both-`-`: 0.9255 | 0.8999 (764 of 849); without both-`-`: 0.8712 |
| Two classes: point against everything else (`=` and `-` as one) | 0.9528 | 0.9176 |
| Two classes: part of a fact (a code or `=`) against `-` | 0.9703 | 0.9376 |
| Raw label for comparison | 0.9056 | 0.8575 |

- Of the units that differ, 31 of 54 (Durham) and 86 of 121 (Ulster) still differ in the three classes (winners mapped). So point, continuation, none is itself not stable: about 0.94 and 0.90.
- The category adds only 3.7 points (Durham) and 4.2 points (Ulster) of disagreement on top of the three classes. The category is not the main problem: the existence and extent of facts is.
- If the category were set by a separate step only for units that a point step has already chosen, the facts (their IDs are the unit) would be as stable as the point step: 0.94 and 0.90. They would not reach the 0.97 target either.

Cost, from the code:

- A fact exists where `group()` (`extract/facts.py`) finds a coded unit; the point decision and the category are one answer today. Splitting them is a change in `extract/label.py` (`label_task`, `parse_labels`, `_vote_unit`) and `extract/pipeline.py`, a new call or a new column, and a version bump.
- The category would still drive every use listed under (a) (summaries, modal flags, filters, the chat `category` filter, the same-code score and the label scorer). With the category as an unstable tag, those uses would show the 0.90 noise on the category, which is where they are today. The gain is only that facts would not appear and disappear.
- The label files and `eval labels` already score "point at all" apart from the category (`eval/label_score.py`), so the measurement exists. The provisional figures (docs/unit-labels.md) are 0.88 to 0.93 precision and 0.97 to 1.00 recall on the units where the reference and the second annotator agree. They flatter the extractor.

### (c) Sharpen definitions

No prompt text is proposed here. For each group below: the kind of unit that recurs, the rule in general terms, and an upper bound. The upper bound is run-to-run agreement if the runs agreed on every unit of that pair and nothing else changed, taken cumulatively in order. It is a ceiling, not a forecast.

| Pair | Units (between runs) | The recurring kind of unit | A rule that could separate it, in general terms |
| --- | --- | --- | --- |
| `-/S` | 21 (Ulster); 125 split pairs over four runs | blank rows of a form the bidder fills in | The required form is one point, made once, at the unit that names it. The rows and blanks of that form are never points of their own. The two sentences that disagree now (the S definition "one S fact per required form" and the "form blanks state no point" sentence) say this in one rule. |
| `=/C` | 29 | later sentences of a contract clause | A sentence that only gives a procedure, an exception, a duration or a consequence for the duty of the sentence before it continues it; a sentence that starts a new duty does not. This is a fact-boundary rule, not a category rule. |
| `-/C` | 25 | standard legal sentences; contract-template text for the buyer's staff | A unit that only says how the document is read, defines a term or describes the contract form is `-`; a unit that gives the bidder a duty, cost, limit or risk is a point. A prompt to the person drafting a contract is not a bidder duty. |
| `C/R` | 18 | "shall" duties written as clauses of the contract | Decide by the section the unit is in: a duty inside the contract's own terms is a contract term; a duty about the work, the staff or what the proposal must contain is a requirement. Needs the reader to know where the contract section starts. |
| `R/S` | 9 | rules about how an answer or the proposal is organised or how the process is run | Content of the answer is a requirement; the order, structure, signatures and delivery of what is handed in are submission. Process conduct that is neither is no point. |
| `C/D` | 9 | contract duties with a time limit | A time limit that is only a detail of a duty stays with the duty (contract); a unit is a date when the date or deadline is itself what the unit states. This changes today's D definition, which names "every relative deadline". The owner has to decide whether the key-dates list should hold contract deadlines (a bid writer's calendar might want them). |
| `-/=` | 16 | headings, web addresses, "hard copy on request", form labels | A unit that has no point and does not complete the sentence before it is `-`; a unit that completes it is `=`. Low value: the category and the facts barely change. |

Ceiling of run-to-run agreement if the pairs were fixed in this order (cumulative, Durham: 0.9056 now; Ulster: 0.8575 now):

- Durham: `-/C` 0.921, `R/S` 0.935, `=/C` 0.948, `B/R` 0.956, `=/R` 0.965, `-/=` 0.972.
- Ulster: `=/C` 0.883, `-/S` 0.908, `-/C` 0.927, `C/R` 0.946, `-/=` 0.960, `C/D` 0.969.
- The 0.97 target needs about six pairs of rules to work perfectly. That is unlikely from definitions alone: the votes would also have to be unanimous.
- The two RFPs have different top pairs. Only `=/C` and `-/C` are in both. Rules written for the pairs of one document risk the overfit that DECISIONS 0.4 and 0.5 warn about.

Cost: a definition change is a change of prompt bytes (the snapshot test `tests/test_prompt_snapshot.py`, version bump, rebuild of stored results), measured against the label set and against the 0.90 noise (DECISIONS 0.6): the split counts of the two runs of one RFP already differ by 13% to 29% (116 and 103; 228 and 294), so a small gain cannot be seen on one run pair. Sharpening has the smallest downstream cost: codes, sections, filters and `eval score` keep their meaning. The risk is on the playbook side: a sharper rule for one code moves units to the neighbour code (C/R and C/D are linked: a rule that moves deadlines out of D moves them into C).

## What this does not show

- Two RFPs only, and both were used while the prompts were developed. Their top pairs differ. A new document type may show other pairs.
- No human labels. The label files hold a hand-written list and a second model; the `human` column is empty. Section 4 is a plausibility check on the overlap, with 9 and 12 disagreeing units. It is not an error rate.
- One pair of runs per document. The run-to-run difference of the same pair is itself noisy: Ulster B has 294 split units against 228 in A, with no change in code or settings. A second pair of runs could give other counts for each pair of labels. No spread was measured.
- The between-run pair counts are of units, and a contract clause of 5 sentences moves 5 units together. The effective number of independent cases is lower than the counts.
- Votes hold the main code only. A second code after `+` (`also`) is not in the votes, so the overlap that the model itself marked as a double point is not counted here.
- The ceilings in (c) and the merges in (a) assume the other votes stay as they are. A changed definition changes the votes of every unit, not only the units of the pair.
- The calls and deal notes have one run each, so only within-run splits were measured for them.

## Decision needed

The owner chooses whether the next step is to merge categories, to sharpen their definitions, or to model the point decision apart from the category. The data show that most of the disagreement is whether a unit is a point or part of a fact (0.94 and 0.90 even with no category), and the code-against-code part sits mostly in C/R, R/S and C/D; none of the three options alone reaches 0.97. Any prompt change must then be measured against the label set (once a person has labelled it) and against the 0.90 run-to-run noise on more than one pair of runs.
