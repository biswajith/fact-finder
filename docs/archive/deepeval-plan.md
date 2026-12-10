Archived 2026-12-10: not adopted; DeepEval was removed (DECISIONS 12.13), evaluation uses the unit label set (docs/unit-labels.md).

# Plan: run every eval under DeepEval

Written 2026-12-01, reviewed against the code the same day. Not started. Built against `main` (10da633), not
`feature/compliance-matrix-todo`. That branch is 25 commits behind `main` and still has the old `deepeval_suite.py`, `golden.py`
and goldset, which `main` deleted. It is also 9 commits ahead: it changes `eval/chat_eval.py` (a `matrix` expectation) and the
matrix model and service. So the chat and matrix steps below wait for that branch to merge, or are rebased over it.

Sources: a path with a line is on `main`, relative to `src/fact_extractor/` unless it starts with `docs/`, `tests/` or `evals/`.
`deepeval/…` is the installed package, version 4.3.4 (`uv.lock`), under `.venv/lib/python3.13/site-packages/`.

## What this reverses

- **12.13** (2026-11-30) removed DeepEval along with goldset. The reasons were goldset's: a reference written by the same model,
  1,300 to 1,600 calls per RFP, never run live. None of them is about DeepEval as a runner. This plan brings DeepEval back
  **without** goldset and adds a DECISIONS entry that supersedes the DeepEval half of 12.13.
- **R18, "DeepEval with its own matcher"**, still holds. Where the stored outputs allow it, a DeepEval metric rebuilds one
  item and calls the existing scorer, as `ReferenceFound` called `score.score` (12.6). Where they do not (chat, see below), it
  reads the verdict the scorer stored. DeepEval reports. It never judges in a second way.
- **12.9**: a model's grading is untrusted until it is checked against hand labels. So the plan has two phases. Phase 1 runs
  the existing checks under DeepEval with no model calls. Phase 2 adds model-graded metrics, and each one reports as
  **advisory** (it never fails a run) until a person has checked it on a sample and it agrees well enough.
- **12.4 and rejected 18** still hold too: a yes/no judge was inconsistent and was replaced by three verdicts. So a graded
  metric here has three bands, not two (phase 2).

Scope agreed 2026-12-01: phase 1 (runner and reports) and phase 2 (model-graded metrics). The Confident AI dashboard is out:
nothing is uploaded.

## The evals on `main`, and how each fits

| Eval | Model? | One result per | DeepEval shape | Fit |
| --- | --- | --- | --- | --- |
| `eval score` (`eval/score.py:96`): reference recall by source ID | no | reference fact | `LLMTestCase` per reference fact; `ReferenceFound` metric, restored from `880f7a7^:src/fact_extractor/eval/deepeval_suite.py` | good |
| `eval labels` (`eval/label_score.py:155`): precision and recall on the unit sample | no | sampled unit | `LLMTestCase` per reviewed unit; `UnitLabel` metric (rule below) | per unit good, **but there are no cases today**: the `human` column of both label files is empty (GOAL.md, "Where it stands") |
| `eval bid` (`eval/bid_eval.py:181`): relations, applied, groups, sides | no | key item | one case per key relation, key group and speaker; one case each for the figures that only exist over the whole key (below) | fair |
| matrix (`eval/matrix_score.py:89`; run by the script `evals/matrix/score.py`, it is not a CLI command) | no | reference requirement, block, outline part | one case per requirement, per block and per outline part; one case each for extra rows and for outside rules that became rows | good |
| `eval chat` (`eval/chat_eval.py:527`) | **yes**, runs the agent | case × repeat | `ConversationalTestCase` per stored result; `ChatChecks` metric that reads the stored verdict | good, with the limits below |
| `eval stability` (`eval/stability.py`) | no | pair of runs | three agreement ratios, nothing per case | poor: stays a CLI command |
| `eval label-annotate` (`eval/annotate.py`) | yes | none | not an eval, it labels the sample | stays as is |

What each row needs, from the code:

- **`score`.** `ReferenceFound` scores 1.0 found under the reference code or an alternate, 0.5 found under another code, 0.0
  missed, with threshold 1.0. So the DeepEval pass count is the scorer's `same_code` total, not its `found` total
  (`eval/score.py:111-113`). Measured before removal: 80 passed, `score` reported 80 same code and 83 found (12.8).
