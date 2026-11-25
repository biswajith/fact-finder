# Step 1: foundation (`domain/`, `text/`, `read/`, `playbooks/`, `llm/`, `store/`)

Goal: the bottom layers of the new package, ported from the measured leaf code and
typed strictly. Nothing above them changes yet. The old modules re-export from the
new ones until their callers move, so the app keeps running.

## Tooling first

- **mypy strict, as the harness runs it:**
  - `strict = true`, `disallow_any_explicit`, `disallow_any_unimported`,
    `disallow_any_decorated`, `warn_unreachable`
  - applied to the new packages only; widened step by step
  - pyright is removed from the dev group
- **`tests/architecture/test_layers.py`**: an AST scan with these rules.
  - Imports go downward only:
    `domain ← text ← read ← playbooks ← llm ← store ← extract ← bid ← ledger ← summaries ← chat ← api/cli/eval`
  - Only `llm/` imports `openai` or `langchain*`.
  - Only `api/` imports `fastapi` or `uvicorn`.
  - `os.environ` is read only in `settings.py`.
  - No `print` outside `cli.py`.
  - No `Any`, `cast` or `type: ignore` in the new packages.
- **`settings.py`**: one frozen dataclass read from the environment once.
  - Fields: model, decisions model, compose effort, planning approval, parallel,
    runs dir.
  - Replaces the scattered `os.environ` reads and `load_env`.

## `domain/`

Frozen dataclasses, no IO:

- `Unit(id, kind, text, page, section, bbox, speaker, side)`
- `Document(doc_id, units, pages, source_name)`
- `Citation`
- `Fact`
- `Relation`
- `Value`
- `Conflict(id, origin, kind, title, fact_ids, options, status, resolution, …)`
- `LedgerEntry`

Branded ID types (`NewType`): `DocId`, `UnitId`, `FactId`, `BidId`,
`ConflictId`, `RelationId`, `GroupId`.

`ids.py` holds every hashing rule from DECISIONS §4: fact ID, relation, document
conflict, group and pair. Each rule exists once, with a test that pins today's
output for known inputs, so stored IDs and correction logs stay valid.

## `text/`

Port from the current code:

- **`normalize.py`**, whole, with `test_normalize.py`
- **one `words()`/tokeniser**, merging `agent._fold/_tokens`, `relate._toks`,
  `normalize.words` and `compare`. It must keep the agent's folding (hyphen,
  case, curly quotes, plurals, adjacent-word joins), because search ranking
  depends on it. Pin it with the search tests in step 4.
- **`clip()`** (four copies today) and the month table (two copies)
- **`modal.py`**: the mandatory/desirable modal-verb rules, used by both
  `units.py` and `golden.py`

## `read/`

Port from the current code:

- **`pdf.py` + `tagging.py`:** the table-from-words fix, bracket escaping, the
  ` ; ` cell joiner, page-break rules, header/footer stripping, the 60-word split
- **the format readers in `cutters.py`:** docx, sheet, json, text/markdown
  - Add `read_only=True` on every `load_workbook` (harness R25).
  - Add a unit cap (harness R26).
- **one `read(path) -> Document`**: dispatch by file format only (DECISIONS §1.6)
- **one `tag(Document) -> Tagged(text, anchors)`.** This replaces
  `tagging.tag_pdf`, `api.document_from_units` and `results.load_document` as
  three separate routes.

Gate: tagged text and anchors are **byte-identical** to
`tests/fixtures/golden/` for both RFPs and every `examples/multi-doc` file.

## `playbooks/`

- Move the `.md` files and the parser unchanged.
- `test_playbooks.py` and `prompt_snapshot.json` move with them.

## `llm/`

One client layer, replacing the five stacks:

- **`Request` / `Response` / `Usage` / `CallFailed` / `RateLimited` /
  `LLMClient` protocol:** same names and fields as today's `fact_extractor.llm`
  and `models.Usage`. The harness imports them.
- **`OpenAIClient`:**
  - streaming, `include_usage`, `prompt_cache_key`, `reasoning_effort`,
    `max_completion_tokens`
  - tools (with `tool_choice="none"` support for the cache-matching trick)
  - `effort` and `cache_key` as plain parameters, so there is no more
    `inspect.signature` probing (`agent.py:1401, 1519`)
- **`DecisionsClient`:** `choice()` and `predicates()` via langchain-openai, used
  by the approval judge and the consistency check.
- **`retry.py`, the one policy:**
  - rate limit: backoff, 5 tries
  - error or timeout: retry once
  - SDK `max_retries=0` everywhere
  - The coverage re-ask ("incomplete answer") belongs to `extract/calls.py`, not
    here.
- **`cost.py`:** the price table from `web/pricing.py`, and
  `cost(usage, model) -> float`.
- **`CallLog`:** each call's purpose, tokens, cached tokens, seconds, error and
  cost. Extraction reports, the chat log and summaries all write it, so summary
  rebuilds stop being invisible in cost.
- **`Scripted`:** one fake for every test, replacing `ScriptedClient`, the
  agent's fake model and `FixedRouter`. It matches by purpose, and its replies
  can stream.

## `store/`

- **`fs.py`:** atomic write, jsonl append, `read_jsonl`, and safe path joins
  (escape → 404 at the API layer).
- **`layout.py`:**
  - `runs/_bids/<bid>/bid.json`, `files/`, `build/` (facts, conflicts, report),
    `answers/` (groups, pairs), `ledger/` (corrections.jsonl, summaries.json),
    `chat/`
  - `runs/_docs/<doc_id>/<result_id>/` with meta, units, labels, facts, report,
    relations and alignment
- **`results.py`:**
  - a result is found by `(sha256, pipeline version, playbook@version)`, looked
    up in `runs/_docs/index.json`, with no glob scan
  - the version string is built from the playbook versions plus `extract.VERSION`
  - bumping one playbook does not orphan the others (DECISIONS §2.20)

## Gate

- `pytest tests/foundation` green, mypy strict green on the new packages, and the
  layer test green
- byte-identical fixtures (`read/`), pinned IDs (`domain/ids`)
- the old suite still green through the re-exports
