# Rewrite plan

Status: draft for approval, 2026-11-25. Branch `rewrite`, worktree
`~/workspace/fact-extractor-rewrite`, cut from `main` at `caf54ab`.

The companion file [DECISIONS.md](DECISIONS.md) lists every technical decision,
lesson, measurement and rejected approach found in REVIEW.md, the README, the web
spec, `docs/`, the playbooks, module docstrings and the commit history. **It is the
contract for the rewrite.** A decision in it holds unless this plan names it in the
"Changed on purpose" section. When the rewrite lands, DECISIONS.md replaces REVIEW.md.

## 1. Why rewrite, and what not to throw away

The idea held up; the layers around it grew by patching. What the audit found:

- **Two products in one.** A single-RFP "run" and a multi-document "bid" have
  separate paths through extraction, storage, the server and the UI. There are three
  copies of "find the stored result, else extract and save"
  (`cli._extract`, `runs.run_extraction`, `bid.extract_document`), two summary
  pipelines (BRIEF inside extraction and `SummaryService`), and two GROUP passes
  (per document, then per bid, which replaces the first).
- **Many conflict mechanisms with no shared model:** CHECK, XREF, RELATE with
  the ladder, held references, the pair check, the add/edit consistency check,
  keyed `needs_review`, and raised conflicts. There are at least seven, each with its
  own shape and ID rule.
- **Five model-client stacks.** Each has its own retry policy: `llm.py`, the agent's
  client, the summaries client, two langchain Decisions clients, and goldset's.
  Retries are layered on retries.
- **Layering is inverted.** Core code imports the web layer (`bid` → `web.runs`,
  `web.workspace`; `cutters` → `web.runs.tag_pdf`, `api`). Summary sections live in
  `units.py`.
- **Five files hold most of the logic:** `agent.py` 1607 lines, `server.py` 1179,
  `units.py` 1097, `workspace.py` 1034, `bid.py` 979. Each mixes four to ten jobs.
- **Experiments kept alive for measurement.** Chat routing modes (direct, light,
  heavy, auto), the router's near-cut-off rule, and plan approval by mode all
  remain, though `plan` is the default and the measured winner.
- **Compatibility shims for run formats that no longer exist.** Every `units.VERSION`
  bump orphans every stored run. Nothing on disk is at units-9. The Durham bid's
  keys were written into units-5/6 runs by `poc/graphchat/keys.py --write`, not
  produced by the pipeline.

What is **not** the problem, and is kept (ported, cleaned up, with its tests):

- The pure, measured leaf code:
  - `normalize.py` (figure checks)
  - `pdf.py` and `tagging.py` (the table-from-words fix, bracket escaping, page rules)
  - the format readers in `cutters.py`
  - the XREF verification rules a–f
  - `keyed.settle`
  - the ladder rules
  - reissue alignment
  - playbook parsing
- The playbook `.md` files and the category/flag definitions. Their prompt bytes
  are pinned by the snapshot test, and any change is a measured change, not part of
  the rewrite.

So this is a **rewrite of the orchestration, storage, service, chat and UI
layers**, on top of ported leaf modules. Rewriting the leaves from a blank page
would mean re-learning what DECISIONS.md §1, §5 and §6 record.

## 2. The new shape

### One concept: everything is a bid

A single RFP is a bid with one document. The separate "run" path, the runs picker,
Compare (two runs of one doc), the single-PDF upload/extract routes and the
run-level workspace all go. A bid has documents; each document has a cached
extraction result; the bid's facts are built from those results; a ledger of user
changes sits on top.

### Packages (`src/fact_extractor/`)

Imports flow downward only. A test enforces it.