- **`labels`.** `label_score` has no per-unit verdict, only counts. The rule for one unit, read off the scorer so the two agree:
  build a `Figures` with `label_score.add` for that unit alone (`eval/label_score.py:127`). The unit passes when the yardstick
  is `=` and the extractor calls it a point, or when the yardstick is anything else and the unit lands on the diagonal of
  `confusion` (`eval/label_score.py:117-124`; "no point" on both sides is on the diagonal). The prediction comes from
  `label_score.predictions` over the whole `labels.json` in document order, because the continuation rule needs the units
  before (`eval/label_score.py:47-61`). `labels.json` rows hold `id`, `label` and `also` (`eval/label_run.py:34-44`). A sampled
  unit the run has no label for is left out, as the scorer leaves it out (`eval/label_score.py:158`), and is listed in one
  case that always passes. PROVISIONAL rows are not test cases: nobody has checked them, and a pass or fail on them would
  read as a result. They stay in `label_score.report`.
- **`bid`.** `score` needs the stored bid on disk and a key file. No key file is in the repo, so both come from env vars. One
  key relation, one key group or one speaker can be scored alone by calling `score_relations`, `score_groups` or `score_sides`
  with that one item (`eval/bid_eval.py:71`, `:155`, `:171`). Three figures cannot: `extra` relations
  (`eval/bid_eval.py:88-89`), `wrong` groups (`:168`) and all of `applied`, which only returns counts (`:130-131`). Each is one
  case built from the full-key score. A per-fact `applied` case would need `score_applied` to return the fact IDs; that is a
  scorer change and is not in this plan.
- **matrix.** Per requirement there are two results, a row exists (`found`, `not_in_matrix`, `missed`) and the place is right
  (`eval/matrix_score.py:98-134`). They are two metrics on one case. Blocks (`:137`) and outline parts with their limits (`:150`)
  get cases too, or the suite shows less than `report` does. The view is built from the stored bid with a scripted model
  (`evals/matrix/score.py`), so there is no model call.
- **`chat`.** `results.json` holds, per result: `case`, `kind`, `passed`, `failed`, `messages`, `plans_waited`, `questions`,
  `routed`, `llm_calls`, `tools`, `seconds`, `cost_usd`, `error`, `turns` (`customer`, `assistant`, `status`) and `changes`
  (`eval/chat_eval.py:98-117`). That is enough to build the conversation. It is not enough to score it again: `check` needs
  the ledger (`eval/chat_eval.py:460`), and the copy of the bid is deleted when the conversation ends (`:505`). So `ChatChecks`
  reads `passed` and `failed` as stored. It cannot disagree with the scorer, and it cannot re-check it either. Also missing
  from `results.json`: the repeat number (today it is only the order of the list, `:547`, and the log folder name, `:517`),
  the cases file, the expectations, the model and the approval setting. Step 6 adds the repeat number and a `run.json`.

## DeepEval 4.3.4: what the plan relies on

Read from the installed package, not from memory.

