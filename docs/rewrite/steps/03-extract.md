# Step 2: `extract/`, the per-document pipeline

Goal: replace `units.py`, `xref.py`, `validate.py`, `speakers.py`, `classify.py` and
the extraction halves of `bid.py` and `results.py`. Extraction must send
byte-identical prompts and keep the same output schema, so quality can only move by
sampling noise.

## Shape

```
extract/
  calls.py     CallSpec(purpose, system, task, units, max_tokens, effort) and Executor
  label.py     LABEL prompt build, parse, vote (codes, '=' '-' '?', 'X+D', flags, key=value)
  state.py     STATE prompt, parse, figure-check against units (normalize), qualifier/list fallback
  check.py     CHECK prompt, parse (own small parser; replaces validate.py)
  xref.py      XREF prompt, parse, verification rules a-f, merge with CHECK
  facts.py     units + votes -> Fact list (continuations <= 3 back, also, statuses, conflict status)
  speakers.py  WHO call in batches of 80 lines, 6 context, 300 opening words; side proposal
  classify.py  rules + model; check the answer part by part; checked=false on failure
  pipeline.py  extract(document, playbook, client, known_keys) -> Result
VERSION = "x-1"   # first version of the new pipeline; prompts identical to units-9
```

## Executor (`calls.py`)

All the rules from DECISIONS §2.12–2.14 and §13.2 live in one class with one test
file:

- **Warm-up.** The first call goes alone until its first streamed token, with a
  10 s fallback. Then up to `parallel` calls run at once.
- **Coverage.**
  - Each call says which units it must answer.
  - An answer that covers fewer is re-asked once, and the fuller answer is kept.
  - If it is still short, the call is `incomplete`.
  - A call that only lacks END is not re-asked.
- **Statuses:** `ok`, `retried`, `incomplete`, `partial` (cut at the length
  limit; keep its lines) and `failed` (its units get one vote fewer).
- **Never raises for one call.** XREF failures leave the run intact.
- **Writes every call to `CallLog`.**

## Pipeline (`pipeline.py`)

The rounds stay the same:

- **Round 1**, all on one cached prefix: LABEL × votes, STATE, CHECK and XREF.
- **Round 2:** nothing per document. GROUP moves to `bid/` and BRIEF to
  `summaries/`.

`known_keys` from the bid is passed in, so later documents reuse key names
(DECISIONS §8.3).

RELATE is not here. It needs earlier documents, so it lives in `bid/`.

## Ported prompts

- The prompt text moves verbatim from `units.py`. The playbook supplies the body.
- `prompts.SYSTEM` is deleted.
- `golden.py` reads its fact rules and flag tests from the rfp playbook and the
  definitions instead. The goldset prompts change bytes here; this is the one
  intended prompt change, and it touches goldset only.

## Ported post-processing, kept as named rules with tests

- **Leaked label:** drop a label written in front of a statement.
- **Markdown:** strip it from the source words; citations keep the words as
  written.
- **Qualifier and list-item loss:** when the statement drops one, show the source
  words instead (units-8).
- **Statement wording:** taken from all units of the fact (units-7).
- **mandatory/desirable:** from modal verbs (`text/modal.py`), main unit only, for
  R, S, G, C and X.
- **XREF:** on a change document, a section reference with no target is held for
  RELATE.

## Output

`Result` holds units, labels, facts, report (calls, tokens, seconds, xref,
incomplete/retried lists) and Q facts, written by `store/results.py`.

The facts schema matches today's `facts.json` field for field, with one rename:
`source_call` → `origin`. The rename is recorded in DECISIONS.

## Facades kept for the harness

- `fact_extractor/api.py`: `SourceUnit`, `LabelledFact`, `LabelResult`,
  `label_units`. Same signatures. The body calls `read.from_units` and
  `extract.pipeline` with grouping and brief off (those no longer exist per
  document anyway).
- `fact_extractor/llm.py` and `fact_extractor/models.py` re-export the names the
  harness imports.
- A test pins these names against the harness's actual imports:
  - `api`: `LabelledFact`, `LabelResult`, `SourceUnit`, `label_units`
  - `llm`: `CallFailed`, `RateLimited`, `Request`, `Response`, `LLMClient`
  - `models`: `Usage`, `CATEGORIES`

## Tests

Ported and reorganised:

- `test_units.py` → `test_label.py`, `test_state.py`, `test_facts.py`,
  `test_calls.py`
- `test_xref.py` → `test_xref.py`
- `test_validate.py` → `test_check.py` (only the cases the CHECK line format
  needs)
- `test_speakers.py`, `test_classify.py`

New:

- `test_prompt_bytes.py`: every call kind's request body equals the golden
  recording, for both RFPs.

## Gate

All checks are offline.

- **Prompt bytes.** Every call kind's request body equals the golden recording,
  for both RFPs and the multi-doc files. The one exception is goldset's prompts.
- **Scripted pipeline.** The scripted `extract` on the golden small document gives
  the same facts and report as the golden one. Allowed differences:
  - `source_call` is renamed `origin`
  - there are no GROUP or BRIEF entries (they moved)
- **Old recall, recomputed.** Re-scoring the stored Durham units-7/8 results by
  ID, through the new `eval/score` loader, reproduces the old numbers.
- **Cleanup.** `units.py`, `xref.py`, `validate.py`, `speakers.py` and
  `classify.py` are deleted, and the old callers import from `extract/`.

The live recall check runs on `main` after the merge (see `00-baselines.md`).