```
domain/     dataclasses only: Unit, Document, Fact, Citation, Conflict, Relation,
            Value, LedgerEntry. IDs and hashing. No IO, no model.
text/       normalize (figures), words/tokenise, modal flags. One tokeniser, one
            month table, one _clip.
read/       format readers -> Document of units: pdf (+tables), docx, sheet, json,
            text/markdown. tag(document) -> tagged text + anchor map. One path, so
            there are no longer three ways to get a TaggedDocument.
playbooks/  the .md files + parser (unchanged bytes).
llm/        THE model layer: one OpenAI client (stream, usage, cache key, effort),
            one Decisions client, one retry policy, one cost table, CallLog.
            A Scripted fake for tests. No other module imports openai/langchain.
extract/    per-document pipeline, declared as calls:
              calls.py    CallSpec + one executor (warm-up, parallel, coverage
                          check, re-ask once, statuses)
              label.py    LABEL prompt, parse, vote (codes, flags, keys)
              state.py    STATE prompt, parse, figure-checked text
              check.py    CHECK -> findings
              xref.py     XREF prompt + verification rules a-f
              facts.py    units + votes -> facts (continuations, also, statuses)
              speakers.py WHO call, sides
              classify.py type/number/date proposal
bid/        manifest (bid.json), issue order, readiness, levels/sides,
            relate.py, ladder.py, reissue.py, group.py (bid-level GROUP only),
            build.py (documents -> bid facts, deterministic, no model),
            jobs.py (one queue per bid; dropping two addenda together queues them).
store/      file layout, atomic writes, result cache with an index file (no glob
            scans), versions.
ledger/     append-only corrections log, replay -> State(facts, conflicts, values),
            undo rules. One Conflict model with `origin`:
            check | xref | relate | ladder | pair | consistency | key | raised.
summaries/  one service: sections, fixed rows, figure check, staleness fingerprint,
            background rebuild. Runs after build, at bid level; not inside extract.
chat/       client-agnostic agent, split as:
              search.py   ranking, whole-point expansion
              tools.py    tool schemas + handlers (thin, call ledger/summaries)
              plan.py     propose/update plan, change list, approval policy, judge
              turn.py     the turn state machine (look -> plan -> wait? -> act -> compose)
              prompt.py   system prompt, state message, answer-form reminder
              blocks.py   [[source]]/[[timeline]] cleaning
              log.py      session/turn events
api/        FastAPI: thin routers per area (bids, documents, facts, conflicts,
            values, summaries, chat, jobs, pages). Pydantic in/out models. No logic.
cli.py      bid create/add/speakers/run/show, eval ..., web.
eval/       score (by source ID), bid_eval, chat_eval (one planning mode),
            stability, golden (goldset) + DeepEval suite.
```

`goldset` stays vendored in `src/goldset`. Its Streamlit `ui.py` and the
streamlit dependency go.

### Rules carried in from the harness

These match the harness's `ARCHITECTURE_RULES.md`, so a later merge is a move, not
another rewrite:

- mypy strict on `src/` (the harness flags), no `Any`, frozen
  dataclasses in `domain/`
- the downward-imports test
- no network in tests; every model call goes through `llm/`
- `fact_extractor.api` (the library API the harness skill `unit-facts` imports)
  keeps its signatures; it becomes a thin facade over `read/` + `extract/`

## 3. Changed on purpose

Each item below departs from current behaviour. Every other entry in DECISIONS.md is
kept.

| Change | Why | Evidence |
| --- | --- | --- |
| Single runs fold into bids | One path for storage, server and UI | Three copies of the store-or-extract logic today |
| Chat: only the `plan` path stays; the router, `direct`, `light`, `auto` and per-mode approval are deleted | They exist only for comparison | chat-eval: plan 146–150/170, auto 126–143, direct 115 |
| Approval policy `risky`/`always`/`never` kept; the approval judge (approve/revise/cancel/new_request) kept | Needed by `plan` | — |
| BRIEF moves out of extraction into `summaries/` at bid level | One summary pipeline | A bid copied only the first base document's BRIEF |
| Per-document GROUP removed; GROUP runs once, at bid level | The bid's GROUP already replaces it | `bid.py:868` |
| No old-format readers: shims for runs without units.json, meta without playbook, `source.pdf` one folder up, legacy env values | Nothing is stored at units-9 anyway | Backend audit, §5 |
| Durham and Ulster are re-extracted under the new pipeline | Stored data must come from the pipeline that describes it | The keys script patched units-5/6 runs |
| `compare.py` + `judge.py` (fuzzy text matching) removed; `score` by source ID stays | They were kept "for legacy runs", which are gone | REVIEW.md "Rebuilt on labelled units" |
| `precision.py` removed (decision 3) | Its hand labels are of the deleted pipeline's output | `poc/ablation/labels` |
| Orphaned routes removed: `/pdfs`, `/uploads`, `/extract/plan`, `POST /extract`, `/values` (until the values view), relation restore, regroup | No caller; undo goes through the Changes page | Frontend + backend audits |

