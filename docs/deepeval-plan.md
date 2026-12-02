# Plan: run every eval under DeepEval

Written 2026-12-01. Not started. Built against `main` (10da633), not `feature/compliance-matrix-todo`: that branch is 25 commits
behind and still has the old `deepeval_suite.py`, `golden.py` and goldset, which `main` deleted.

## What this reverses

- **17.16** (2026-11-30) removed DeepEval along with goldset. The reasons were goldset's: a reference written by the same model,
  1,300 to 1,600 calls per RFP, never run live. None of them is about DeepEval as a runner. This plan brings DeepEval back
  **without** goldset and adds a DECISIONS entry that supersedes the DeepEval half of 17.16.
- **Rejected 19, "DeepEval with its own matcher"**, still holds. Every DeepEval metric calls the existing scorer on one item, as
  `ReferenceFound` called `score.score` (12.8). DeepEval reports. It never judges in a second way.
- **12.9**: precision graded by a model is untrusted until it is checked against hand labels. So phase 1 has **no GEval or other
  judged metric**, and no eval spends tokens it does not spend today.

## The evals on `main`, and how each fits

| Eval | Model? | One result per | DeepEval shape | Fit |
| --- | --- | --- | --- | --- |
| `eval score` (`score.py`): reference recall by source ID | no | reference fact | `LLMTestCase` per reference fact; `ReferenceFound` metric (restore from git 2dc4d27, without `same_fact`) | good |
| `eval labels` (`label_score.py`): precision and recall on the unit sample | no | sampled unit | `LLMTestCase` per reviewed unit; `UnitLabel` metric: does the extractor's label agree with `human` (PROVISIONAL rows tagged, not failed) | per unit good; the P/R tables are aggregates DeepEval does not compute, so `label_score.report` stays |
| `eval bid` (`bid_eval.py`): relations, applied, groups, sides | no | key item | one case per key relation / group / side; one case listing extras | good |
| matrix (`matrix_score.py`, `evals/matrix/`) | no | reference requirement | one case per requirement (found by shared unit), one case listing extra rows | good |
| `eval chat` (`chat_eval.py`) | **yes**, runs the agent | case × repeat | `ConversationalTestCase` per case and repeat, built from the stored results in `_chateval/<run>/`; `ChatChecks` metric whose reason is `check()`'s failure list; messages, stops, calls and cost in `metadata` | good, if the run stays in `chat_eval.run` and DeepEval only scores what it stored |
| `eval stability` (`stability.py`) | no | pair of runs | three agreement ratios, nothing per case | poor: stays a CLI command (or one test with a threshold, if you want it in the suite) |
| `eval label-annotate` (`annotate.py`) | yes | — | not an eval, it labels the sample | stays as is |

## Shape

- `src/fact_extractor/eval/deepeval/`: one module per eval with `cases_from_*(…)` (stored outputs to test cases, no model) and
  its metric. Every metric rebuilds the one item and asks the existing scorer, so the two cannot disagree.
- `evals/` stays the DeepEval test directory, outside `testpaths`, so `uv run pytest` does not collect it:
  `evals/conftest.py` (telemetry opted out before import, `apply_dotenv`, inputs from env vars, a missing one skips) and
  `evals/test_score.py`, `test_labels.py`, `test_bid.py`, `test_matrix.py`, `test_chat.py`.
- Run: `OPENAI_API_KEY= deepeval test run evals/test_labels.py` and so on. Chat stays two steps: `fact-extractor eval chat …`
  (spends tokens, stores results), then `deepeval test run evals/test_chat.py` (no model).
- The scorers and their CLI reports stay the source of truth. They also give the aggregate tables DeepEval does not.

## Steps

1. **Settle the open questions below.** Most of all: is Confident AI (the hosted dashboard) in scope?
2. **Scaffolding.** `deepeval` back into the `evals` extra; mypy overrides for `deepeval.*` and the metric module (both are in
   git 2dc4d27); the layer test allows `eval` to import `deepeval`; `DEEPEVAL_TELEMETRY_OPT_OUT=1` in `.env.example`.
3. **`score`**: restore `reference_cases` and `ReferenceFound`; drop `same_fact` and `judge_model`.
4. **`labels`**: `UnitLabel`, with the continuation rule taken from `label_score`, not written again.
5. **`matrix`**, then **`bid`**.
6. **`chat`**: a reader for a stored `_chateval` run, `ChatChecks`, and per-repeat cases so `--repeat 5` still shows 5.
7. **Parity tests** in `tests/eval/` (offline, fixtures only): for each eval, the DeepEval pass count equals the scorer's figure
   on the same input. This is the gate. Nothing in the CLI changes before it passes.
8. **Docs and cleanup**: a DECISIONS entry (superseding the DeepEval half of 17.16), README "Evals", `docs/unit-labels.md`,
   `evals/matrix/README.md`; delete whatever the change makes obsolete.

Cost: zero model calls for the whole plan. Step 6 scores stored chat results. A live chat run is only needed to check it on real
output, and that is asked for first.

## Open questions

1. **What should DeepEval give you?** A standard runner with per-case pass/fail and reasons, which this plan delivers? Or the
   Confident AI dashboard? That one uploads test cases, meaning RFP text, facts and chat transcripts, to a third party, and needs
   its own decision. Or judged metrics? Those are blocked by 12.9 until a judge is checked against the human labels.
2. **Do the CLI reports stay?** The recommendation is yes. DeepEval adds a runner and does not replace the P/R and confusion
   tables. "Switch" could also mean the CLI commands become thin wrappers around `deepeval test run`.
3. **`stability`**: leave it as a CLI command, or add one thresholded test?
4. **Chat reply checks** are regexes today. Should a GEval reply metric come later, as a phase 2 gated on agreement with hand
   labels?
