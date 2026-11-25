# Baselines: what exists, and how the gates use it

No new live baseline is measured. Live comparisons run on `main` after the merge,
if they are needed. Every gate during the rewrite is **offline**, and checks
against two things.

## 1. Stored results in the main checkout (read only)

`~/workspace/fact-extractor/runs/` holds these. Agents read them by absolute path
and never write there.

| What | Path | Use |
| --- | --- | --- |
| Durham RFP results at units-5, 7 and 8 | `RFP24_0031_…/run_2026_11_24_{2ceda9,4c5034,07b7b6}` | `score` by ID against `poc/durham/gold/gold_draft.txt` (no model call) for the old recall figures |
| Durham call and notes at units-5 and 6 | `durham-call-2024-07-24/…`, `durham-deal-notes/…` | Inputs to the bid build |
| The Durham bid | `_bids/durham/` (it uses `c09b92`, `3607ce` and `2ceda9`) | `bid eval` against KEY.md (no model call), and the input and expected output of `build` |
| Chat-eval results | `_chateval/*/report.txt` and `results.json`. Plan mode: `merged-plan-5x` 137/170; see also `full-3x`, `fixes-5x` and `compare-5x` | The reference for the post-merge live chat-eval |

## 2. Golden outputs captured from the old code (phase 0, last task)

These are taken before any module is replaced. They live in
`tests/fixtures/golden/`, under 5 MB, gzipped where large.

- **Tagging.** `tag` text and `anchors` for both RFP PDFs and every
  `examples/multi-doc` file (via the old `cutters`/`tagging`).
- **Prompt bodies.** Every call kind's exact request (system, task and tools),
  recorded with a client that never sends:
  LABEL, STATE, CHECK, XREF, GROUP, BRIEF, WHO, CLASSIFY, RELATE, the bid pair
  check, the summary prompts, and the chat system prompt and tool list.
- **IDs.** `fact_id`, relation, conflict, group and pair IDs for a fixed set of
  inputs.
- **Bid build.** A copy of the Durham bid and the three runs it uses (about 3 MB).
  Two outputs are recorded from that copy:
  - the old `bid.build` output on it: facts, conflicts and report
  - the old workspace replay, with a scripted ledger of edits, undo, resolve,
    set_value, reject_relation and ungroup
- **Scripted pipeline runs.** The old `units.extract` on a small tagged document,
  with a scripted model. Record its facts and report. Do the same for one chat turn
  with a scripted model: record its events and tool calls.

Each later phase's gate:
- replays these inputs through the new code
- requires the same output, or a listed and justified difference

The old stored-run format differs from the new one, so the fixture loader
(`tests/fixtures/golden/load.py`) converts the old JSON. It is test-only code and
never ships in `src/`.

## After the merge (on `main`, optional, live)

- Re-extract Durham, then score by ID against the units-7 and units-8 figures.
- Rebuild the Durham bid, then run `bid eval`.
- Run `chat-eval --repeat 5` and compare with `merged-plan-5x`.