## 4. Delete list (code and tests that go)

**Backend:**
- the single-run extract/upload flow:
  - in `server.py`: lines 572–668 and the helpers `check_pdf`, `safe_pdf_name`, `under_cwd`, `source_bytes`, `plan_args`, `PlanIn`, `ExtractIn`, the `extractor=` injection, and the upload state
  - in `web/runs.py`: `run_extraction`, `stored_result`, `pdfs_in`, `result_line`
- `compare.py`, `judge.py`, the `compare` CLI
- `validate.py` and `models.CallSpec`/`OutputLine` (the legacy line format), once CHECK has its own parser
- `prompts.SYSTEM` (legacy; golden.py reads fact rules from the playbook instead) and its hash-pin test
- the chat router, `light`/`direct`/`auto`, `FixedJudge`, `plan_prompt`, `clear_pick`, legacy env translation, and the heavy→light fallback
- dead helpers: `cutters.FORMS`, `units.SECTION`, `runs.cite_key`
- `goldset/ui.py` and the streamlit dependency
- `poc/graphchat/` (graph dropped; `keyed.py` there is a stale copy), `poc/unit_trial`

**Tests:**
- `test_web_parity.py` (orphaned routes; the rest overlaps `test_web_runs`/`test_web_server`)
- the parts of `test_web_runs.py` that cover `run_extraction`
- the restore/regroup tests in `test_web_bids.py`
- the legacy-meta shim test in `test_units.py`
- the non-default planning-mode tests in `test_web_planning.py` and `test_chateval.py`
- `test_golden.py`'s `SYSTEM` hash pin

The behaviour that `test_bid_e2e.py` covers is rewritten as one end-to-end test per
document type; the overlapping unit tests are not carried over.

**Frontend:**
- `web/mock/graph/` and `graph.html`
- the `cytoscape` dependencies
- `useTheme`, the dead `rfp-facts-theme` script, `waitsForSpeakers`, the `#/new` alias
- CompareTab, the run picker
- ReportTab: folded into a developer page with the chat log

**Kept data:**
- `poc/gold/`, `poc/durham/gold/`, `poc/ablation/labels/`
- `examples/multi-doc/` with KEY.md
- `evals/chat/durham.yaml`, re-pointed at the re-extracted bid

## 5. Frontend

The backend comes first. The frontend is rebuilt against the new API, page by page,
from mocks you approve. Kept:

- React + Vite + TypeScript + React Spectrum, light theme only
- the tested pure helpers (`chatBlocks`, `factTokens`, `changesView`, `sse`, `bidView`, `factsQuery`)
- the rule that anything the server can't provide is cut, not faked

Fixed by construction:

- **One shell and one URL scheme:** `/bids/:id/(overview|facts|conflicts|changes|values)?fact=f_…`, so a fact can be linked. This replaces `?run=`, `?bid=` and `#/page`.
- **Server state through a query cache** (TanStack Query, the one new dependency: ask). A write invalidates what it touched. Today one edit costs about six requests.
- **One error style, one CSS token system.** CSS lives per component.
- **No god-hooks.** `bidFlow`'s 45 returned fields become a wizard state reducer plus queries.

**Mocks for your approval** (built in `web/mock`, one at a time):