| Point | What the code does | Consequence |
| --- | --- | --- |
| Advisory metric | A metric with `flaky=True` never decides a test case's pass or fail (`deepeval/test_run/api.py:86`); `GEval` and `ConversationalGEval` take `flaky` (`deepeval/metrics/g_eval/g_eval.py:69`). `strict_mode` is something else: it forces the threshold to 1 (`g_eval.py:91`) | advisory means `flaky=True`, not `strict_mode` off. Its score and reason are still in the report |
| A case needs a real verdict | `assert_test` refuses a case with no non-flaky metric that has a threshold (`deepeval/metrics/utils/metrics.py:38`) | a graded metric always rides on a case that has its exact metric. No test holds a graded metric alone |
| Failing | `assert_test` raises when a non-flaky metric fails (`deepeval/evaluate/evaluate.py:163`) | the exact checks fail the run, as in phase 1 |
| Conversations | `ConversationalTestCase(turns=[Turn(role="user" or "assistant", content=...)], name, tags, metadata, context)` (`deepeval/test_case/conversational_test_case.py:65`, `:224`). Its metrics must be `BaseConversationalMetric` (`deepeval/metrics/base_metric.py:206`) | `ChatChecks` subclasses `BaseConversationalMetric`, the other exact metrics `BaseMetric`. A custom metric sets `score`, `reason`, `success`, `threshold`, `async_mode = False`, and has `measure`, `a_measure`, `is_successful`, `__name__` |
| GEval calls | With `criteria` only, every metric instance first asks the model to write its evaluation steps, then scores (`g_eval.py:186`, `:320`). The old suite built a new instance per case | fixed `evaluation_steps` in code: one call per case, and every case is judged by the same steps |
| Skips | A module-level `pytest.skip` collects no tests, so pytest exits 5 and `deepeval test run` passes that on (`deepeval/cli/test/command.py:196`). An empty `parametrize` list gives one skipped test and exit 0. Both checked with pytest | a missing input exits 5 with the reason printed: treat 5 as "not run", not as a failure. An empty case list must fail loudly, or zero cases reads as a pass |
| The pytest plugin | DeepEval registers a `pytest11` plugin, so it loads in every `uv run pytest` session once installed (checked). Importing `deepeval` also loads `.env` into the process (`deepeval/config/settings.py:257`) | `addopts = "-p no:deepeval"` in pyproject; `deepeval test run` passes `-p deepeval` itself (`command.py:175`), which turns it back on (checked). `DEEPEVAL_DISABLE_DOTENV=1` beside the telemetry opt-out |
| Files it writes | `.deepeval/` and its cache and temp files in the working directory | the `.gitignore` lines that 880f7a7 removed come back |
| The judge's model | `gpt-6-luna` and `gpt-6-sol` are in DeepEval's table; `gpt-6.2-sol` is not (`deepeval/models/llms/constants.py:538-558`), so it would be sent `temperature=0` | the judge is a `DeepEvalBaseLLM` of our own (phase 2) |

## Shape

- `src/fact_extractor/eval/deepeval/`: one module per eval with `cases_from_*(…)` (stored outputs to test cases, no model) and
  its metric. The mypy override is per module and as narrow as the old one (`880f7a7^:pyproject.toml:88-98`). No module writes
  `Any`, `cast` or `type: ignore`, and none reads the environment (`tests/architecture/test_layers.py:80-121`).
- `evals/` stays the DeepEval test directory, outside `testpaths`, so `uv run pytest` does not collect it:
  `evals/conftest.py` (telemetry opted out and dotenv disabled before import, `apply_dotenv`, inputs from env vars) and
  `evals/test_score.py`, `test_labels.py`, `test_bid.py`, `test_matrix.py`, `test_chat.py`. The env vars are read in
  `evals/conftest.py`, which is outside the package, so the "environment only in `settings.py`" test still holds.
- Run: `OPENAI_API_KEY= deepeval test run evals/test_labels.py` and so on. Chat stays two steps: `fact-extractor eval chat …`
  (spends tokens, stores results), then `deepeval test run evals/test_chat.py` (no model).
- No model in phase 1 by construction: no graded metric is built unless `EVAL_JUDGE=1`, and no phase 1 module imports `llm`.
- The scorers and their CLI reports stay the source of truth. They also give the aggregate tables DeepEval does not.

## Steps

1. **Settle the open questions below** that block phase 1: 1, 2 and 5.
2. **Scaffolding.** `deepeval` back into the `evals` extra; the mypy overrides; `addopts = "-p no:deepeval"`;
   `DEEPEVAL_TELEMETRY_OPT_OUT=1` and `DEEPEVAL_DISABLE_DOTENV=1` in `.env.example` and at the top of `evals/conftest.py` and
   `tests/conftest.py`; the `.gitignore` lines. The layer test needs no change: it has no rule about `deepeval`
   (`tests/architecture/test_layers.py:68-77`). Check after this step that `uv run pytest` and `uv run mypy` are as before.
3. **`score`**: restore `reference_cases` and `ReferenceFound` from 880f7a7^. Leave `same_fact` and `judge_model` out until
   phase 2.
4. **`labels`**: `UnitLabel` by the rule above. Until a person fills `human`, the suite has no cases and says so.
5. **`matrix`**, then **`bid`**.
6. **`chat`**: add `repeat` to `Result` and write `run.json` beside `results.json` (cases file, bid, model, approval setting,
   repeat). Then a reader for a stored `_chateval` run and `ChatChecks`, one case per result, so `--repeat 5` shows 5. The
   reader refuses a `results.json` without `repeat`, so an old run is not read by position.
