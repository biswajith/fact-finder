# Step 0: prune on `rewrite`

Goal: delete everything with no caller, every leftover of a removed feature, and the
tests that only cover them. Behaviour of the live app stays the same, and the old
test suites stay green. This shrinks the reference that the later steps read.

## Delete

### Backend

| What | Where | Notes |
| --- | --- | --- |
| Single-run upload/extract routes | `web/server.py` `GET /api/pdfs`, `POST /api/uploads`, `POST /api/extract/plan`, `POST /api/extract`, the `work()` job | Keep `GET /api/extract/{job_id}`: the bid process polls it |
| Their helpers | `server.py` `check_pdf`, `safe_pdf_name`, `under_cwd`, `source_bytes`, `plan_args`, `PlanIn`, `ExtractIn`, `VOTES`, the `extractor=` arg of `create_app`, the `uploads`/`upload_dir` state | |
| | `web/runs.py` `run_extraction`, `stored_result`, `pdfs_in`, `result_line` | |
| Uncalled routes | `GET /api/values`, `POST /api/relations/{rid}/restore`, `POST /api/groups/{gid}/regroup` | Undo on the Changes page covers restore and regroup |
| Fuzzy scoring | `compare.py`, `judge.py`, the `compare` CLI | `evals/conftest.py` uses `compare.read_lines`: move `read_lines` to `score.py` first |
| Precision grading | `precision.py`, the `precision` CLI, the `precision` parts of `evalsuite.py`, `poc/precision.grades.json` | Decision 3 in PLAN.md |
| Chat modes | `planning.py`: router (`DecisionsRouter`, `FixedRouter` for anything but heavy), `light`/`direct`/`auto`, `clear_pick`, `plan_prompt`, `FixedJudge`, legacy env translation (:377-394). `agent.py`: the light planning path, the heavy→light fallback (:1492), the per-mode approval branches | Keep: `plan` (heavy with listed changes), the approval policy `risky`/`always`/`never`, the feedback judge |
| | `chateval.py`: mode list reduced to `plan`, `plan-never`, `plan-always` | |
| Dead helpers | `cutters.FORMS`, `units.SECTION`, `runs.cite_key` | |
| Compat shims | `results.py`: a meta without playbook counts as rfp@1; the `content_hash` alias; `source.pdf` defaulting. `runs.py`: `source.pdf` one folder up. `workspace.py`: re-tag the PDF when there is no units.json. `bid.py:726`: RELATE on a result stored before RELATE | Old stored runs stop loading in the app. That is intended: golden fixtures are captured first (task 0 under Order), and the live re-extraction runs on `main` after the merge |
| goldset UI | `src/goldset/ui.py`, the `ui` command in `goldset/cli.py`, `streamlit` in the `evals` extra | `tests/goldset_builder/test_ui.py` tests `runner`: rename it to `test_runner.py`, keep it |
| Experiments | `poc/graphchat/`, `poc/unit_trial/` | Keep `poc/gold/`, `poc/durham/gold/`, `poc/ablation/labels/` (data) |

### Tests

- `tests/test_web_parity.py`. Before deleting it, move any assertion on a live
  route not already covered by `test_web_runs.py` or `test_web_server.py` into
  those files.
- `test_web_runs.py:176-193`
- restore/regroup tests in `test_web_bids.py`
- `test_units.py:256` (legacy meta)
- `test_judge.py`, `test_precision.py`
- the precision cases in `test_evalsuite.py`
- the light/direct/auto/router/FixedJudge tests in `test_web_planning.py` and
  `test_chateval.py`
- `test_golden.py:90-96`: the `prompts.SYSTEM` hash pin stays until step 2 removes
  `SYSTEM`

### Frontend

- `web/mock/graph/`, `web/mock/graph.html`, and `cytoscape`/`cytoscape-fcose` in
  `web/package.json`. Regenerate the lockfile.
- `theme.tsx` `useTheme`; the `rfp-facts-theme` script in `index.html`
- `intake.ts` `waitsForSpeakers` and its test
- the `#/new` alias in `nav.ts`
- `CompareTab.tsx` and its route
- the unused CSS classes `form-col`, `in-crumbs`, `ov-dates`, `ov-details` and
  `pg-narrow`. Grep for each before deleting it.
- **Fix the double-upload bug:** `bidFlow.ts:181-186` calls `queueMicrotask`
  inside a `setState` updater. Move the side effect out of the updater.

### Docs

- `docs/xref-measurement.md`: keep. It is evidence.
- `docs/fact-extraction-explained.html`, `how-the-chat-works.html`,
  `chat-planning-redesign.html`, `multi-document-design.html`,
  `multi-document-build-plan.md`, `intake-build-plan.md` and
  `ingest-document-design.html`: move to `docs/archive/`. Their lessons are in
  DECISIONS.md. They describe code that the rewrite replaces.
- Delete the repo-root `assistant-resize-handle.jpg`. It is untracked, so this
  touches the `main` checkout only.

## Order

0. **Capture the golden fixtures first, from the untouched old code.** See
   `00-baselines.md` §2. Record:
   - tagging
   - prompt bodies, through a non-sending recording client
   - IDs
   - a copy of the Durham bid plus its three runs, with the old `build` output and
     the old replay output on it
   - a scripted `units.extract`
   - a scripted plan-mode chat turn

   Write `tests/fixtures/golden/load.py` (test-only) and `tests/golden/test_old_matches.py`.
   The test proves that the old code reproduces every fixture; later phases
   re-point it at the new code.
1. Backend routes and helpers, then their tests.
2. Chat modes. This is the biggest change: run `test_web_agent.py` and
   `test_web_planning.py` after each removal.
3. Shims, `compare`/`judge`/`precision`, goldset UI, `poc/`.
4. Frontend.
5. Docs.

One commit per numbered item.

## Gate

- `uv run pytest` green
- `npm --prefix web test`, `npx tsc --noEmit -p web`, `npm --prefix web run build`
  green
- before the shims go, `./start.sh --runs <scratch copy of the Durham bid>` opens it, and an edit and an undo work (no chat: no live calls)
  message work
- the line count of `src/` and `tests/` before and after goes into the commit
  message