1. App shell and bid home: the bid list, the bid page with its steps or results, one place to switch bids.
2. Facts with the fact detail. Fact detail and chat both dock on the right today: pick one layout.
3. An Overview cut down to summaries and key dates, without the three expanders per card.
4. **Values view.** Keyed values have no UI yet: one current value per key, its sources, and conflicts.
5. **One conflicts inbox** across all origins, instead of three places.

## 6. Order of work

Each step has its own plan in [steps/](steps/). Each phase is coded by a Sonnet
subagent, one at a time; I review its diff and run its gate before the next one
starts. No phase makes a live model call. Each step deletes the old modules it
replaces, so old and new code never run side by side.

| Step | Plan | Lands | Gate |
| --- | --- | --- | --- |
| — | [00-baselines](steps/00-baselines.md) | No new live baseline. The gates compare against stored results in `runs/` and golden outputs captured in phase 0 | — |
| 0 | [01-prune](steps/01-prune.md) | The delete list; double-upload bug fixed; **golden fixtures captured from the old code** | Old suites green; app works |
| 1 | [02-foundation](steps/02-foundation.md) | `domain/ text/ read/ playbooks/ llm/ store/`, `settings.py`, mypy strict, layer test | Tagged text byte-identical; IDs pinned |
| 2 | [03-extract](steps/03-extract.md) | `extract/`, harness facades | Prompt bytes identical; scripted run equals golden |
| 3 | [04-bid-ledger](steps/04-bid-ledger.md) | `bid/`, `ledger/`, one conflict model | Durham build and replay equal golden |
| 4 | [05-summaries-chat](steps/05-summaries-chat.md) | `summaries/`, `chat/` (plan path only) | Prompt and tool bytes identical; scripted turns equal golden |
| 5 | [06-api-cli-eval](steps/06-api-cli-eval.md) | `api/`, `cli.py`, `eval/`; old `web/` package deleted | Every route tested |
| 6 | [07-frontend](steps/07-frontend.md) | Pages, each from an approved mock | vitest + Playwright + tsc |
| ∀ | [09-one-job-per-function](steps/09-one-job-per-function.md) | A function does one thing: a shape check (≤60 lines, ≤10 branches, depth ≤4, no big nested defs) from phase 1 on, the known offenders split in their phases, and a final pass before the merge | `test_function_shape.py` green; the allowlist only holds entries with a reason |
| 7 | [08-docs-merge](steps/08-docs-merge.md) | README, DECISIONS, WEB_UI, merge into `main` | Full gate; harness `test_unit_facts` green |

## 7. Decisions made (2026-11-25)

| # | Question | Decision | Why |
| --- | --- | --- | --- |
| 1 | Drop single runs? | **Yes.** Everything is a bid; `extract FILE` makes a one-document bid | One path for storage, server and UI |
| 2 | Chat planning modes | **`plan` only**, with the approval policy and the judge | Best or tied best in every chat-eval; the others exist only for comparison |
| 3 | `precision.py` and the ablation labels | **Delete `precision.py`; keep the label CSVs as archived data.** GOAL.md's "judged metrics agree with hand labels" will use a new hand-labelled sample of the new pipeline's output | The labels grade output of a pipeline that no longer exists |
| 4 | Harness rules | **Yes: mypy strict with the harness flags, a layer test, no `Any`.** Pyright is dropped | Makes the merge into the harness a move; the harness runs mypy |
| 5 | Baseline spend | **None.** Stored runs and golden fixtures serve as the baseline; live checks run on `main` after the merge | Your call, 2026-11-25 |
| 6 | Branch | **`rewrite` until step 7, then one `--no-ff` merge** | A half-done rewrite would break `main` for weeks |
| 7 | New frontend dependencies | **TanStack Query, React Router, `openapi-typescript` (dev), Playwright (dev)** | Replace hand-rolled caching, three routing schemes and 684 lines of hand-written types |
| 8 | Harness contract | **Keep `fact_extractor.api`, `.llm` and `.models` names and signatures** | The harness `unit_facts` skill imports them (rule R29) |

Left for you, inside the mocks: the fact detail vs chat layout (mock 3), and the
naming of Bids vs Documents (mock 1).