7. **Parity tests** in `tests/eval/` (offline, fixtures only). This is the gate. Nothing in the CLI changes before it passes.

   | Eval | DeepEval passes must equal |
   | --- | --- |
   | `score` | the sum of `same_code` over `by_category`; cases with score at least 0.5 equal the sum of `found` |
   | `labels` | the diagonal of `reviewed.confusion`, plus the yardstick `=` units the extractor calls a point |
   | `bid` | `relations.right`, `groups.found`, `sides.right`; the whole-key cases pass when `extra`, `wrong` and `not_replaced` are 0 |
   | matrix | `len(found)` and `len(place_right)` for the two metrics; `blocks_found` less `kind_wrong`; `parts_found` less `limit_wrong` |
   | `chat` | the count of `passed` results, from a scripted `chat_eval.run` |

8. **Docs and cleanup**: a DECISIONS entry (superseding the DeepEval half of 12.13, and marking 12.6 as back), GOAL.md (its
   opening says DeepEval was removed), README "Evals", `docs/unit-labels.md`, `evals/matrix/README.md`. Delete what the change
   makes obsolete: `evals/matrix/score.py` if `test_matrix.py` replaces it (open question 5).

Cost of phase 1: zero model calls. Step 6 scores stored chat results. No stored `_chateval` run is on this machine, so the
only real-output check is a live chat run, and that is asked for first.

## Phase 2: model-graded metrics

The exact checks stay, and they decide pass or fail. A graded metric looks at what the exact checks cannot see: wording and
values.

| Metric | Eval | Question it answers | What the exact check misses | Calls per run |
| --- | --- | --- | --- | --- |
| `same_fact` (GEval, criteria from 880f7a7^, as fixed steps) | `score` | Does the found fact say what the reference fact says, with every date, amount, count and party right? | `score` matches by source ID only and never compares values (12.2, 16.2) | one per found reference fact: 83 on the Ulster contract list (12.8), at most 467 on the three Ulster lists, at most 238 on the Durham draft |
| `reply_answers` (ConversationalGEval) | `chat` | Does the last reply answer what the customer asked, and does what it says it changed match the stored `changes`? | the `answer` regexes check that words are present, not that the reply answers | one per stored result: 34 for `evals/chat/durham.yaml`, 170 with `--repeat 5`; 8 more per repeat for `durham-links.yaml` |
| `row_answer` (GEval) | matrix | Does a row's answer and comment address the requirement it is placed against? | `matrix_score` matches rows by unit, not by what the answer says | one per answered row. On `main` only a person answers a row (`api/matrix.py:102`, `matrix/service.py:232`), so a fresh bid has none |

Limits of the three, from what is stored:

- `reply_answers` cannot say whether a value in the reply is right, or whether something was invented: the judge sees the turns
  and `changes`, not the facts or the tool results. Those are only in the session logs under `logs/<case>.<n>/`
  (`eval/chat_eval.py:517`). Reading them is a later step, if wanted.
- `row_answer` on `main` grades what a person typed, not the product. It becomes useful when the chat answers rows, which is
  on `feature/compliance-matrix-todo`. It is last, and it can be dropped (open question 6).
- The cost of the chat run itself is separate and larger: every conversation is several calls of the chat model
  (`Result.llm_calls`).

The `labels` eval gets no graded metric: its yardstick is a person's label, and a model there would only be a second annotator,
which `label-annotate` already is.

**Three bands.** Each graded metric uses GEval's `rubric` with three score bands: same, partly, different. The threshold is the
lower edge of the top band, so "partly" does not pass, and the report gives the count of each band, as 12.4 gave recall with
and without partials. The steps and the bands are general. They hold no example from the test RFPs (rejected 17).

**The judge model.** It must not be the extractor's model; same-model grading was one reason 17.16 removed goldset.
`Settings` gets `judge_model` from `FACT_EXTRACTOR_JUDGE_MODEL`, falling back to `annotator_model`. `annotator_model` is empty
by default and then means the extraction model (`settings.py:40`), so with neither set the judge refuses to run. That is
intended. The judge is a `DeepEvalBaseLLM` in `eval/deepeval/judge.py` that wraps the project's own `llm` client: `a_generate`
and `generate` take the prompt and a pydantic `schema` and return an instance of it, `get_model_name` and `load_model`
complete the contract. Every call goes through `Logged` and a `CallLog`, because DeepEval reports no cost for a model it does
not know. `llm` stays the only package that imports `openai`. A model that is not in `llm/cost.py` gets its price added first.

**Trusting a metric (the 12.9 gate).** For each metric:

1. Run it on one RFP or one chat run. This spends tokens, so ask first and give the estimate from the table.
2. `fact-extractor eval judge-sample` writes a sheet: 60 judge passes and 60 judge fails, drawn at random with a fixed seed
   within each group. Where a group has fewer than 60, all of it. Each line has the inputs and a `human` column. The verdict and
   the reason are **not** on the sheet; they stay in a file beside it. `label-review` hides the extractor's label for the same
   reason: it pulls the reviewer towards it.
3. A person fills in `human` with one of the three bands. `eval judge-agree` reports, each with its count and a 95% interval:
   - false passes: judge passes the person does not pass, over the judge passes on the sheet;
   - false fails: judge fails the person passes, over the judge fails on the sheet;
   - agreement and Cohen's kappa, with the two groups weighted back to their share of the whole run. The sheet is half fails
     and the run is not, so a plain count over the sheet would be wrong.
4. The judge is run a second time on the sheet's rows (at most 120 calls). A judge that changes its own verdict on more than
   5% of them is not gated, whatever its agreement with the person.
5. The metric becomes blocking (`flaky=False`) only when agreement is at least 90%, false passes are at most 5%, and step 4
   holds. Until then it stays advisory: `flaky=True`, its score, band and reason in the report, and no effect on the run.
   The sheets go in `evals/judge/` and are committed, like the unit labels.
6. The gate is for one judge model, one set of steps and bands, and one threshold. The sheet records a hash of them. Change
   any of the three and the metric is advisory again until a new sheet passes. A threshold is not tuned on the sheet that
   then gates it.

What the sample can show: with no false pass among 60 judge passes, the 95% upper bound on the false-pass rate is 5%. With 25
passes, as on a sheet of 50, it is 11%, so 50 verdicts could not show the 5% the gate asks for. Judge fails may be rare, so
the false-fail figure will often rest on a handful of rows. It is reported, not gated.

**Steps of phase 2** (after phase 1's parity gate):

9. `Settings.judge_model`, `judge.py` and an offline test with a scripted client. `.env.example` and the README table.
10. `judge-sample` and `judge-agree`, tested offline on a made-up sheet.
11. `same_fact` on `score`, then run it and check it (the gate above).
12. `reply_answers` on `chat`, then run it and check it.
13. `row_answer` on the matrix, then run it and check it.
14. Docs: a DECISIONS entry per metric with the measured agreement, and the README.

Cost of phase 2, per metric: the first run (the table), at most 120 more calls for step 4, and about an hour of a person's time
per sheet of 120. After that, one call per case on every eval run that turns it on (`EVAL_JUDGE=1`); `deepeval test run -c`
reuses the verdicts of cases that have not changed. Each live run is asked for first.

## Open questions

1. **Do the CLI reports stay?** The recommendation is yes. DeepEval adds a runner and does not replace the P/R and confusion
   tables.
2. **`stability`**: leave it as a CLI command, or add one thresholded test?
3. **The gate's numbers** (90% agreement, at most 5% false passes, 60 and 60 verdicts per metric) are starting values. A
   cheaper sheet is possible, but then the 5% has to go up: see "What the sample can show".
4. **Which judge model?** It must differ from the extractor's model. The annotator model (`gpt-6.2-sol` in
   `docs/unit-labels.md`) is the default, but GOAL.md says it is from the same model family as the extractor, so its errors
   may follow the extractor's. A model from another family would be a stronger check.
5. **`eval score` is due to be retired** with the hand-written lists once the label set covers them (GOAL.md, next step 7).
   `ReferenceFound` and `same_fact` are built on it. Build them anyway, or start with `labels` and the matrix? Also: does
   `evals/test_matrix.py` replace the script `evals/matrix/score.py`, or do both stay?
6. **Is `row_answer` wanted now?** On `main` it has nothing to grade but what a person typed.
7. **`labels` has no cases** until a person fills the `human` column (about 172 rows, GOAL.md). Build `UnitLabel` now and let it
   report "no reviewed units", or wait for the labels?
