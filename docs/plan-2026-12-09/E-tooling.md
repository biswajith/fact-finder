## Part E: Tooling, docs and small fixes

Checked at e247145 on 2026-12-09. Planner changed nothing in the repo. Proof runs were made in a throwaway copy
(`git archive HEAD` into `/tmp/claude-1000/s/143184727956/scratchpad/ci-copy`) or in a build folder in the scratchpad.

How to run things here (needed by every "Done means"):
- Node is not on PATH as `npm`: `node` is a link in `~/.local/bin`; npm lives beside the real binary. Prefix web commands with
  `PATH=/home/biswa/.local/node/bin:$PATH` (this is what `start.sh` does: it puts `dirname(readlink -f node)` on PATH).
  Node is v26.13.0, npm 11.20.0.
- `npm --prefix web run build` writes to `src/fact_extractor/api/static/`, which the real app on 8765 serves. To check that the
  build works without touching it: `cd web && npx vite build --outDir /tmp/<scratch>/vitebuild --emptyOutDir`.
- Python: `OPENAI_API_KEY= uv run pytest -q` (4,667 pass today, about 2 minutes), `uv run mypy` (6 errors today, item 9).

Build order (each a commit; one builder at a time, per memory "One builder at a time"):
9 → 36a (ruff findings + small dead Python) → 27 (CI) → 26-Also (keys, fallbacks, outline kinds) → 21e → 6 (+41) → 32 → 35 →
36b (the rest of 36, owner answers first) → 30 → 31 → 34 → 43 → 29 → 40 → 26 (optional).

---

### Item 9: mypy fails on main (6 errors in ledger/doc_changes.py)   (S · risk low)

- **Problem**: `uv run mypy` fails with 6 errors, so the "strict mypy stays clean" rule cannot be checked and CI (item 27) would be red.
- **Verified**: `OPENAI_API_KEY= uv run mypy` today:
  `doc_changes.py:96` dict entries 4,5 (`values`, `replaced`: `list[dict[str, Json]]` where `Json` is wanted), `:97` entries 6,7
  (`removed`, `kept`), `:99` entry 11 (`raised`: a list of dicts holding `list[str]`), `:150` (`v["said"]` is `Json`, the function
  returns `list[str]`). `list` is invariant, so `list[Rec]` is not `list[Json]`; the repo's answer is `domain/records.as_list`
  (records.py:64 `def as_list(values: Iterable[Json]) -> list[Json]`), already used for `corrections` on line 99.
  Current code (doc_changes.py:94-99, 150):
  ```python
  raised = [{"id": c["id"], "title": c["title"], "said": _said(state, c, own=own, docs=docs)}
            for c in state.conflicts if ...]
  return {"doc_no": d.no, ..., "values": values, "replaced": replaced,
          "removed": removed, "kept": _kept(state, d.doc_id), ...
          "raised": raised, "corrections": as_list(_corrections(state, d.doc_id))}
  ...
  return [v["said"] for f in found if (v := voice(f, docs))["said"]]
  ```
  **Reproduced the fix** in the throwaway copy: with the edit below, `uv run mypy` says "Success: no issues found in 294 source
  files"; `tests/ledger` + `tests/api/test_api_changes*.py` 208 passed; architecture tests 1,477 passed; ruff clean on the file.
- **Decision check**: none found (`grep -n "doc_changes\|as_list" docs/DECISIONS.md`: no hits). No Any/cast/ignore used.
- **Change** (`src/fact_extractor/ledger/doc_changes.py`):
  1. `_entry`, replace lines 94-99 with (wrap to the file's style; long lines exist elsewhere in the file, no length rule):
     ```python
     raised: list[Rec] = [{"id": c["id"], "title": c["title"], "said": as_list(_said(state, c, own=own, docs=docs))}
                          for c in state.conflicts if _is_documents(c) and c["status"] == "open" and own & set(strs(c, "fact_ids"))]
     return {"doc_no": d.no, "doc_id": d.doc_id, "label": name_of(d), "at": at, "values": as_list(values),
             "replaced": as_list(replaced), "removed": as_list(removed), "kept": as_list(_kept(state, d.doc_id)),
             "stale": stale.get(d.doc_id, 0), "added": len(added),
             "settled": [{"id": c["id"], "title": c["title"]} for c in state.conflicts if text(c, "closed_by") == d.doc_id],
             "raised": as_list(raised), "corrections": as_list(_corrections(state, d.doc_id))}
     ```
  2. `_said`, replace line 150 with:
     ```python
     said = (text(voice(f, docs), "said") for f in found)
     return [s for s in said if s]
     ```
     (`text` is already imported; behaviour is the same: a non-string or empty `said` is skipped, as `if v["said"]` did for "".)
- **Delete**: nothing.
- **Tests**: none new; the existing ledger/API change-log tests cover the output. Failing-first: n/a (type fix only).
- **Regenerate**: none.
- **Done means**: `uv run mypy` → "Success: no issues found"; `OPENAI_API_KEY= uv run pytest -q tests/ledger tests/api` passes.
- **Touches**: `src/fact_extractor/ledger/doc_changes.py`. **Must not touch**: anything else.
- **Order and collisions**: first. No other item edits this file.
- **Behaviour change**: none.
- **Open questions**: none.

---

### Item 36a: ruff findings and the small dead Python pieces in outline/, summaries/, structure/   (S · risk low)

This is the part of item 36 that needs no owner answer. It lands before item 27 so CI starts green.

- **Problem**: unused imports, a redefined constant, two undefined names in a test, and counters/exports nothing reads.
- **Verified**:
  - `uvx ruff check --isolated --select E4,E7,E9,F src tests scripts` → 29 findings (ruff 0.17.6): F401 ×13, F811 ×5, F541 ×4,
    E731 ×3, F821 ×2, E741 ×1, F402 ×1. `evals` and `scripts` are clean. `poc/` has 109 (excluded, below).
    src: `api/conflicts.py:13` `rec_list`, `:15` `BadRequest`; `chat/bidrecord.py:19` `Rec`; `chat/headless.py:28` `entries`;
    `outline/draft.py:24` `FILE_KINDS`; F811 `outline/shaping.py:222` `FILE_KINDS = ("form", "attachment", "table")` (same
    value as `prescribed.py:19` `FILE_KINDS = PART_KINDS[1:]`, imported on line 19).
    tests: `tests/foundation/test_llm.py:180,182` F821 `Response` (a nested fake's annotation; never evaluated because of
    `from __future__ import annotations`, so the suite passes); `tests/golden/test_old_matches.py:927` F402 loop var `label`
    shadows an import; plus the F401/F811/F541/E731/E741 list in the scratchpad run (files: test_api_conflict_run.py,
    test_api_facts.py:63, test_api_outline_repair.py:20,33, test_breaches.py:144, test_card_conflict.py:15, test_card_runner.py:122,
    test_chat_refusals.py:256, test_chat_winners.py:35,68, test_listing.py:146, test_outline_edit.py:97, test_outline_edits.py:8,503,
    test_outline_repair.py:15, test_card_results.py:13,121, test_widget_table.py:9).
  - `outline/edits.py:33` `PART_KINDS = ("section", "form", "attachment", "table")` repeats `prescribed.py:18`.
  - `outline/asking.py:50` `prompts_checked: int = 0`, `:86` `self.prompts_checked += 1`: no reader in src or tests
    (`grep -rn prompts_checked`).
  - `outline/draft.py:134` `invariants_checked: int = 0`, `:292` increment: read only by tests
    (`tests/outline/test_outline_draft.py:129`, `test_outline_edits.py:58`).
  - `summaries/answer_hash.py:60` `def answer_hash(...)`: only `tests/summaries/test_answer_hash.py:13` calls it.
  - `summaries/card_results.py:114` `def read_result`: used only by tests (`tests/chat/test_card_conflict.py`, `test_card_runner.py`).
  - `structure/__init__.py` exports `columns_of`, `split_number`, `marker_of`; outside their own modules only
    `tests/structure/test_structure.py:16` imports `split_number, marker_of` from the package; `columns_of` has no outside user.
- **Decision check**: none found (`grep -n "prompts_checked\|invariants\|answer_hash\|read_result" docs/DECISIONS.md`: no hits;
  10.13 describes the answer hash as a concept, not the function).
- **Change**:
  1. Remove the 5 unused src imports above (`ruff check --fix --select F401 src` does exactly these; check the diff).
  2. `outline/shaping.py`: delete line 222 (`FILE_KINDS = ...`); the import on line 19 already provides it.
  3. `outline/edits.py`: change the import on line 30 to `from .prescribed import FILE_KINDS, PART_KINDS` and delete line 33.
  4. `outline/asking.py`: delete the `prompts_checked` field and the `self.prompts_checked += 1` line in `check_buyer_only`.
  5. `outline/draft.py`: keep `invariants_checked` — it is the only proof in those two tests that `check_invariants` ran after
     each change. (The review called it dead; it is a test seam. Say so in the commit message.) **Change of scope: keep.**
  6. `summaries/answer_hash.py`: delete `answer_hash`; in `tests/summaries/test_answer_hash.py` change the local helper to
     `return inputs_for(cited, facts, documents=docs, prompt=prompt).digest()` (import `inputs_for`).
  7. `summaries/card_results.py`: keep `read_result` — one-line, named, used by 8 test lines; replacing it with
     `read_all(bid).get(...)` in tests loses the ID check. **Change of scope: keep** (say so).
  8. `structure/__init__.py`: drop `columns_of`, `split_number`, `marker_of` from the imports and `__all__`;
     `tests/structure/test_structure.py:16` imports them from `fact_extractor.structure.document_map` (`split_number`) and
     `fact_extractor.structure.lists` (`marker_of`).
  9. Tests: fix the 24 test findings: delete unused imports; F541 drop the `f`; E731 turn the lambda into a `def`; E741 rename `l`;
     F811 delete the shadowed import; F402 rename the loop variable at test_old_matches.py:927; F821 add `Response` to the
     `from fact_extractor.llm import (...)` list in tests/foundation/test_llm.py (llm/types.py:26 `class Response`, exported).
- **Delete**: as listed.
- **Tests**: no new tests. Failing-first: n/a.
- **Regenerate**: none (no prompt, no wire change).
- **Done means**: `uvx ruff check --isolated --select E4,E7,E9,F src tests scripts evals` → "All checks passed!";
  `uv run mypy` clean; `OPENAI_API_KEY= uv run pytest -q` all pass.
- **Touches**: the src files above; the test files above. **Must not touch**: `web/e2e/server.py` (uncommitted work of another
  session; it is Python but excluded from ruff until committed).
- **Order and collisions**: after 9. Item 38 may delete tests/golden/test_old_matches.py; if it lands first, skip that fix.
  Item 33 may delete tests/extract/test_split.py/test_json_output.py (not in the findings list). Item 21(c) (other part) changes
  outline/asking.py imports of `json_object`: trivial merge.
- **Behaviour change**: none.
- **Open questions**: none.

---

### Item 27: CI, ruff, pinned Node   (M · risk low)

- **Problem**: nothing checks a push. No `.github/`, no ruff configuration, ruff is not a dev dependency, Node version unpinned.
- **Verified**:
  - `ls .github` → no such directory. `git remote -v` → `git@github.com:biswajith/fact-finder.git` (GitHub). Owner commits to
    main (memory); no branch protection planned.
  - No `.python-version`; the venv is Python 3.13.17; `requires-python = ">=3.11"`, mypy `python_version = "3.11"`.
  - Node: lockfile floors: `react-router` 8.5.3 needs `>=22.22.0` (package-lock.json:2988); `vitest` needs
    `^22.12.0 || ^24.0.0 || >=26.0.0` (:3530; so Node 25 is out). Local Node is 26.13.0.
  - **Each command, run today** (tests in a clean `git archive HEAD` copy with no `.env`, no node_modules, no static build):
    | Command | Result |
    | --- | --- |
    | `uv sync --locked` | ok (0.5 s) |
    | `OPENAI_API_KEY= uv run pytest -q` | **4667 passed in 115 s** (clean copy, so no test needs `.env`, `runs/`, `runs-golden/` or the built web) |
    | `uv run mypy` | **fails: 6 errors** (item 9) |
    | `uvx ruff check --select E4,E7,E9,F src tests scripts evals` | **fails: 29 findings** (item 36a) |
    | `npm ci --offline` (clean copy) | ok, 179 packages |
    | `npm run typecheck` | ok (0.6 s) |
    | `npm test` (vitest) | 40 files, 379 tests passed (1.2 s) |
    | `vite build` | ok (0.8 s; one chunk-size warning) |
    | `npm run lint` | ok (installs ESLint 9 + TS 5 into `$TMPDIR/fact-extractor-lint` on first run, needs network) |
    | `npm run depcheck` | "No depcheck issue" |
  - `npm run gen:types` (regenerates `web/src/api.gen.ts`) was **not** run: it downloads openapi-typescript with `npm exec --yes`.
    `tests/api/test_api_openapi.py` already pins `web/openapi.json`; nothing pins api.gen.ts against it.
- **Decision check**: DECISIONS 15.x (engineering conventions) has no CI entry (`grep -n -i "ci\b\|github\|ruff\|lint" docs/DECISIONS.md`:
  only ESLint/lint mentions in 14.x/15.x about web limits). Add a 15.x entry (below).
- **Change**:
  1. `pyproject.toml`:
     - add `"ruff>=0.17.6",` to `[dependency-groups] dev` (run `uv add --dev "ruff>=0.17.6"` so `uv.lock` is updated);
     - add, after `[tool.pytest.ini_options]`:
       ```toml
       # Lint: ruff's default rule set (pyflakes, and the pycodestyle errors that are not style). poc/ holds experiments
       # and web/ holds the e2e test server, which another session is changing; both are outside the check.
       [tool.ruff]
       target-version = "py311"
       extend-exclude = ["poc", "web"]

       [tool.ruff.lint]
       select = ["E4", "E7", "E9", "F"]
       ```
       Rule set decision: the brief asked for "what passes today plus F401/F811/F841". Nothing passes today in full; ruff's
       default set (above) has 29 findings, all small, fixed in 36a (F841 is in `F`, 0 findings). So: the default set, no ignores.
       Plainer alternative if 36a slips: `select = ["F401", "F811", "F841"]` (18 findings). Do not add `ruff format` or E501
       (the code has 160-character lines on purpose).
  2. `web/.nvmrc`, one line: `26`. (Matches the Node that every check above ran on; satisfies react-router `>=22.22.0` and
     vitest `>=26`.) Do not add `engines` too: one pin, one place.
  3. `.github/workflows/ci.yml` (new):
     ```yaml
     # Every push to main and every pull request: the Python checks and the web checks, no model call anywhere.
     # Playwright is not run here yet (docs/todo.md, "Parked: end-to-end tests").
     name: CI
     on:
       push:
         branches: [main]
       pull_request:
     concurrency:
       group: ci-${{ github.ref }}
       cancel-in-progress: true
     permissions:
       contents: read
     jobs:
       python:
         runs-on: ubuntu-latest
         env:
           OPENAI_API_KEY: ""        # tests use scripted models; an empty key keeps any real call from starting
           ANTHROPIC_API_KEY: ""
         steps:
           - uses: actions/checkout@v5
           - uses: astral-sh/setup-uv@v6
             with:
               python-version: "3.13"
               enable-cache: true
           - run: uv sync --locked
           - run: uv run ruff check src tests scripts evals
           - run: uv run mypy
           - run: uv run pytest -q
       web:
         runs-on: ubuntu-latest
         defaults:
           run:
             working-directory: web
         steps:
           - uses: actions/checkout@v5
           - uses: actions/setup-node@v5
             with:
               node-version-file: web/.nvmrc
               cache: npm
               cache-dependency-path: web/package-lock.json
           - run: npm ci --no-audit --no-fund
           - run: npm run typecheck
           - run: npm run lint
           - run: npm run depcheck
           - run: npm test
           - run: npx vite build --outDir "$RUNNER_TEMP/static" --emptyOutDir
     ```
     Notes for the implementer: check the current major of each action on the day (checkout, setup-uv, setup-node) and use it.
     The build goes to `$RUNNER_TEMP` so the job never depends on `src/fact_extractor/api/static`. `--locked` fails the job when
     `uv.lock` is out of date with pyproject (intended).
     Optional later step (not now): `npm run gen:types && git diff --exit-code src/api.gen.ts` once the owner accepts a network
     download in CI; today nothing pins api.gen.ts.
  4. README "Tests" block (README.md:180-185): add `uv run ruff check src tests scripts evals` and say CI runs the same
     (exact text in item 30). Add "Node 26 (`web/.nvmrc`)" to README Setup requirements (README.md:38: "Node.js with npm" →
     "Node.js 26 (`web/.nvmrc`) with npm").
  5. `docs/DECISIONS.md` §15: new entry, next number: "**CI runs every check that calls no model** (2026-12-xx). On each push to
     main and each pull request: ruff (the default rule set), strict mypy, the Python tests with an empty key, and the web's
     typecheck, lint, depcheck, unit tests and build, on Node 26 (`web/.nvmrc`). Playwright is not in CI while the e2e specs are
     parked. Why: mypy was broken on main for a day (733b5ea) with nothing to say so."
- **Playwright in CI: not yet.** Why: the owner parked e2e (docs/todo.md "Parked: end-to-end tests"); four untracked specs and
  edits to `server.py`/`helpers.ts` are another session's work in progress; `screenshots.spec.ts` posts to a removed route and
  changes Durham (item 39); it needs browser installs and a scripted server (~minutes). Revisit after item 39 and the parked specs land.
- **No pre-commit**: CI is enough for one committer; a hook duplicates it. Say so; owner may add later.
- **Delete**: nothing.
- **Tests**: the workflow itself. Failing-first: push a branch (or run `act` locally if installed) with one F401 added → the
  python job fails at ruff. Simplest proof the owner can do: after the first push, open the Actions tab and see both jobs green.
- **Regenerate**: `uv.lock` (by `uv add --dev`).
- **Done means**: locally, in order: `uv sync --locked && uv run ruff check src tests scripts evals && uv run mypy &&
  OPENAI_API_KEY= uv run pytest -q`; and `cd web && PATH=/home/biswa/.local/node/bin:$PATH npm ci && npm run typecheck &&
  npm run lint && npm run depcheck && npm test && npx vite build --outDir /tmp/x --emptyOutDir`. All green. Then the first push
  shows two green jobs.
- **Touches**: `.github/workflows/ci.yml` (new), `web/.nvmrc` (new), `pyproject.toml`, `uv.lock`, `README.md`, `docs/DECISIONS.md`.
  **Must not touch**: `web/e2e/*`.
- **Order and collisions**: after 9 and 36a (else red). Item 30 also edits README (same "Tests" block): do 27's README lines
  here and 30's after.
- **Behaviour change**: none in the app.
- **Open questions for the owner**: (1) Python 3.13 only, or also 3.11 (the declared floor)? Default: 3.13 only (what runs here);
  a 3.11 matrix doubles the 2-minute job. (2) Gate on api.gen.ts later? Default: not now.

---

### Item 26-Also (a): STANDARD_KEYS and clean_key move to domain/keys.py   (S · risk low)

- **Problem**: chat, ledger and the home chat import key rules from `extract/label.py` (the LABEL prompt module) only to get the
  list of standard keys and the key cleaner.
- **Verified**: `extract/label.py:26-34` `STANDARD_KEYS = (...)`, `:120-127` `_KEY_PART` and `def clean_key`. Importers:
  `chat/home/args.py:9`, `chat/home/bidtool.py:13` (`STANDARD_KEYS`); `chat/tools_write.py:13`, `ledger/service.py:30`,
  `extract/label_json.py:19` (`clean_key`); `tests/extract/test_label.py:37` (`label.clean_key`). `domain/` has no `keys.py`
  (`bid/keys.py` is the settling code, a different thing).
- **Decision check**: DECISIONS 8 (keyed values) describes the key form, no module placement; none conflicts.
- **Change**:
  1. New `src/fact_extractor/domain/keys.py`:
     ```python
     """The keys a value is stored under: `thing.attribute`, lowercase words joined by hyphens, and the keys every bid has."""

     from __future__ import annotations

     import re

     # Keys every bid has. A value stated under one of these in the RFP, a call and the team's notes is found
     # again by the key alone, with no step that matches documents to each other.
     STANDARD_KEYS = (  # moved verbatim from extract/label.py
         ...
     )

     _KEY_PART = re.compile(r"[^a-z0-9]+")


     def clean_key(text: str) -> str:
         """A key as stored: `thing.attribute`, lowercase words joined by hyphens. "" when it is not one."""
         parts = [_KEY_PART.sub("-", p.lower()).strip("-") for p in text.strip().strip("`").split(".")]
         return ".".join(parts) if len(parts) >= 2 and all(parts) else ""


     __all__ = ["STANDARD_KEYS", "clean_key"]
     ```
  2. `extract/label.py`: delete the moved block and `_KEY_PART`; add `from ..domain.keys import STANDARD_KEYS, clean_key`
     (it still uses both: line 62 and line 139).
  3. Re-point the importers: `chat/home/args.py`, `chat/home/bidtool.py` → `from ...domain.keys import STANDARD_KEYS`;
     `chat/tools_write.py`, `ledger/service.py` → `from ..domain.keys import clean_key`; `extract/label_json.py:19` drop
     `clean_key` from the `.label` import and add `from ..domain.keys import clean_key` (skip if item 33 deleted the file).
  4. `tests/extract/test_label.py:37` → `from fact_extractor.domain.keys import clean_key` and call it directly.
- **Delete**: the old definitions in label.py.
- **Tests**: existing ones. Failing-first: n/a (move).
- **Regenerate**: prompt snapshots must not change (the LABEL rules text still fills `keys` from the same tuple): run
  `OPENAI_API_KEY= uv run pytest -q tests/test_prompt_snapshot.py` and expect pass.
- **Done means**: full pytest, mypy, ruff; `grep -rn "extract.label import .*\(STANDARD_KEYS\|clean_key\)" src` → only label_json if kept.
- **Touches**: `domain/keys.py` (new), `extract/label.py`, `extract/label_json.py`, `chat/home/args.py`, `chat/home/bidtool.py`,
  `chat/tools_write.py`, `ledger/service.py`, `tests/extract/test_label.py`, README packages row for `domain` (item 30 text says
  "keys" already).
- **Order and collisions**: item 33 deletes label_json.py (then step 3's last part goes). Items 12/13 (part B) edit
  `chat/tools_write.py` and `chat/args.py`: import-line merge only. Ayar cites `extract/label.py:4-5` (docstring, unmoved).
- **Behaviour change**: none.

### Item 26-Also (b): the nine `Settings.load()` fallbacks in model-client constructors   (M · risk med)

- **Problem**: a model client built without a model name reads the environment itself, so the model it uses can differ from the
  one the entry point read (and a test that forgets a name reads the developer's environment).
- **Verified** (`grep -rn "Settings.load()" src/fact_extractor/llm`): `openai_client.py:49`, `completion.py:35`, `picture.py:54`,
  `chat.py:127`, `embed.py:37` (`embed_model`), `decisions.py:90` (`decisions_model`), `anthropic_text.py:72,101,144`,
  `anthropic_chat.py:233`. Callers that rely on the fallback: `ledger/consistency.py:86` `OpenAIDecisionsClient()` (lazy, in
  `Checker.decisions`), `chat/judge.py:39` `client or OpenAIDecisionsClient()`, `scripts/rebuild_bid.py:124` `OpenAIClient()`;
  tests: `tests/chat/test_chat_plan.py:47` `Judge()`, `tests/foundation/test_anthropic_text.py:233-234`
  `AnthropicCompletion(log=log)`, `AnthropicPicture(log=log)` (it monkeypatches `anthropic_text.Settings.load` for that),
  `tests/chatkit.py:132` and `tests/golden/test_old_matches.py:292-306` `OpenAIDecisionsClient(invoker=...)`.
  `Checker()` with no client is built at `api/services.py:164`, `cli.py:342,403`, `eval/chat_eval.py:604`, `scripts/rebuild_bid.py:124`.
  Out of scope, left as is: `require_key`/`anthropic_common.py:34` (key checks, same as the SDK reading its own key) and the
  `settings or Settings.load()` in chat/ (holder, headless, explore, turn, home/turn: part D/B files).
- **Decision check**: settings.py docstring (lines 3-5) states the fallback as design ("a chat or model client built without one
  calls `Settings.load()` itself"); DECISIONS 13.x: `grep -n "Settings.load" docs/DECISIONS.md` → none. Update the docstring.
- **Change**:
  1. In each of the nine constructors make the model required: `def __init__(self, model: str, timeout: float = ..., *, ...)` and
     `self.model = model`; drop the `Settings` import where it becomes unused (`openai_client.py`, `completion.py`, `picture.py`,
     `embed.py`, `decisions.py`, `anthropic_chat.py`; `chat.py` and `anthropic_text.py`/`anthropic_common.py` keep it for
     `require_key`).
  2. `chat/judge.py`: `Judge.__init__(self, client: DecisionsClient, *, min_confidence=...)` (client required);
     `planning_from(settings, client=None)` builds `Judge(client or OpenAIDecisionsClient(settings.decisions_model))`.
  3. `ledger/consistency.py` `Checker`: `__init__(self, client: DecisionsClient, threshold=THRESHOLD)`; `decisions()` returns
     `self._client` (the lazy build goes: `OpenAIDecisionsClient` is already lazy — it builds langchain and checks the key on
     first call, decisions.py:95-99). Callers: `api/services.py:164` → `Checker(OpenAIDecisionsClient(settings.decisions_model))`;
     `cli.py:342` → `OpenAIDecisionsClient(settings.decisions_model) if settings.has_openai_key else None`; `cli.py:403` →
     `Checker(OpenAIDecisionsClient(settings.decisions_model)) if settings.has_openai_key else None`; `eval/chat_eval.py:604` →
     `Checker(OpenAIDecisionsClient(settings.decisions_model))`; `scripts/rebuild_bid.py:124` → read `Settings.load()` after
     `apply_dotenv` and pass `.model` / `.decisions_model`.
  4. Tests: `test_chat_plan.py:47` → `Judge(OpenAIDecisionsClient("gpt-6-luna"))`; `test_anthropic_text.py:226-234` → pass
     `"claude-haiku-5-5"` and drop the `Settings.load` monkeypatch's `model` attribute (keep `has_anthropic_key`);
     `tests/chatkit.py:132`, golden 292-306 → `OpenAIDecisionsClient("m", invoker=...)`. mypy and a test run will list any other.
  5. `settings.py` docstring lines 3-5 → "`Settings.load()` reads the environment into a frozen value. The entry points (the CLI,
     `create_app`, the scripts) read it once and pass the models down: no model client reads it. No other module reads
     `os.environ` (a test enforces it). A `.env` file fills only what the environment leaves unset." **Keep the line count of the
     docstring the same (it is 6 lines today)**: Ayar cites `settings.py:24` and `:189`.
- **Delete**: the fallbacks; `Checker`'s lazy branch; `Judge`'s default.
- **Tests**: new in `tests/foundation/test_llm.py`: `test_no_model_client_reads_the_environment_for_its_model` — parametrize the
  nine classes, `inspect.signature(cls).parameters["model"].default is inspect.Parameter.empty`. Failing-first: restore
  `model: str | None = None` on one → red.
- **Regenerate**: none.
- **Done means**: `grep -rn "Settings.load()" src/fact_extractor/llm` → only `chat.py:68` (`require_key`); mypy, ruff, pytest.
- **Touches**: the 7 llm files, `chat/judge.py`, `ledger/consistency.py`, `api/services.py`, `cli.py`, `eval/chat_eval.py`,
  `scripts/rebuild_bid.py`, `settings.py`, the tests named.
- **Order and collisions**: item 17 (part D) rewires `cli.py:315-345` and `scripts/rebuild_bid.py:69-93`; whichever lands second
  carries the `Checker(...)` change. Item 21e edits the same llm constructors' files: do (b) first, then 21e. Item 38 may delete
  the golden test.
- **Behaviour change**: none for users (every entry point already passes `settings.model`). A script or harness that built a
  client with no model now gets a TypeError (the harness facade takes its own client: unaffected).
- **Open questions**: none.

### Item 26-Also (c): FILE_KINDS / PART_KINDS duplicates in outline/
Done in 36a steps 2-3 (`shaping.py:222` deleted, `edits.py:33` deleted and imported). Nothing else.

---

### Item 21(e): one helper for OpenAI usage and one SDK-error mapping in llm/   (M · risk med)

- **Problem**: four OpenAI clients each parse token usage; the completion, chat, embedding (and Anthropic chat) clients let raw SDK
  errors out while the extraction and picture clients map them to `RateLimited`/`CallFailed`. Callers see two kinds of error for
  the same failure.
- **Verified**: usage parsing at `openai_client.py:74-80`, `picture.py:99-102`, `completion.py:66-69`, `chat.py:93-98`
  (`_usage_of`, which keeps `cached_tokens=None` when the API sends no details; the others use 0). Error mapping:
  `openai_client.py:85-88` and `picture.py:95-98` map; `completion.py:58-70` (no try), `chat.py:141-174` (no try),
  `embed.py:51-58` (no try), `anthropic_chat.py:260-270` (no try) do not; `decisions.py:108-113` maps `RateLimitError`/`APIError`.
  Anthropic already has the shared pair: `anthropic_common.py:68` `usage_of`, `:79` `failure`. No code outside llm/ catches an
  SDK error type (`grep -rn "APIError\|RateLimitError" src --include=*.py | grep -v llm/`: none); callers catch `Exception`.
  Tests asserting raw SDK errors: none (`grep -rn "RateLimitError\|APIError" tests`: only fakes raising them into mapped clients).
- **Decision check**: DECISIONS 13.9 "One model-client stack ... one retry policy" (this completes it). Review-2026-12-02 P3.3
  (`llm/_sdk.py`) is the same idea; this plan does the smaller part (usage + errors), not a shared SDK factory.
- **Change**:
  1. New `src/fact_extractor/llm/openai_common.py` (mirrors `anthropic_common.py`; SDK imported lazily so `import fact_extractor.llm`
     stays light — a test pins that):
     ```python
     """What every OpenAI client shares: the token counts of an answer, and the app's error for an SDK error."""

     from __future__ import annotations

     from typing import TYPE_CHECKING

     from ..domain.usage import Usage
     from .errors import CallFailed, RateLimited

     if TYPE_CHECKING:
         import openai
         from openai.types import CompletionUsage


     def usage_of(u: CompletionUsage | None) -> Usage:
         """All input tokens, the part read from the prompt cache (0 when the API does not say), and the output tokens."""
         if u is None:
             return Usage()
         details = u.prompt_tokens_details
         return Usage(u.prompt_tokens, (details.cached_tokens or 0) if details else 0, u.completion_tokens)


     def failure(e: openai.OpenAIError | TimeoutError) -> RateLimited | CallFailed:
         """The app's error for an SDK error: a rate limit is RateLimited (backed off by `llm.retry`), the rest CallFailed."""
         import openai

         return RateLimited(str(e)) if isinstance(e, openai.RateLimitError) else CallFailed(str(e))
     ```
  2. `openai_client.py` `complete`: `usage = usage_of(chunk.usage)` inside `if chunk.usage:`; replace the two `except` clauses with
     `except (openai.APIError, TimeoutError) as e: raise failure(e) from e`. `picture.py` `_read`: same, and
     `return r.choices[0].message.content or "", usage_of(r.usage)`.
  3. `completion.py` `_ask`: wrap `create(...)` in `try/except (openai.APIError, TimeoutError) as e: raise failure(e) from e`
     (import openai locally as `_sdk` does); `usage_of(r.usage)`.
  4. `chat.py`: `_usage_of(chunk, model)` becomes
     `u = usage_of(chunk.usage); return ChatUsage(u.input_tokens, u.cached_tokens, u.output_tokens, model) if chunk.usage else None`;
     in `stream`, wrap the `for attempt ...` loop body's `_open` + `play` iteration in `try/except (openai.APIError, TimeoutError)
     as e: raise failure(e) from e` (import openai at the top of `stream`). Keep `require_key`'s ModelUnavailable outside the try.
  5. `embed.py` `embed`: wrap `embeddings.create` the same way.
  6. `decisions.py` `attempt`: `except openai.APIError as e: raise failure(e) from e` (one clause; same mapping as today).
  7. `anthropic_chat.py` `stream`: wrap the `async with self._open(...)` block in
     `except (anthropic.APIError, TimeoutError) as e: raise failure(e) from e` using `anthropic_common.failure` (refusals stay
     `CallFailed` as today).
  8. `retry.py` docstring line 2 is unchanged here (item 6 edits it).
- **Delete**: the four inline usage blocks; the per-client `except openai.RateLimitError` pairs.
- **Tests** (`tests/foundation/test_llm.py`, reuse its fakes `_fake_sdk`, `_picture_sdk`, the chat fake used at :284, and the
  embedder at :543):
  - `test_every_openai_client_maps_sdk_errors_to_ours` — parametrize (completion `ask`, chat `stream` drained, embedder `embed`)
    × (`openai.RateLimitError(...)` → `RateLimited`, `openai.APIConnectionError(...)` → `CallFailed`); build requests as the
    existing `test_the_client_maps_sdk_errors_to_ours` does (:250-258).
  - `test_usage_of_counts_cached_tokens_as_zero_when_the_api_gives_no_details` — `usage_of(SimpleNamespace(prompt_tokens=5,
    completion_tokens=2, prompt_tokens_details=None))` → `Usage(5, 0, 2)`; and `None` → `Usage()`.
  - In `tests/foundation/test_anthropic_text.py` (or the chat file for Anthropic), one case: AnthropicChat stream raising
    `anthropic.RateLimitError` → `RateLimited`.
  Failing-first: remove the try in `completion._ask` → the completion cases go red (raw `openai.RateLimitError`).
- **Regenerate**: none.
- **Done means**: pytest, mypy, ruff; `grep -rn "prompt_tokens_details" src` → only `openai_common.py`.
- **Touches**: `llm/openai_common.py` (new), `openai_client.py`, `picture.py`, `completion.py`, `chat.py`, `embed.py`,
  `decisions.py`, `anthropic_chat.py`, `tests/foundation/test_llm.py`, `tests/foundation/test_anthropic_text.py`,
  `docs/AGENTS.md` §1 (one line: "Every client maps the SDK's errors to `RateLimited` or `CallFailed` (`llm/openai_common.py`,
  `llm/anthropic_common.py`)").
- **Order and collisions**: after 26-Also(b) (same constructors). Item 1 (part A) edits `llm/chat.py:153` (`tool_choice`) and
  `llm/scripted.py`: merge-only. Item 6 edits `picture.py`'s neighbour `extract/pictures.py` and `retry.py`: do 21e first.
- **Behaviour change**: (1) completion, chat, embedding and Anthropic chat failures now reach callers as `CallFailed`/`RateLimited`
  with the SDK message; the logged error class changes (e.g. a card's error reads "CallFailed: Connection error." instead of
  "APIConnectionError: Connection error."). No caller branches on the type. (2) the OpenAI chat's `ChatUsage.cached_tokens` is 0,
  not null, when the API sends no `prompt_tokens_details` (the Anthropic chat already gives 0); the chat log's `cached_tokens`
  field shows 0 then.
- **Open questions**: keep `null` for "unknown cached tokens" in the chat log? Default: no, 0 like every other client.

---

### Item 6 (+ item 41's rate-limited picture test): picture calls retried   (S · risk low)

- **Problem**: one rate limit or one dropped connection while reading a picture leaves it unread for good (the document reads on,
  the facts in the picture are lost); extraction calls in the same read are retried.
- **Verified**: `extract/pictures.py:208-219`:
  ```python
  async def _ask(self, call: PictureCall, u: Unit, report: PictureReport) -> Reading | None:
      try:
          async with self._gate:
              text, usage = await self.client.read(call)
      except Exception as e:  # one picture that fails does not stop the document: it stays unread
  ```
  `llm/retry.py:1-2` says "the chat, the completions, the picture and the embedder are not retried". Both picture clients map
  errors (`picture.py:95-98`; `anthropic_text.py:184-185` via `failure`). `call_with_retry` (retry.py:36) retries `RateLimited`
  with backoff up to 5 times and `CallFailed`/timeout once. Extraction builds its policy as
  `RetryPolicy(cfg.rate_limit_retries, cfg.backoff_base, 1, _NO_LIMIT)` (extract/calls.py:111). `PictureReader(...)` is built in
  `api/jobs.py:68`, `cli.py:118`, tests.
- **Decision check**: DECISIONS 1.15 "A picture that cannot be taken from the file ... or whose call fails stays an unread
  `(picture)` unit; the document is still read." Still true after the retries; add "after the retries" (below). 13.9 "one retry
  policy" supports using `call_with_retry`.
- **Change** (`src/fact_extractor/extract/pictures.py`):
  1. Import: `from ..llm.retry import RetryPolicy, call_with_retry`.
  2. Module constant: `_NO_LIMIT = 1e9  # the client's own timeout (120 s) times a call; the policy's must not cut it shorter`.
  3. `PictureReader.__init__(self, client, layout, *, concurrency: int = 8, policy: RetryPolicy = RetryPolicy(timeout=_NO_LIMIT))`;
     store `self._policy = policy`.
  4. `_ask`:
     ```python
     async def _ask(self, call: PictureCall, u: Unit, report: PictureReport) -> Reading | None:
         async def attempt() -> tuple[str, Usage]:
             async with self._gate:  # the slot is held for one call, never across a backoff
                 return await self.client.read(call)

         try:
             text, usage = (await call_with_retry(attempt, self._policy)).value
         except Exception as e:  # one picture that fails does not stop the document: it stays unread
             report.failed.append(f"{u.id}: {type(e).__name__}: {e}"[:300])
             return None
         ...  # unchanged below
     ```
     (`Usage` from `..domain.usage`.) An answer that is not a reading is still not retried (not a call failure).
  5. `llm/retry.py` docstring lines 1-2 → "The retry policy of the extraction, picture and Decisions calls. The SDK clients are
     built with `max_retries=0`, so this is the only place a call is repeated; the chat, the completions and the embedder are not
     retried: a failure reaches the caller." Keep it two lines: **Ayar cites `retry.py:20-24` and `:48-52`.**
     `llm/__init__.py:5` "Only the extraction and Decisions calls are retried" → "Only the extraction, picture and Decisions calls
     are retried".
  6. DECISIONS 1.15 bullet "It uses its own client ..." append: "A call that fails is retried like an extraction call (a rate
     limit backed off up to 5 times, any other failure once); only then does the picture stay unread (2026-12-xx)."
  7. docs/AGENTS.md §1 `OpenAIPicture` row: "..., not streamed, retried by `llm/retry.py`. The only call that sends an image".
- **Delete**: nothing.
- **Tests** (`tests/extract/test_picture_reading.py`; fakes: `Scripted(readings=[...])`, `_word`, `_read`; give `_read` a
  `policy` pass-through: `PictureReader(client, layout, policy=RetryPolicy(backoff_base=0, timeout=1e9))`):
  - `test_a_rate_limited_picture_is_asked_again_and_read` (item 41): `Scripted(readings=[RateLimited("slow down"), SCOPE])`,
    one picture → `report.read == 1`, `report.failed == []`, `len(client.pictures) == 2`, reading units present.
  - `test_a_picture_call_that_fails_twice_stays_unread`: `readings=[CallFailed("timeout"), CallFailed("timeout")]`, one picture →
    2 calls, `report.failed == ["p1.f1: CallFailed: timeout"]`, no `_pictures` folder.
  - Rewrite `test_a_failed_or_bad_answer_leaves_the_picture_unread_and_stores_nothing` (:79-84): today it scripts
    `[CallFailed("timeout"), "not json"]` for two pictures run at once; with a retry the order of calls decides which picture gets
    which answer. Split it: the bad-answer half uses one picture and `["not json"]` (1 call, not retried); the failure half is the
    new test above.
  Failing-first: put the direct `self.client.read(call)` back → the rate-limit test fails (`failed` holds "RateLimited").
- **Regenerate**: none (no prompt change; `READ_VERSION` unchanged).
- **Done means**: `OPENAI_API_KEY= uv run pytest -q tests/extract/test_picture_reading.py tests/bid/test_process.py
  tests/api/test_api_exhibits.py`, then full pytest, mypy, ruff; `tests/test_ayar_citations.py` passes.
- **Touches**: `extract/pictures.py`, `llm/retry.py`, `llm/__init__.py`, `tests/extract/test_picture_reading.py`,
  `docs/DECISIONS.md` (1.15), `docs/AGENTS.md`.
- **Order and collisions**: after 21e. Review-2026-12-02 B9 (completions/chat not retried; F8's Durham run lost 3 cards to
  provider 5xx) stays open for those clients — see item 29.
- **Behaviour change**: a picture call that hits a rate limit or a passing error is asked again (more calls, and up to ~31 s of
  backoff on a rate-limited picture); a reading that used to be lost is now made. The call log shows each failed attempt.
- **Open questions**: none.

---

### Item 32: test-RFP names in code and help, and a check over every prompt   (S · risk low)

- **Problem**: comments and CLI help in src name the test bids; the "no test-bid name" check covers only the 12 card prompts.
- **Verified** (`grep -rniE "\b(durham|ulster|caldera)\b|oracle|info-tech|springfield" src/fact_extractor --include=*.py`):
  `summaries/fingerprint.py:134` "(Caldera, "proposals are due 2026-11-20", 2026-12-05)"; `extract/calls.py:9` "on Durham";
  `read/pdf.py:235` "TheproponentmustbeanOracleapproved"; `cli.py:731,741,749` help "evals/.../durham.yaml";
  `chat/fastpath.py:4` "of a 14 s Caldera turn" and `:30` "Caldera's dates turn"; **also** (missed by the review)
  `chat/winners.py:5` "(4 of 5 runs on Caldera)", `chat/breakdown.py:5` "on Caldera", `chat/tools_write.py:129` "(Caldera, 2026-12-05",
  `eval/chat_eval.py:3`, `eval/conflict_eval.py:3`, `eval/search_eval.py:3` (docstrings naming `evals/.../durham.yaml`),
  `text/words.py:7,51` "Info-Tech" (the test notes' firm). **Markdown**: no `.md` under `src/fact_extractor` names any of them
  today (`grep -rliE "durham|ulster|caldera|oracle|springfield|info-tech" src/fact_extractor --include=*.md`: none).
  The check: `tests/summaries/test_card_defs.py:12` `TEST_NAMES = (...)`, `:46-49` loops `D.SHIPPED` only.
  Prompt folders: `src/fact_extractor/{bid,chat,eval,extract,matrix,outline,summaries}/prompts`, plus `playbooks/*.md`,
  `playbooks/shared/*.md`, `chat/home/prompts` if present (the test below finds them by walking).
- **Decision check**: CLAUDE.md "No words, names, numbers or examples from a test RFP (Durham, Ulster, Caldera) in prompts, code
  rules or tool messages." Comments that cite a run as the reason (as DECISIONS does) are history; the owner's rule is about what
  the model or the user sees, but the item asks to clean them, and a uniform rule is easier to test. Keep the evidence by saying
  "a test bid" and the date.
- **Change**:
  1. Reword (no behaviour change; none of these strings reaches a model — verify each is a comment, docstring or argparse help):
     - fingerprint.py:134 → `... read as choosing it (seen on a test bid, 2026-12-05).`
     - calls.py:9 → `asked again (two statement calls did that on a test bid, and the second answer was the same).`
     - pdf.py:235 → `so many PDFs come out as "Thebiddermustbecertified". The words split on those gaps.` (same length class)
     - cli.py:731/741/749 → `help="the cases file, YAML (evals/chat/<bid>.yaml)"`, `(evals/conflicts/<bid>.yaml)`,
       `(evals/search/<bid>.yaml)`.
     - fastpath.py:4 → "of a 14 s turn on a test bid"; :30 → `CARRY_MAX = 40  # facts handed over to the next message: a dates turn
       on a test bid read about 40`.
     - winners.py:5, breakdown.py:5, tools_write.py:129 → "on a test bid" with the date kept.
     - chat_eval.py:3, conflict_eval.py:3, search_eval.py:3 → "`evals/chat/<bid>.yaml`" etc.
     - text/words.py:7,51 → use a neutral hyphenated name, e.g. `"Acme-Tech" gives acme, tech, acmetech`; `'Acme-Tech', 'acme tech'
       and 'ACME TECH'`. **Check**: words.py's docstring examples may be mirrored by a test in tests/foundation/test_words.py —
       leave tests alone (tests may name test bids).
  2. New `tests/architecture/test_no_test_bid_names.py`:
     ```python
     """No prompt, playbook or source file of the app names a test bid, its buyer or its notes' firm (CLAUDE.md: general, never
     tuned to one RFP). Tests and evals may name them; the app may not."""

     from __future__ import annotations

     import re
     from pathlib import Path

     import pytest

     from source import PKG

     TEST_NAMES = ("durham", "ulster", "caldera", "info-tech", "oracle", "springfield")  # the test bids, their buyers, their notes' firm
     NAMED = re.compile(r"\b(" + "|".join(re.escape(n) for n in TEST_NAMES) + r")\b", re.I)
     FILES = sorted(p for p in PKG.rglob("*") if p.suffix in (".md", ".py") and "__pycache__" not in p.parts
                    and "static" not in p.relative_to(PKG).parts)


     @pytest.mark.parametrize("path", FILES, ids=lambda p: str(p.relative_to(PKG)))
     def test_no_app_file_names_a_test_bid(path: Path) -> None:
         found = sorted({m.group(1).lower() for m in NAMED.finditer(path.read_text(encoding="utf-8"))})
         assert not found, f"{path.relative_to(PKG)} names {', '.join(found)}: say it in general words"
     ```
     (`source.PKG` is the package root used by the other architecture tests. One test id per file, like the other rules: about
     300 more ids; if the owner minds the count — item 40's hygiene note — use one test that lists every offender instead.)
  3. `tests/summaries/test_card_defs.py`: delete `TEST_NAMES` and `test_no_card_prompt_names_a_test_bid_or_its_buyer` (the card
     prompts are `.md` files under `summaries/prompts/cards`, now covered). Check `card.prompt` for a system card can also be a
     bid's override — no: SHIPPED is the shipped set only.
  4. `api/static/` is excluded (built bundle).
- **Delete**: the card-only test and its constant.
- **Tests**: the new architecture test. Failing-first: add "Durham" to any prompt `.md` → red naming the file.
- **Regenerate**: none (no prompt text changes). `tests/test_ayar_citations.py`: Ayar cites `read/pdf.py:3-4` and `cli.py:270-274,
  322-324`; the edits above do not add or remove lines (keep each reworded comment to its current line count).
- **Done means**: `OPENAI_API_KEY= uv run pytest -q tests/architecture tests/summaries/test_card_defs.py tests/test_ayar_citations.py`,
  then full suite; `grep -rniE "durham|ulster|caldera" src/fact_extractor --include=*.py` → none.
- **Touches**: the 13 src files above, `tests/architecture/test_no_test_bid_names.py` (new), `tests/summaries/test_card_defs.py`.
- **Order and collisions**: item 26 (cli split) moves the help strings: do 32 first. Item 22 (part D) edits `chat/points.py`
  (not named here). Item 11 (prompt wording) needs owner approval; this item changes no prompt.
- **Behaviour change**: `--help` of three eval commands shows `<bid>` instead of a file name.
- **Open questions**: should `.py` comments be in the check at all? Default: yes (one rule, enforced everywhere in the app).

---

### Item 35: library suggestions are dead; remove them   (S · risk low)

- **Problem**: the Overview can offer "library" cards read from `runs/_widgets/library.json`, but nothing in the app writes that
  file any more; the code, a path and two tests keep a dead feature alive.
- **Verified**:
  - Writers of `library.json`: `grep -rn "library" src web/src` → only readers: `summaries/widgets.py:114-116` `read_library`,
    `store/layout.py:255-257` `def library`, `:23` docstring. The only writer is `tests/overviewkit.py:41-46` `library_widget`.
    No route, tool or web call writes it (the widget define/propose routes are gone, F8).
  - Library-only code: `summaries/widgets.py:28` `WRITTEN`, `:106-108` `portable`, `:114-116` `read_library`;
    `summaries/suggestions.py:26` `MAX_LIBRARY`, `:27` `MIN_FACTS`, `:76-82` `_library_candidates`, `:85-87` `_library_suggestion`,
    `:118-121` the `library` list in `suggestions`, `:125-133` the library branch of `card_spec` ("or a library widget"),
    docstring `:6-7`. `scope_of`/`select` stay (`_document_suggestions` uses them, suggestions.py:52,68); in `scope_of` the
    `fact_ids` part exists only for library/pinned widgets but `select` still reads it — leave both (no behaviour gain).
  - `summaries/card_defs.py:24` `ORIGINS = ("bid", "library")` and `CardDef.origin` (`:37`, checked at `:44-45`): no code reads
    `.origin` (`grep -rn "\.origin" src/fact_extractor/summaries src/fact_extractor/chat src/fact_extractor/api/cards.py`: none);
    every card has origin "bid". Test `tests/summaries/test_card_defs.py:32` passes `origin="web"` as a bad value.
  - Card kind `"pinned"` (`card_defs.py:23`, `card_results.py:189` STORED_KINDS, `api/wire_cards.py:34`): **keep.** DECISIONS
    10.16 says "pinning from the chat is removed until it is rebuilt", and the F-plan's owner answer 18 (pin Bids-page tables and
    charts to a bid's Overview) is still open. A stored "pinned" card must still read. The review's "no longer created" is true
    but the kind is reserved.
  - Ledger `add_library` (`ledger/entries.py:148,175,192`): an old log may hold such entries; replay must keep reading and
    describing them. **Keep.**
  - Web: `lib/arrangementView.ts:62,83` (`'library'` why-kind), `overview/OverviewPage.tsx:44`, `arrangementView.test.ts:47`:
    the server never sends a why of kind `library` (`grep -rn "\"library\"" src`: only `ORIGINS`). That is web dead code (item 36
    web half, other part); list it there.
  - Tests: `tests/summaries/test_overview_planner.py:160-176` (two library tests), helper `tests/overviewkit.py:41-46`
    (`library_widget`), imported at `test_overview_planner.py:5`.
- **Decision check**: DECISIONS 10.13 (card "origin (the bid's own file, or the library every bid shares)"), 10.14 bullet
  "Suggestions ... a library card the bid does not show when its description would pick at least 3 facts" and "Gone: the
  library auto-pick call". Both need a note; 10.11's "library pick" text is already marked replaced. WEB_UI.md:339,379 mention
  the library.
- **Change**:
  1. `summaries/suggestions.py`: delete `MAX_LIBRARY`, `MIN_FACTS`, `_library_candidates`, `_library_suggestion`; `suggestions()`
     returns `[s for s in found if text(s, "id") not in declined]`; `card_spec` drops the library branch:
     `raise BadRequest(f"no suggested card {key!r}")` when `shipped` is None or not `suggested`. Docstring: drop the library bullet.
  2. `summaries/widgets.py`: delete `WRITTEN`, `portable`, `read_library` and the `Layout`/`read_json_or`/`recs` imports they used;
     module docstring (lines 1-10) → "The scope that picks facts for a suggested card (`suggestions.py`), the column limits of a
     chat table, and the cards the Overview may show besides the system ones (`card_ids`)." (Remove the docs/overview-widgets-
     proposal.md link: that doc is archived by item 40.)
  3. `store/layout.py`: delete `def library` (:255-257), the `WIDGETS = "_widgets"` constant if unused after, and the
     `_widgets/library.json` lines of the docstring (done with item 30's docstring rewrite).
  4. `summaries/card_defs.py`: delete `ORIGINS`, the `origin` field and its check; docstring lines 3, 11-13 lose "origin".
     `tests/summaries/test_card_defs.py:32`: drop the `origin="web"` case.
  5. Tests: delete `test_a_library_widget_that_picks_three_facts_is_offered_with_its_description_as_the_prompt` and
     `test_at_most_three_library_widgets_are_offered_and_a_declined_one_is_not`; delete `library_widget` from
     `tests/overviewkit.py` and its import. Add `test_card_spec_refuses_a_key_that_is_not_a_suggested_card` (a key like
     "wg_0000000000" → BadRequest "no suggested card").
  6. Docs: DECISIONS 10.13 — strike "and an origin (the bid's own file, or the library every bid shares)"; 10.14 — after the
     Suggestions bullet add "*Amended 2026-12-xx: library cards are no longer offered; nothing wrote the library since F8 removed
     the widget editor.*" and delete "a library card the bid does not show ... (at most 3 at a time; its description becomes the
     card's prompt), and". WEB_UI.md:339 drop "and the shared library"; :379 delete the `_widgets/library.json` row.
     summaries/profiles.py:4 "(a library widget)" → "(a card added to the bid)"; planner.py:12 drop ", library cards".
- **Delete**: as above. `scope_of`/`select` stay.
- **Tests**: as in step 5. Failing-first for the new test: restore the library branch → "no suggested card" is not raised for a
  key a library file holds — not reachable without the file; the test is a contract test (BadRequest message). Mention that.
- **Regenerate**: openapi: no change (suggestion items are untyped `Rec` in the arrangement view; check
  `OPENAI_API_KEY= uv run pytest -q tests/api/test_api_openapi.py` passes; if it fails, `npm --prefix web run gen:types`).
- **Done means**: full pytest, mypy, ruff; `grep -rn "read_library\|layout.library\|library_widget" src tests` → none.
- **Touches**: `summaries/suggestions.py`, `summaries/widgets.py`, `summaries/card_defs.py`, `summaries/profiles.py`,
  `summaries/planner.py`, `store/layout.py`, `tests/overviewkit.py`, `tests/summaries/test_overview_planner.py`,
  `tests/summaries/test_card_defs.py`, `docs/DECISIONS.md`, `docs/WEB_UI.md`.
  **Must not touch**: `ledger/entries.py` (add_library stays), the `pinned` kind, web/.
- **Order and collisions**: before item 30 (layout.py docstring is rewritten there once). Item 13 (part B) imports
  `MAX_COLUMN(S)` from summaries/widgets (kept). Ayar: `store/layout.py:3-14` `_bids/<bid>/` is cited (docstring) — the
  deletion of `library()` is below line 250, no shift; the docstring rewrite (item 30) must keep `_bids/<bid>/` on lines 3-14.
- **Behaviour change**: a runs folder that has a hand-made `_widgets/library.json` no longer gets library suggestions. Nothing in
  the app made one.
- **Open questions**: none.

---

### Item 36b: the rest of item 36's Python pieces (needs owner answers)   (S · risk low/med)

- **cli.load_env** (`cli.py:48-50`): a one-line wrapper of `apply_dotenv`, but it is the **test seam**: `tests/conftest.py:99`
  (autouse `no_real_key`) patches `cli.load_env` so no test reads the developer's `.env`; also `tests/eval/test_unit_labels.py:167`,
  `tests/test_cli.py:20-32,208`. Plan: `main()` calls `apply_dotenv()` (imported name in cli); conftest patches
  `monkeypatch.setattr(cli, "apply_dotenv", lambda path=".env": None if path == ".env" else real(path))`; the two other tests patch
  `cli.apply_dotenv`; move `test_load_env` to `tests/foundation/test_settings.py` as `test_apply_dotenv_keeps_what_the_environment_set`
  (check it is not already covered there: only `test_parse_dotenv_reads_lines_without_a_file` exists). This removes 4 lines above
  `cli.py:270`: **re-point Ayar `SKILL.md:52` (`cli.py:270-274` → 266-270) and `SKILL.md:66` (`cli.py:322-324` → 318-320)** by
  hand (no generator: `tests/test_ayar_citations.py` fails and names the line; read the code before changing the number). Low
  value; do it after item 17 rewires `cli.py:315-345`. Default: do it.
- **Settings guard `FACT_EXTRACTOR_CHAT_PLANNING`** (`settings.py:34,85,153-159`): **DROP THIS SUB-ITEM.** DECISIONS 9.34 keeps it on
  purpose ("A setting left over from the removed modes now fails loudly"); Ayar E28 and README:66 describe it. Review-2026-12-02 D7
  asked the owner for a removal date; none given. Open question below.
- **`Manifest.edit`**: **DROP.** There is no `Manifest.edit`; the method is `Bid.edit` (`bid/manifest.py:220`), used by
  `scripts/rebuild_bid.py:81` and `tests/briefkit.py:42`.
- **`models.Anchor.citation()`** (`models.py:30`): used only by `tests/test_api.py:187` in this repo; `models.py` is the harness
  contract module (DECISIONS 15.12). Keep until the harness owner confirms (same as review-2026-12-02 P3.14).
- **Old-format readers** (owner decision listed in items.md): pre-columns layout `summaries/layout.py:11-12,60-65,69-78`
  (+ `tests/summaries/test_overview_layout.py:50`); outline version-1 reading `outline/answer.py:69`, `outline/conflicts.py:29-30`,
  `outline/shown.py:114` (+ outline-how-it-works §8.1 "Old records"); `Ledger._migrate/_keep_ours` `ledger/service.py:256-283` and
  the `fields.option` reader. Checked local data: `runs/_bids/durham/overview.json` has `columns` (new form); the only stored
  outline `o_fcd9f892ac.json` is version 2; no other bids here. The owner's Mac copy and any other install are unknown.
  Plan if the owner says "drop": layout — `read()` returns `default(widgets)` when `columns` is not a list, delete `_from_cards`
  and the docstring paragraph, delete the test; outline v1 — delete the version-1 branches and their refusal messages, and their
  tests (`grep -rn "version 1\|made before" tests/outline`); keep `Ledger._migrate` (it writes ledger entries; the Java port must
  replay logs that hold them — default keep).
- **`eval bid`** (`eval/bid_eval.py` 229 lines, `tests/eval/test_bid_eval.py` 118): no key file exists in the repo
  (`git ls-files | grep -i key.*json`: none). README:86, Ayar SKILL.md:46 and docs/deepeval-plan.md mention it. If the owner drops
  it: delete both files, the `Command("bid", ...)` row and `run_eval_bid`/`_eval_bid_args` in cli.py (shifts Ayar's cli citations
  if above 270: it is at :494, below — no shift), README row, SKILL.md:46 "`eval bid`," . Default: ask; keep until answered.
- **Open questions for the owner**: (1) old-format readers: drop layout pre-columns and outline v1? Default: drop both (no such
  record on this machine), keep the ledger migration. (2) `eval bid`: keep or drop? Default: drop (no key exists). (3) the
  `FACT_EXTRACTOR_CHAT_PLANNING` refusal: keep (9.34) or set a removal date? Default: keep.
- **Touches** (if all answered "drop"): `cli.py`, `tests/conftest.py`, `tests/test_cli.py`, `tests/eval/test_unit_labels.py`,
  `tests/foundation/test_settings.py`, `.claude/skills/ayar/SKILL.md`, `summaries/layout.py`, `tests/summaries/test_overview_layout.py`,
  `outline/{answer,conflicts,shown}.py` + their tests, `eval/bid_eval.py`, `tests/eval/test_bid_eval.py`, README, docs.
- **Behaviour change**: with "drop": an `overview.json` in the one-list form reads as the default layout; a version-1 outline is not
  shown (404 / "make the outline again"); `eval bid` is gone.

---

### Item 30: wrong statements in README, AGENTS, CHAT, DECISIONS, .env.example, layout docstring, outline doc   (S · risk low)

Exact replacement text. Do after 27, 35 and 34 (README tests block, layout docstring, outline scripts).

1. **README package table** (README.md:132-148). Replace rows / add rows (deps computed from `from ..X` imports today):
   ```
   | `playbooks` | One markdown playbook for each document type, and its parser | `text` |
   | `structure` | The map of a document from its units alone: sections, lists, tables | `bid`, `domain` |
   | `ledger` | The corrections log, replay, undo, conflicts, the consistency check | `bid`, `extract`, `text`, `store`, `llm`, `domain` |
   | `matrix` | The compliance matrix: BLOCKS, CROSSWALK and PLACE (model, on request), the rows (code), the team's decisions, the buyer's workbook | `bid`, `ledger`, `structure`, `read`, `text`, `store`, `llm` |
   | `outline` | The response outline: gather, find, structure, place, check and repair, plan; answers and changes in words ([docs/outline-how-it-works.md](docs/outline-how-it-works.md)) | `matrix`, `summaries`, `bid`, `ledger`, `text`, `store`, `llm` |
   | `chat` | The chat agent: tools, plan, turn, search, session log; the headless turn that writes Overview cards and conflict runs ([docs/CHAT.md](docs/CHAT.md)) | `outline`, `matrix`, `summaries`, `structure`, `bid`, `ledger`, `extract`, `text`, `store`, `llm` |
   | `eval` | Scoring, chat, conflict and search evals, stability, the unit label set, the matrix score | `chat`, `matrix`, `bid`, `ledger`, `summaries`, `extract`, `playbooks`, `store`, `llm` |
   | `api` | FastAPI: one router for each area, no logic | `chat`, `outline`, `matrix`, `ledger`, `summaries`, `bid`, `extract`, `read`, `store`, `llm` |
   | `cli.py` | The command line | `api`, `chat`, `matrix`, `bid`, `eval`, `extract`, `ledger`, `summaries`, `read`, `llm`, `playbooks`, `store` |
   ```
   Place `structure` after `bid` and `outline` after `matrix` (the layer order of tests/architecture/source.py:12-15).
   Also the `domain` row: "Plain typed records: unit, fact, conflict, citation, ID rules, keys. No IO" (item 26-Also(a)).
   (If item 36b drops `eval bid`, the `eval` row already omits "bid"; if not, keep "bid".)
2. **README test count** (README.md:181) → `uv run pytest -q                       # no network, no model call; a couple of minutes`.
   And the block gains `uv run ruff check src tests scripts evals` (item 27). Line 184 Playwright stays.
   README.md:199 `| [TODO.md](TODO.md) | The to-do list ... |` → `| [docs/todo.md](docs/todo.md) | Everything still open, in one list |`
   (item 29 deletes TODO.md). Add a jq requirement for Ayar to Setup, README.md:38: "...an OpenAI API key for anything that calls a
   model. `jq` is needed only by Ayar, the diagnostic skill (docs/AGENTS.md §7)." (item 31.)
3. **.env.example** — append after the existing lines (each comment from settings.py / README:52-67):
   ```
   # Who serves extraction, chat, the Overview cards and picture reading: openai (default) or anthropic.
   # FACT_EXTRACTOR_PROVIDER=openai

   # Needed with FACT_EXTRACTOR_PROVIDER=anthropic (OPENAI_API_KEY is still used for the plan judge, the checks and search by meaning).
   # ANTHROPIC_API_KEY=

   # Overview cards written at once across all bids, 1 to 32 (default 6; one bid takes 3 at most).
   # FACT_EXTRACTOR_CARD_SLOTS=6

   # Model of the Decisions API questions (plan judge, pair check, consistency check).
   # FACT_EXTRACTOR_DECISIONS_MODEL=gpt-6-luna

   # Second annotator of the unit label set (eval label-annotate); empty: the extraction model.
   # FACT_EXTRACTOR_ANNOTATOR_MODEL=

   # The runs folder.
   # FACT_EXTRACTOR_RUNS=runs

   # off: the chat does not break a new question into parts before it plans (default on).
   # FACT_EXTRACTOR_CHAT_BREAKDOWN=on

   # The chat's search by meaning: an OpenAI embedding model, or off to search by words only.
   # FACT_EXTRACTOR_EMBED_MODEL=text-embedding-3-small
   ```
   Also fix line 3: "# OpenAI key used by `fact-extractor extract`." → "# OpenAI key: reading, chat and the Overview cards need it;
   browsing a built bid does not." (README:54 wording). Do not add FACT_EXTRACTOR_CHAT_PLANNING (it only refuses).
   `start.sh` copies this file to `.env`: every new line is commented, so nothing changes for a new install.
4. **docs/AGENTS.md**:
   - :18 `OpenAICompletion` row, "Used by" → "Write-ups and tables of the chat (`summarise`, `table`), the matrix, the outline".
   - :60 row "Section summaries" (§3 table): delete (the build writes no card; `bid run` "writes no card", README:82).
   - §4 table: delete rows :69 ("Section summaries again"), :71 WIDGET_DEFINE, :72 WIDGET_REFINE, :74 "A widget's write-up"; replace
     :73 WIDGET_TABLE with:
     `| TABLE | The chat's `table` tool: one row for each item asked for, in the table's columns, for each batch of 60 facts (batches run at once) | Code checks each row like a write-up claim (every figure in its cells is in the facts and changes it cites), drops rows that fail, orders the rest by the facts, and lists the facts no row cites. Stored in `chat/tables/t_<hash>.json` (`summaries/table.py`, `chat/tools_table.py`, `summaries/prompts/widget-table.md`) |`
     (the call's purpose string is still "WIDGET_TABLE" in `summaries/table.py:109`; keep the name in the row if the owner prefers
     the log's word: "TABLE (logged as WIDGET_TABLE)").
   - Add two rows to §4:
     `| An Overview card | After a read, a card added, accepted or stale (`chat/card_runner.py`), or `fact-extractor cards run` | One headless chat turn with the card's prompt as the message and the read and output tools only (`chat/headless.py`); no plan waits for a yes | The answer's cited facts and unchecked figures are worked out (`chat/card_cites.py`), its staleness hash made (`summaries/answer_hash.py`), and the result stored in `widgets.json` (`summaries/card_results.py`) |`
     `| A conflict run | The customer's answer to a conflict that carries changes (`POST .../conflicts/{id}/answer`) | One headless turn with the conflict-decision prompt and the read tools plus `edit_fact`, `add_fact`, `delete_fact`, `set_value`; it never resolves a conflict | Its changes are tagged with the run and taken back with the answer; record and log in `ledger/conflict-runs/` (`chat/conflict_runner.py`) |`
   - :86 → `| `eval chat`, `eval conflicts` | The commands (not with `--list`) | Chat cases; or a customer's answers to conflicts through the conflict run | Scores, never stored in a bid; each case runs on its own copy (`eval/chat_eval.py`, `eval/conflict_eval.py`) |`
5. **docs/CHAT.md:26** → `| `agent.py` | `Agent`: what a turn needs. `planning=None` gives the plain tool loop with no plan: a headless turn whose spec has `plan=False` (the conflict run, `chat/conflict_spec.py`) and tests; the chat itself always plans |`
   (Verified: `chat/headless.py:122` `planning = Planning(_NoJudge(), "never") if spec.plan else None`; `conflict_spec.py:53` `plan=False`.)
6. **docs/DECISIONS.md**:
   - 9.2 heading (line 311) → `2. **The system prompt carries numbered rules (1 to 23, with 2a); these are the decisions in them.**`
     Rule 8's line (line 319) → `   8. The Overview's cards are rewritten on their own when what they rest on changes; the chat does not rewrite them.`
     Insert after rule 2's line: `   2a. An instruction about the response is recorded with a tool (`edit_outline`, the matrix), never only agreed to (F9).`
     Insert after rule 20: `   21. A calendar is one `calendar` call, made after the facts that state its dates were read.`
     `   22. An outline is one `outline` call, alone in its reply; the reply carries its marker and does not list the parts.`
   - 10.? line 586 "(`summaries/cards.py`)" → delete the parenthesis; line 594 "(`summaries/status.py`)" → delete the parenthesis.
     (Both are inside entries already marked "Replaced by 10.14".)
7. **store/layout.py docstring** (lines 1-26) → (keep `_bids/<bid>/` within lines 3-14: Ayar cites `layout.py:3-14`):
   ```
   """Where everything lives under the runs folder.

       runs/
         _bids/<bid>/
           bid.json            the manifest: documents, speakers, order
           overview.json       the Overview's card layout (two columns, hidden cards), once it is laid out or arranged
           overview-plan.json  how the assistant laid the Overview out: role, why each card is there, what the reader declined
           widgets.json        the Overview cards: what was written for each (`written`), the bid's own cards and prompt overrides (`cards`)
           cards/              <card>.jsonl, the log of each card's last run
           files/              the uploaded files
           build/              facts.json, conflicts.json, report.json: rebuilt from the documents, never edited
           answers/            groups.json, pairs.json, breaches.json, matrix.json: the model's answers about the whole bid
           ledger/             corrections.jsonl (the customer's changes); conflict-runs/<run>.json and .log.jsonl
           chat/               one <session>.jsonl a conversation, current.json, writeups/<id>.json, tables/<id>.json, charts/<id>.json,
                               calendars/<id>.json, outlines/<id>.json (and <id>.closed.json), vectors/<model>-<dims>.npz
         _docs/
           index.json          result key -> result folder
           <doc>/<result>/     meta.json, units.json, labels.json, facts.json, report.json, relations.json,
                               alignment.json, source.<ext>
         _pictures/
           <version>/<hash>.json   the model's reading of one picture, by the hash of its image: read once, reused
         _chats/
           home/               the Bids-page chat: current.json, one <session>.jsonl a conversation

   Every name that comes from outside is checked: one that would leave its folder raises `UnsafePath`.
   """
   ```
   (Check `cards/` really sits under the bid folder: `card_results.log_file` returns `cards/<id>.jsonl` "relative to the bid's
   folder" — confirm in `chat/card_runner.py` where it is joined; and `BidPaths.widgets` docstring (:63-65) → "The bid's Overview
   cards: what was written for each, and the cards it has beyond the shipped ones.")
8. **docs/outline-how-it-works.md**: the poc scripts are in §2 (lines 50, 52) and §12 (lines 860-863), not §8 (the review's
   section number was wrong). With item 34 built: line 50 row → delete; line 52 → `| Scorer | `fact-extractor eval outline` (`eval/outline_score.py`) | Offline. Scores a record the app stored against an answer key (`evals/outline/<bid>.yaml`). |`;
   line 829 "the trial scripts kept in `poc/outline/` (2026-12-06)" → "the trial scripts (2026-12-06; removed 2026-12-xx, in git
   history before that commit)"; lines 860-863 → one row `| Score a stored outline | `OPENAI_API_KEY= uv run fact-extractor eval outline evals/outline/<bid>.yaml --store <runs> --bid <bid>` (latest outline) or `--record <o_id.json>` |`.
   Without item 34: mark lines 50 and 860-863 "broken since the old summaries code was deleted (`fact_extractor.summaries.define`)".

- **Done means**: `OPENAI_API_KEY= uv run pytest -q tests/test_ayar_citations.py` (layout docstring), full suite unaffected;
  `grep -n "WIDGET_DEFINE\|widget_service\|widget_eval\|eval widgets\|summaries/define" docs/AGENTS.md` → none.
- **Touches**: `README.md`, `.env.example`, `docs/AGENTS.md`, `docs/CHAT.md`, `docs/DECISIONS.md`, `src/fact_extractor/store/layout.py`,
  `docs/outline-how-it-works.md`.
- **Behaviour change**: none (docs; `.env.example` only gains commented lines).

---

### Item 31: Ayar learns outlines; jq listed   (M · risk low)

- **Problem**: a ticket about the response outline ("a part is missing", "my instruction was not applied", "it put R12 in the wrong
  part") has no tree, no evidence section and no expected behaviours in the skill; `jq` is needed by every recipe but not listed.
- **Verified**: `grep -n -i outline .claude/skills/ayar/*.md` → no hits. SKILL.md:47 lists `jq` among tools; README does not.
  Tests: `tests/test_ayar_citations.py` checks `path:line` + text in SKILL.md, TICKETS.md, EXPECTED.md; `D s.e` exists;
  EXPECTED rows are exactly E1..E32 (`range(1, 33)`); TICKETS trees are exactly T1..T11 (`range(1, 12)`) and match SKILL's router;
  test tickets K01..K12 complete. No generator: citations are fixed by hand when the test fails.
- **Where outline evidence is on disk** (from `outline/stored.py:1-6`, `store/layout.py`, outline-how-it-works §8):
  - `_bids/<bid>/chat/outlines/o_<id>.json`: the record — `version`, `created`, `model`, `built_from` (fingerprint), `parts`,
    `items` (each with `places`, `main`, `status`, `reason`, `where`, `fact_ids`), `totals`, `questions`, `answers`,
    `instructions` (`state`, `reason`, `did`, `guidance`), `repair` (turns, findings, changes, refusals, `before`/`after`),
    `faults` and `calls` by step, `prescribed` (`found`), `answered_from`.
  - `o_<id>.closed.json`: questions closed with no change.
  - The chat session log `chat/<session>.jsonl`: the `outline`/`answer_outline`/`edit_outline` tool calls, their progress lines
    and the plan step that ran them.
  - Inputs: `build/facts.json` via the ledger (the gathered items are facts), `answers/matrix.json` (BLOCKS, which the outline
    reads for the buyer's parts), the bid's units in `_docs/`.
  - Latest outline = `outline/stored.py` `latest_outline` (deepest `answered_from` chain); stale = fingerprint differs
    (`api/outlines.py`, `outline` `fingerprint`).
- **Change** (skill files only; no app code):
  1. `EVIDENCE.md`: new section `## The outline: chat/outlines/<id>.json` after "Cards", with jq recipes, e.g.
     `ls -t "$B/chat/outlines"`; `jq '{id, version, created, model, totals}' "$O"`;
     `jq -c '.parts[] | {key, title, kind, proposed, n: (.items | length), also: (.also | length)}' "$O"`;
     `jq -c --arg l R12 '.items[] | select(.label == $l) | {label, text, main, places, status, reason, where, fact_ids}' "$O"`;
     `jq -c '.instructions[] | {id, words, state, reason, did}' "$O"`; `jq -c '.repair.findings[]? | {id, text, state}' "$O"`;
     `jq '.faults, .calls' "$O"`; `jq . "${O%.json}.closed.json"`.
  2. `TICKETS.md`: new tree `## T12 "The outline is wrong"` (a part missing or extra, an item in the wrong part, an instruction not
     applied, "out of date") with steps: which outline (latest, stale?); is the item gathered at all (it comes from facts: if the
     fact is missing → T1); is its place a model answer (`repair.before` vs `after`, `faults`) — NOT APP if the buyer's text is
     ambiguous, APP if a code check let a wrong place through; instruction states (`not applied` with reason is BY DESIGN per
     outline-how-it-works §8.3); "made before ..." refusals for an old record (BY DESIGN). Cite code with `path:line` + text, e.g.
     `src/fact_extractor/outline/stored.py:<n>` `def latest_outline`, and DECISIONS entries for the outline (9.49 edit in words,
     14.17 page; check numbers with `grep -n` first).
  3. `SKILL.md`: router row `| "The outline / a part / my instruction ..." | T12 |`; evidence map (§5) gains the outline line;
     description in the frontmatter gains "the response outline is wrong or an instruction was not applied".
  4. `EXPECTED.md`: add E33-E35 (each with a source): e.g. "An answer that changes nothing stores no new outline" (D 9.x /
     `outline/stored.py` close_question); "A withdrawn instruction's changes stay" (outline-how-it-works §8.3; cite code in
     `outline/instructions.py`); "A change in words is refused once the bid changed since the outline" (cite the refusal text).
  5. `tests/test_ayar_citations.py`: `range(1, 33)` → `range(1, 36)`; `range(1, 12)` → `range(1, 13)`; docstring "E1 to E30" →
     "E1 to E35". Optional: a test ticket K13 (outline) with `ticket.md`, `setup.sh`, `expected.md`; then `TICKETS` tuple
     `range(1, 14)`. Default: no K13 now (needs a scripted outline record; ask).
  6. README: jq line (item 30 step 2). Also fix TICKETS.md T9 step 2 (:289): it says a card's failed call was retried
     ("The app retried: up to 5 backoffs"); cards run on the chat client, which is **not** retried (retry.py:1-2). Replace with
     "The chat client does not retry (`src/fact_extractor/llm/retry.py:1-2` `the chat, the completions`): one provider error
     fails the card. **NOT APP: provider**; write the card again." (after item 6 changes that docstring, cite its new text).
- **Tests**: `OPENAI_API_KEY= uv run pytest -q tests/test_ayar_citations.py`. Failing-first: a new citation with a wrong line → red.
- **Touches**: `.claude/skills/ayar/{SKILL,TICKETS,EXPECTED,EVIDENCE}.md`, `tests/test_ayar_citations.py`, `README.md`.
- **Order and collisions**: after 6 (retry docstring), 30 (layout docstring), 36b (cli citations). Every plan that shifts a cited
  line must re-point it: cited files listed by `grep -ohE "src/[a-z_/]+\.py:[0-9]+" .claude/skills/ayar/{SKILL,TICKETS,EXPECTED}.md | sort -u`
  (41 files; in this part: settings.py, llm/retry.py, cli.py, store/layout.py, extract/label.py, read/pdf.py, ledger/consistency.py).
- **Behaviour change**: none (developer skill).
- **Open questions**: add test ticket K13? Default: later.

---

### Item 34: poc/outline scripts and the matrix scorer scripts   (M · risk low)

- **Problem**: `poc/outline/outline_trial.py`, `render_outline.py`, `repair_harness.py` import deleted code and do not run; the
  outline scorer and the matrix scorer are loose scripts outside the CLI and outside the checks (mypy, layers, no print).
- **Verified**: tracked files (`git ls-files poc/outline`): the four scripts (2189, 174, 175, 479 lines). `score_outline.py` is
  plain Python with `print`, `sys.exit`, untyped dicts; it reads either a trial run folder (needs `outline_trial.py`'s output) or
  `--record <o_id.json>`. outline-how-it-works.md:50 calls the trial scripts "Kept as the record the port was checked against.
  Frozen: do not change them." `evals/matrix/score.py` (30 lines) only wires `eval/matrix_score.py` (already in src, 218 lines):
  `report(score(MatrixService(Scripted()).view(Ledger(bid)), ref, docs), ref)`. `evals/matrix/oracle.py` (108) writes the bid's
  matrix answers from the reference (a measurement tool); `build_caldera.py` (348) and `render.py` (71) build and render one
  reference set by hand.
  Pattern to follow: `eval search` (`cli.py:580-594` `run_eval_search`, `_eval_search_args` :748-753, `eval/search_eval.py`
  with `run(...)` → report, `report_text`, `as_json`, its own error types, and `Command("search", ...)` in `EVAL_COMMANDS`).
- **Decision check**: outline-how-it-works §2 "Frozen" (a doc note, not a DECISIONS entry; `grep -n "outline_trial" docs/DECISIONS.md`:
  none). DECISIONS 12.x (evaluation) has the eval commands; add one line when built.
- **Change** (first safe step, then the move):
  1. **Delete** `poc/outline/outline_trial.py`, `render_outline.py`, `repair_harness.py` (broken; history keeps them; owner said
     "frozen" as a record — git is that record). Owner question below.
  2. **`eval matrix`** (S): new `run_eval_matrix(args, settings)` in cli.py:
     ```python
     def run_eval_matrix(args: argparse.Namespace, settings: Settings) -> int:
         from .eval import matrix_score as ms
         try:
             print(ms.run(_store(args, settings), str(args.bid), str(args.reference)))
         except (ms.ReferenceError, FileNotFoundError) as e:
             return _fail(str(e))
         return 0
     ```
     and in `eval/matrix_score.py` a `run(store: Path, bid_id: str, ref_path: str) -> str` doing what `evals/matrix/score.py:main`
     does (it imports `MatrixService`, `Ledger`, `Bid`, `Layout`, `Scripted` — all lower layers than `eval`; `Scripted` from `llm`
     is fine: the view reads only what is stored, no call). Add a `ReferenceError(ValueError)` for a reference that names a
     document the bid does not have (check what `documents_of` does today with a missing doc and raise there with the doc key).
     `_eval_matrix_args`: positional `bid`, positional `reference` (help "the reference set, JSON (evals/matrix/<bid>.json)"),
     `_store_arg`. `Command("matrix", "score a bid's stored matrix against a reference set (no model call)", ...)`.
     Delete `evals/matrix/score.py`; README matrix line and `evals/matrix/README.md`/`caldera.md` usage lines point to
     `fact-extractor eval matrix`. Keep `oracle.py`, `build_caldera.py`, `render.py` in evals/ (authoring tools for reference
     sets, Caldera-specific by design: they are eval data tools, not the app).
  3. **`eval outline`** (M): new `src/fact_extractor/eval/outline_score.py`, a typed port of `score_outline.py`'s **record mode
     only** (the run-folder mode needs the deleted trial). Shape: `load_key(path) -> Rec` (yaml, raises `KeyFileError` with the
     same "KEY ERROR" messages), `score(key, items, draft, ids, topics) -> Rec` split into one function per measure (parts, files,
     extra, order, placement, both) to meet the 60-line / complexity limits, `report_text(name, result) -> str` replacing `show()`
     (no print), `run(record_path | (store, bid)) -> dict[str, Rec]`. CLI: `eval outline KEY.yaml (--record O.json | --bid ID
     [--store DIR])` — `--bid` reads `outline/stored.latest_outline`. Port with the existing behaviour pinned first: before
     porting, write `tests/eval/test_outline_score.py` against the **script** on a small hand-made record + key (fixture under
     `tests/fixtures/outline/`), assert the text output; then port and run the same assertions against the module. Delete
     `poc/outline/score_outline.py` in the same commit.
  4. outline-how-it-works lines 50, 52, 829, 860-863 (item 30 step 8); README eval table gains `eval outline` and `eval matrix`
     rows: `| `eval outline KEY.yaml (--record FILE \| --bid ID [--store DIR])` | Scores a stored outline against an answer key (evals/outline/) | no |`,
     `| `eval matrix BID REFERENCE.json [--store DIR]` | Scores a bid's stored matrix against a reference set (evals/matrix/) | no |`.
- **Delete**: the three broken scripts; `poc/outline/score_outline.py`; `evals/matrix/score.py`.
- **Tests**: `tests/eval/test_outline_score.py` (above); `tests/test_cli.py::test_eval_matrix_scores_a_stored_matrix` — a bid with a
  stored `answers/matrix.json` (reuse the matrix fixture of `tests/bid/test_matrix.py:204`, "The test RFP read offline") and a
  2-row reference → exit 0, output holds the recall line; a reference naming an unknown document → exit 1 with the doc key.
  Failing-first: break `run` to pass an empty reference → the recall assertion fails.
- **Regenerate**: none.
- **Done means**: full pytest, mypy (the new module is strict), ruff, architecture tests (function length, no print, layers);
  `OPENAI_API_KEY= uv run fact-extractor eval outline evals/outline/durham.yaml --bid durham --store runs` prints a summary on the
  local Durham outline (o_fcd9f892ac, version 2) — compare with the old script's `--record` output on the same file
  (`OPENAI_API_KEY= uv run python poc/outline/score_outline.py evals/outline/durham.yaml --record runs/_bids/durham/chat/outlines/o_fcd9f892ac.json`)
  before deleting it: same numbers.
- **Touches**: `src/fact_extractor/eval/outline_score.py` (new), `eval/matrix_score.py`, `cli.py`, tests, `poc/outline/*`,
  `evals/matrix/score.py`, `evals/matrix/README.md`, README, docs/outline-how-it-works.md.
- **Order and collisions**: after 32 (cli help); before 26 (cli split). Item 26 would move these commands into `cli/eval.py`.
  Item 36b `eval bid` drop touches the same `EVAL_COMMANDS`.
- **Behaviour change**: two new CLI commands; the trial scripts are gone.
- **Open questions**: (1) delete the frozen trial scripts? Default: yes (broken; git keeps them). (2) port the outline scorer now or
  only delete the trials? Default: delete now, port as its own commit — it is the only measure of the outline (memory: "pause
  outline growth until one scored live run" is an open owner decision).

---

### Item 43: coverage gaps — what the untested lines do and the test to add   (M · risk low)

No eval for home chat or card turns: that half of item 43 needs model runs (owner); not planned here.

1. **summaries/fingerprint.py `_under_review` (:83-89) and `_retired` (:92-104)** — the "changes" (C1, C2, ...) a write-up or table
   can cite: `_under_review` adds "under review against <document label>" to a team value a later document disputes; `_retired`
   lists a team value that a document's choice retired, as "now the documents' value, set by <document>". Called through
   `changes(state, facts)` by the `summarise` and `table` tools.
   Test: `tests/summaries/test_fingerprint.py` (new), reusing `award`, `LATER`, `REASON` from `tests/ledger/test_team_corrections.py`
   (as tests/chat/test_chat_values.py:18 does; add `sys.path` the same way):
   - `test_a_team_value_under_review_says_which_document_disputes_it`: `k = award(tmp_path, monkeypatch)`; `state = k.ledger.state()`;
     `[c] = changes(state, [facts stating award.date])` → `c.kind == "value"`, `c.now == "2027-01-02"`, and the reason/conflict text
     contains "under review against Addendum 1" (check which field `_values` puts it in: read :113-128).
   - `test_a_team_value_a_document_retired_is_a_change_set_by_that_document`: `k = award(tmp_path, monkeypatch, **LATER)`;
     `k.at("2026-12-07T10:00:05Z").ledger.apply_documents()`; `changes(...)` holds a Change with `now == "2027-01-22"`,
     `was == "2027-01-02"`, `document == "Addendum 1"`, `conflict` = the team conflict's title.
   - `test_a_retired_value_no_fact_of_the_section_states_is_left_out`: same, with `facts=[]` → no value change.
   Failing-first: make `_retired` return `[]` → the second test fails.
2. **read/pictures.py (80%)** — the Word path's edges: `_word_image` returns None for a part that is gone (KeyError) or a file
   that is not a zip; a part in a format no model reads (BMP, TIFF) is converted to PNG by `mupdf.to_png`, and EMF/WMF (not
   decodable) gives None; `picture_image` returns None for a non-picture unit, and for an image over `MAX_PICTURE_BYTES` (15 MB).
   Test: `tests/foundation/test_pictures.py`, new:
   - `test_a_word_picture_in_bmp_is_sent_as_png`: build a docx (python-docx, as test_picture_reading `_word`) whose image part is a
     BMP (`pymupdf.Pixmap(...).tobytes("bmp")` if supported, else write the zip by hand replacing the part) → `picture_image(...)`
     gives `(png bytes, "image/png")`, bytes start `\x89PNG`.
   - `test_a_word_picture_whose_part_is_gone_or_undecodable_is_none`: a Unit with `ref="word/media/missing.png"` → None; a part
     with garbage bytes and `.emf` suffix → None.
   - `test_a_picture_over_the_size_cap_is_none`: monkeypatch `fact_extractor.read.pictures.MAX_PICTURE_BYTES` to 10 → None.
   - `test_a_unit_that_is_not_a_picture_has_no_image` → None.
   Failing-first: remove the size check → the cap test fails.
3. **llm/decisions.py:76-84 `_Langchain.ainvoke`** — builds the langchain `OpenAIDecisions` client on first use with
   `max_retries=0` and the timeout, then reuses it. Untested because every test passes an `invoker`.
   Test in `tests/foundation/test_llm.py`: `test_the_langchain_client_is_built_once_with_no_sdk_retries` — monkeypatch
   `sys.modules["langchain_openai"]` with a `types.ModuleType` whose `OpenAIDecisions` records its kwargs and has
   `async def ainvoke(self, r): return "answer"`; call `_Langchain("m", 7.0).ainvoke(...)` twice → one construction with
   `{"model": "m", "max_retries": 0, "timeout": 7.0}`, both calls answered. Failing-first: drop `max_retries=0` → red.
4. **chat/inturn.py (85%)** — `InTurnLog.ask` logs each writing-tool call into the turn log; the untested lines are the error path
   (:27-29: the error text is kept, cut to 300, and re-raised) and `usage_of` with a real `CallLog` (:38-44: the tokens of the
   last entry of that purpose since the call began).
   Test: `tests/chat/test_inturn.py` (new): a fake inner with `log = CallLog()` whose `ask` records a `CallLog` entry
   (`log.record("WRITEUP_PLAN", "m", Usage(100, 40, 7), seconds=0.1)`) → the turn log gets one `LlmCall` with `usage` 100/40/7 and
   purpose "writeup_plan"; an inner that raises `CallFailed("boom")` → re-raised, `LlmCall.error == "CallFailed: boom"`; an inner
   with no `log` → `usage is None`. Use the real `TurnLog` the chat uses (see how `tests/chat/test_chat_log.py` builds one).
   Failing-first: drop the `raise` in the except → the error test fails.
5. **cli.py:330-346 (`run_bid_run`, the read path)** — builds `process.Options` (votes, trial modes, model, the after-build
   `apply_documents`, pictures, the matrix roles), turns a `ValueError` from Options into exit 1, runs `process.Reader`, prints each
   failed step to stderr and exits 1 when any failed.
   Test in `tests/test_cli.py`: `test_bid_run_reports_a_failed_document_and_exits_1` — create a bid with one ready document
   (`bid create` + `bid add --yes` on a small text/docx as other CLI tests do), monkeypatch `fact_extractor.bid.process.Reader`
   with a fake whose `run(checker)` returns `(3, ["d1 read"])` and records `opts` → exit 1, stderr "d1 read: failed", stdout
   "3 facts in the bid's list"; `opts.model == "gpt-6-luna"`, `opts.after_build is not None`. And a ValueError case: monkeypatch
   `process.Options` to raise `ValueError("bad votes")` → exit 1 with the message. **Collision**: item 17 (part D) rewrites this
   block into one shared `read_bid`; write this test after 17 against the new wiring, or now and adapt.
6. **cli.py:581-594 (`run_eval_search`)** — builds the embedder only with a key and an embed model, runs the search eval, prints
   its report, writes `--json`, and exits 2 on a bad gold file, an embedding failure or a missing file.
   Test in `tests/test_cli.py`: `test_eval_search_prints_the_report_and_writes_json` with a monkeypatched `search_eval.run` returning
   a stub report and `report_text`/`as_json` — or better, a real tiny gold file against the scripted bid the search tests use
   (check `tests/eval/` for a search-eval fixture first) → exit 0, the JSON file exists; `test_eval_search_refuses_a_bad_gold_file`
   (a YAML with no `questions`) → exit 2, message on stderr. Failing-first: swap the `return 2` for `return 0` → red.

- **Touches**: `tests/summaries/test_fingerprint.py`, `tests/foundation/test_pictures.py`, `tests/foundation/test_llm.py`,
  `tests/chat/test_inturn.py`, `tests/test_cli.py`. No src change.
- **Done means**: the new tests pass 3 runs in a row (`OPENAI_API_KEY= uv run pytest -q <files> --count` is not installed: run
  the command three times); full suite passes.
- **Behaviour change**: none.

---

### Item 29: five to-do lists become one (docs/todo.md)   (M · risk low)

- **Problem**: open work is spread over `TODO.md`, `docs/todo.md`, `docs/review-2026-12-02-todo.md`, `docs/compliance-matrix-todo.md`,
  `docs/plan-f-items.md`; README links the oldest. docs/todo.md calls itself "Everything still open, in one list" but is not.
- **Verified** (a read-only audit of every unticked item against the code and `git log`, 2026-12-09):
  - docs/todo.md's F section is headed "Open" but F1 (44dcd0e, 55c4333), F3 (a94036e), F4 (94bb33b), F5 (2e30165), F9 (4624e02),
    F13 (0dbbb88), F14 (2b33a9c) are built; F2 P1-P9, F8 WP1-WP8, F10 WP1-WP7, F11 (e8fbf2a), F12 are built with follow-ups.
    F6/F7 were superseded by F8 (the widget service they describe was deleted in 0dbbb88).
  - DECISIONS was rewritten on 2026-12-05 (65f778d) with no paths: review Phase 6 is obsolete.
  - This machine has no Caldera bid (`runs*/_bids`: durham, ulster only): every Caldera run item is owner-only.
- **Decision check**: docs/todo.md line 3 is the owner's rule ("Everything still open, in one list"). Memory "Explain without
  context" applies to how items are written.
- **Change** — the exact content plan for docs/todo.md (append; keep every existing section; edit only where said):
  1. Line 3-4: "(merged 2026-12-09 from ...)" → "(merged 2026-12-09 from the chat list, the Overview list, the list of the other
     machine's changes; 2026-12-xx also from TODO.md, the 2026-12-02 review's list, the compliance-matrix list and the F-items
     plan, which are archived)".
  2. F section: rename "## Open: changes made on the other machine (F1 to F14)" → "## Changes from the other machine (F1 to F14):
     built; what is left". Under each built item put one line "Built: <commit>" and keep only the "left" bullets:
     F1 "Built: 44dcd0e, 55c4333."; F3 "Built: a94036e."; F4 "Built: 94bb33b (its e2e test is parked)."; F5 "Built: 2e30165.";
     F6, F7 "Superseded by F8 (0dbbb88 deleted the widget service)." and drop their bodies; F9 "Built: 4624e02; its eval cases
     `response-instruction-*`, `promise-no-action` are written, not run."; F12 "Built (card kind `mirror`, `add_outline`)."; F13
     "Built: 0dbbb88."; F14 "Built: 2b33a9c." F2, F8, F10, F11 keep their run notes (they are the open part). Confirm with the
     owner before cutting text (another session edits this file; do this in one commit with no other uncommitted edit to it).
  3. C8: replace its body with "Covered by F2 (get_bid, list_bids due source). Left: none beyond F2's P3/P4/P6 notes." or delete
     C8 (F2 owns it) — default delete, with "C8 → F2" in the F2 heading.
  4. New section "## Open: from earlier lists (merged 2026-12-xx)", sub-sections below. Each line: what the user sees or what is
     wrong, then the evidence; keep the old ID in brackets.
     **From the 2026-11-30 design review (TODO.md)** — survive (quote):
     - "Decide whether a unit that only repeats a fact stated elsewhere is a point, then check the label rows by hand." [TODO open 1] (owner)
     - The hand-checked unit label set: "Pick three or four RFPs ... Label a sample of units by hand ... Score the extractor against
       it ... Convert or retire `poc/gold/` and `poc/durham/gold/`." [TODO §2] (owner: the `human` column needs a person)
     - "Line format, not fixed: about 2% of LABEL lines have four fields with text and no `=` in the key position
       (`ID|code||some text`)." [TODO open 4]
     - "Playbooks contradict each other on forms: 'one S fact per required form' against 'form blanks state no point'."
       (`playbooks/shared/categories.md:17` vs `playbooks/rfp.md:29`, `reissued-rfp.md:29`; prompt change: owner approval, a run)
     - "Decide whether to remove the two trial modes that lost (`--layers split`, `--output json`)." → same as review 2026-12-09
       item 33; list once.
     - "Decide whether the app's stored Durham bid in `runs/` is replaced by the live one in `runs-live/`." (= review-12-02 D11)
     - "Confirm or change the two settling rules ...: a stated date replaces a placeholder; buyer-on-call versus RFP goes to a
       person." [TODO §4] (owner)
     - Label flip: "tabulate split votes by category pair ... decide whether to merge categories, sharpen definitions ...
       re-measure stability" [TODO §5] (owner; analysis in docs/split-votes.md)
     - Pictures, all three bullets [TODO "Pictures"] (per answer in code; per picture closed question; measure) — open, verified
       no code (`grep "connections|layout|trend" extract/prompts/picture-system.md`: none).
     - Prompt wording phase 6 [TODO last section], all bullets except "No code reads a playbook's `sections`" (done: review P2.6),
       each needing approval and a run.
     Stale (do not copy): §1 live run (done, docs/live-run-2026-11-30.md); §3 goldset removal (done 880f7a7); "Re-point the 14 chat
     eval cases" (the Durham file ran 30/35 on 2026-12-05: cases resolve); §4 "decide the record"/"keep depends pairs"/"read
     consistency.py" (superseded by DECISIONS 8, keyed values on main); §6, §7 (trials lost; = item 33); §8 stray files (done).
     **From the 2026-12-02 code review** — survive:
     - [B9] completions and the chat are not retried: one provider error fails an Overview card (F8's Durham run lost 3 of 8 cards to
       OpenAI 5xx). Pictures are retried after item 6. (`call_with_retry` only in extract/calls.py and llm/decisions.py.)
     - [B16] a write-up's text is checked against the wrong section when the model returns sections in another order or count
       (`summaries/writeup.py:238` zips written and planned sections with no length or name check).
     - [W2] the chat dock is mounted twice with two toggles (`shell/BidFrame.tsx:20`, `facts/FactsPage.tsx:53`; `FilterBar.tsx:44`
       "Ask in chat" and `Header.tsx:39` "Assistant").
     - [B2, second half, unverified] a RULES-only breach records no relation on both facts.
     - [P2.10] chat leftovers: `Route.source "forced"` (`chat/turn.py:211,408`, `plan.py:93`) and `"plan_heavy"` (`explore.py:116`,
       `timing.py:14,44`) — also review-12-09 item 36.
     - [P2.12] `Agent.planning` optional only for headless turns and tests (`chat/agent.py:26`).
     - [P2.14] empty speaker fields `email/title/affiliation/organisation/note` always "" (`bid/intake.py:77`; `extract/speakers.py:31,91`).
     - [P3.2] two breach paths: `MAX_RULES` 40 in `bid/relate.py:55` and 80 in `bid/breaches.py:33`; two `parse_breaks`.
     - [P3.4] embeddings are not priced or logged (`llm/cost.py`, `llm/embed.py`).
     - [P3.5] the matrix is not one service in `api/services.py`; evals build `MatrixService(Scripted())`.
     - [P3.8] the checker lives in three places (`chat/ctx.py:36`, `chat/agent.py:27`, `api/facts.py:108,118`).
     - [P3.9] the picture reader does its own file I/O (`extract/pictures.py:23-24` imports store).
     - [P3.11] small moves: `bid/jobs.py` beside `api/jobs.py`; `ledger/errors.Conflict`; `summaries/writeup.Section`; `PageCache`.
     - [T7] `tests/eval/test_score.py:34` weak assertion. [T11] tests/matrix/ (= review-12-09 item 40 hygiene). [T13] no test of
       `evals/matrix/oracle.py`.
     - [W9] two `dollars` and two token formatters in web (`lib/intakeView.ts:256`, `lib/devView.ts:15`).
     - [P7.9, P7.10] docs/deepeval-plan.md and docs/compliance-matrix-proposal.md headers are stale (deepeval: archived by item 40;
       proposal: says v3 is "set aside in git stash" — fix the line when item 40's stash drop happens).
     - [P7.13] `examples/multi-doc/KEY.md:5` links `docs/multi-document-design.html` (now in `docs/archive/`).
     - Owner decisions still open: [D3] retire RELATE BREAKS once RULES is measured; [D4] `summarise`/`chart` during exploring;
       [D9] Ayar citations by `path:line` (gates T9); [D10] the facts-API filter parameters (gates P2.8); [B11] the documented
       matrix score uses bid `caldera-2`, which is not on this machine (`evals/matrix/build_caldera.py:16`).
     Covered by the 2026-12-09 review instead (do not copy; name the item): P2.1-P2.3 → item 33; P3.1 → item 17; P3.3 → item 21e;
     P3.12/P3.13/W8 → item 14/36; T1 → item 38; E6 → item 39; E1 → parked e2e; D7 → item 36b; P7.8 → item 40.
     Stale: all ticked items; D2, D5, D6, D8, P2.4, W3 (code done), Phase 6 (DECISIONS rewritten 65f778d), P7.1, P7.2, P7.4, P7.6,
     P7.11, P7.12 (verified by grep in the audit).
     **From the compliance-matrix list** — survive, all owner (model runs, Caldera not on this machine): "A plan lists only some of
     the rows it changes" (`evals/chat/caldera-matrix.yaml`); "check the new guard with a model run" (428cf6f); "Ambiguous request
     answered without asking (energy references)" (`caldera-matrix.yaml:78-83`; same family as C1/C4); "`ambiguous-user-count` fell
     from 3/3 to 1/3" (`evals/chat/durham.yaml:230`; C4); CAL-009; row key `#n` suffix (`matrix/rows.py:81`); the volume-collapse
     and forms-package reference decisions; "checking the Caldera reference row by row" (`evals/matrix/caldera.md` status);
     reference sets for Ulster and Durham; a hold-out RFP and a stability run; addenda (new/changed rows not marked); writing into
     the buyer's own form (Attachment A). Stale: "Fact cases on a full Durham bid" (runs-golden is used); "Editing the outline on
     the page" (built).
     **From the F-items plan** — survive: owner answer 18 "pin Bids-page tables and charts to a bid's Overview, with Undo" (not
     built; card kind `pinned` is reserved, DECISIONS 10.16); F8 owner answer 3 "what changed" card has no dedicated read tool for
     the documents' change log (check, unsure); F8 owner answer 9 "delete the e2e specs of the old Overview" (= "Parked: e2e").
  5. Files: `TODO.md` → `git mv TODO.md docs/archive/todo-2026-11-30.md` and add a first line "Archived 2026-12-xx: the open items
     are in docs/todo.md." `docs/review-2026-12-02-todo.md`, `docs/review-2026-12-02.md` → `docs/archive/` with the same line.
     `docs/compliance-matrix-todo.md` → `docs/archive/`. `docs/plan-f-items.md` → `docs/archive/` (its 3 src references:
     `chat/card_runner.py:1`, `chat/headless.py`, `api/cards.py` docstrings say "docs/plan-f-items.md, F8" → "docs/archive/plan-f-items.md";
     docs/todo.md:8 link → archive path).
     README documents table row (item 30 step 2). `docs/review-2026-12-06.md`: not in the brief's list; leave, or archive with the
     others (default: archive: nothing links it).
- **Tests**: none (docs). Check links: `grep -rn "TODO.md\|review-2026-12-02\|compliance-matrix-todo\|plan-f-items" README.md docs src .claude`.
- **Touches**: `docs/todo.md`, `TODO.md`, the three docs files, `README.md`, 3 src docstrings.
- **Order and collisions**: after the code items (so B9's note can say pictures are done). Another session commits to docs/todo.md
  often (e247145): rebase on the latest, no parallel edit.
- **Behaviour change**: none.
- **Open questions**: OK to cut the built F-items to one line each? Default: yes, the commits keep the detail.

---

### Item 40: docs to archive; local-only folders, stashes, branches (owner commands)   (S · risk low)

- **Verified**: each doc exists in `docs/`; inbound links (outside docs/archive): `home-chat-and-agent-overview-plan.md` ← only
  `implementation-plan-home-chat-overview-outline.md`; `overview-widgets-proposal.md` ← `summaries/widgets.py:1` (fixed by item 35)
  and `docs/intake-driven-sections-proposal.md`; `deepeval-plan.md` ← the two review files; `outline-{caldera,durham}-trial.html`
  ← outline-how-it-works.md; `chat-speed-review.md` ← `chat/timing.py`, four `evals/chat/speed-*.yaml`, `docs/CHAT.md`,
  `docs/chat-explained.html`; the others: no inbound link. `docs/mocks/pictures/` (1.8 MB, 10 files) ← README:205 ("approved
  mocks", DECISIONS 1.16 era).
- **Change** (one commit, docs only):
  - `git mv` to `docs/archive/`: `home-chat-and-agent-overview-plan.md`, `implementation-plan-home-chat-overview-outline.md`,
    `overview-widgets-proposal.md`, `widget-lookups-plan.md`, `review-2026-12-02.md`, `review-2026-12-02-todo.md` (item 29),
    `wording-for-approval-2026-12-07.md`, `deepeval-plan.md`, `presentation-notes.md`, `presentation-notes.html`,
    `from-scratch-review.html`, `outline-caldera-trial.html`, `outline-durham-trial.html`, `chat-speed-review.md`.
  - Re-point the links listed above to `docs/archive/<name>` (or `archive/<name>` from inside docs/), and the
    `chat/timing.py` docstring path. Each archived file gets a first line "Archived 2026-12-xx: <where the current description is,
    or "built" / "not adopted">" (docs/archive's convention, README:204).
  - `docs/mocks/pictures/`: keep (README calls it the approved mocks); or move to `docs/archive/mocks-pictures/` if the owner agrees
    (default keep: it is referenced).
  - `.claude/launch.json` is git-ignored (`.gitignore: .claude/*`), so it is the owner's: stale entries `bid-ui-nokey` and
    `intake-api` start `fact_extractor.web.server`, which no longer exists (the app is `fact_extractor.api`); `matrix-oracle-nokey`
    and both nokey entries point at old scratchpad folders; port 8797 is the e2e suite's.
- **Owner commands (the planner and implementers must not run these)**. Check each, then run:
  ```bash
  cd /home/biswa/workspace/fact-extractor
  # 1. Stashes (both superseded; look first)
  git stash show -p stash@{0} | head -50     # "compliance matrix v3 code (superseded by ... v4)", 16 files
  git stash show -p stash@{1} | head -50     # "regex transcript reader (set aside)", 3 files
  git stash drop stash@{1} && git stash drop stash@{0}   # drop the higher index first so the other keeps its name
  # 2. Remote branches already merged into main (both checked with git merge-base --is-ancestor: merged)
  git push origin --delete feature/multi-document-bid fix/glued-pdf-number-check
  git remote prune origin
  # 3. Local-only, git-ignored folders (no test needs them: the suite passed in a clean copy without them)
  du -sh runs-live runs-live-b runs-live-json runs-live-split poc/graphchat poc/unit_trial .deepeval
  rm -rf runs-live-b runs-live-json runs-live-split      # trial outputs of the two modes item 33 removes (keep runs-live: docs/live-run-2026-11-30.md)
  rm -rf .deepeval                                        # DeepEval is removed (TODO §3)
  rm -rf poc/graphchat poc/unit_trial                     # dropped experiments (memory: deal graph dropped); check git ls-files shows none tracked first
  # keep runs-golden/: docs/todo.md's chat-eval command uses --store runs-golden
  # 4. .claude/launch.json: delete the entries bid-ui-nokey, intake-api, matrix-oracle-nokey, fact-web (8770) if unused
  ```
  Also note for the owner: branch `worktree-m1-subsections` (locked worktree at `.claude/worktrees/m1-subsections`, tip 68f1c41
  "M2: ...") is **not merged**: another session's work; leave it.
- **Test hygiene list in item 40** (other part owns test moves; listed only): not planned here.
- **Touches**: the docs moved and the files linking them; `src/fact_extractor/chat/timing.py` (docstring path).
- **Behaviour change**: none.
- **Open questions**: drop runs-live-b/-json/-split now or after item 33? Default: after 33 (they are that trial's outputs).

---

### Item 26 (optional): split cli.py (890 lines)   (M · risk low) — optional, last

- **Verified**: `cli.py` 890 lines: shared helpers (:48-120), extract (:121-208), bid (:209-392), cards (:394-446), web (:448-473),
  eval (:475-806, 12 commands), Command tables and main (:807-890). Tests patch `cli.providers`, `cli.load_env`/`apply_dotenv`,
  `cli.load_playbook` (`tests/test_cli.py:122-152,208`, `tests/conftest.py:99`, `tests/eval/test_unit_labels.py:165-167`,
  `tests/bid/test_pairs.py:220`). Architecture: `tests/architecture/source.py:18` `SINGLE_FILE_LAYERS = ("cli",)` and
  `layer_of` treat `cli` as one file; `test_no_print_outside_cli` uses `layer_of(...) == "cli"`. Entry point
  `fact_extractor.cli:main` (pyproject:24). Ayar cites `cli.py:270-274`, `:322-324`.
- **Plan**: `src/fact_extractor/cli/__init__.py` (Command, GROUPS, build_parser, main, `_store`, `_fail`, `_store_arg`, the
  `providers`/`apply_dotenv`/`load_playbook` names tests patch — patched names must be looked up at call time through the module
  that owns them, so commands call `cli.providers` via `from . import shared`… simplest: keep those names in `cli/__init__.py`
  and have submodules call `from .. import cli as _cli`? No — circular. Instead put shared helpers and the patched names in
  `cli/common.py`, have commands use `common.providers.reader(...)`, and change the tests to patch `fact_extractor.cli.common`).
  Submodules: `cli/extract.py` (tag, anchors, extract), `cli/bid.py`, `cli/cards.py`, `cli/web.py`, `cli/eval.py`.
  Architecture: remove `"cli"` from `SINGLE_FILE_LAYERS`; `layer_of` then returns "cli" for `cli/*.py` as a package layer.
- **Why optional**: no bug; it moves ~900 lines, rewrites 10+ test patches and every Ayar cli citation, and collides with items 17,
  32, 34, 36b. Do it last or not at all. Default: not now.

---

### File map

| File | Items |
| --- | --- |
| src/fact_extractor/ledger/doc_changes.py | 9 |
| src/fact_extractor/api/conflicts.py, chat/bidrecord.py, chat/headless.py, outline/draft.py | 36a |
| src/fact_extractor/outline/shaping.py, outline/edits.py, outline/asking.py | 36a (26-Also c) |
| src/fact_extractor/summaries/answer_hash.py, structure/__init__.py | 36a |
| tests (24 ruff findings: listed in 36a) | 36a |
| .github/workflows/ci.yml, web/.nvmrc, pyproject.toml, uv.lock | 27 |
| src/fact_extractor/domain/keys.py (new), extract/label.py, extract/label_json.py, chat/home/args.py, chat/home/bidtool.py, chat/tools_write.py, ledger/service.py | 26-Also a |
| src/fact_extractor/llm/{openai_client,completion,picture,chat,embed,decisions,anthropic_text,anthropic_chat}.py | 26-Also b, 21e |
| src/fact_extractor/llm/openai_common.py (new) | 21e |
| src/fact_extractor/chat/judge.py, ledger/consistency.py, api/services.py, eval/chat_eval.py, scripts/rebuild_bid.py, settings.py | 26-Also b |
| src/fact_extractor/extract/pictures.py, llm/retry.py, llm/__init__.py | 6 |
| src/fact_extractor/cli.py | 26-Also b, 32, 34, 36b, 26 |
| src/fact_extractor/{summaries/fingerprint,extract/calls,read/pdf,chat/fastpath,chat/winners,chat/breakdown,chat/tools_write,eval/chat_eval,eval/conflict_eval,eval/search_eval,text/words}.py | 32 |
| tests/architecture/test_no_test_bid_names.py (new), tests/summaries/test_card_defs.py | 32, 35 |
| src/fact_extractor/summaries/{suggestions,widgets,card_defs,profiles,planner}.py | 35 |
| src/fact_extractor/store/layout.py | 35, 30 |
| tests/overviewkit.py, tests/summaries/test_overview_planner.py | 35 |
| src/fact_extractor/summaries/layout.py, outline/{answer,conflicts,shown}.py, eval/bid_eval.py | 36b (owner) |
| tests/conftest.py, tests/test_cli.py, tests/eval/test_unit_labels.py, tests/foundation/test_settings.py | 36b, 43 |
| README.md | 27, 30, 31, 34, 29 |
| .env.example | 30 |
| docs/AGENTS.md | 30, 21e, 6 |
| docs/CHAT.md | 30 |
| docs/DECISIONS.md | 27, 6, 30, 35 |
| docs/WEB_UI.md | 35 |
| docs/outline-how-it-works.md | 30, 34 |
| .claude/skills/ayar/*.md, tests/test_ayar_citations.py | 31, 36b |
| src/fact_extractor/eval/outline_score.py (new), eval/matrix_score.py, poc/outline/*, evals/matrix/score.py, evals/matrix/README.md | 34 |
| tests/summaries/test_fingerprint.py (new), tests/foundation/test_pictures.py, tests/foundation/test_llm.py, tests/chat/test_inturn.py (new) | 43, 21e, 26-Also b |
| tests/extract/test_picture_reading.py | 6 |
| docs/todo.md, TODO.md, docs/review-2026-12-02*.md, docs/compliance-matrix-todo.md, docs/plan-f-items.md | 29, 40 |
| docs/* archived list, chat/timing.py docstring | 40 |

### Suggested commits

1. `mypy: doc_changes builds its entries as JSON lists (as_list), clean on main again` — item 9
2. `Remove unused imports and dead outline/summaries pieces (ruff F401/F811/F541/F821)` — item 36a
3. `CI: ruff, mypy, pytest and the web checks on every push; Node pinned to 26` — item 27
4. `Standard keys and the key cleaner move to domain/keys.py` — 26-Also a
5. `Model clients take their model from the caller; no client reads Settings itself` — 26-Also b
6. `One OpenAI usage reader and one SDK-error mapping for every client (llm/openai_common.py)` — item 21e
7. `Pictures are retried like extraction calls; a rate-limited picture is read on the next try` — item 6 (+41 test)
8. `No test-bid names in app code; the check covers every prompt and source file` — item 32
9. `Drop the dead widget library: no suggestion reads library.json; card origin gone` — item 35
10. `Docs: README packages and tests, .env.example, AGENTS cards and tables, CHAT planning=None, DECISIONS 9.2, runs layout` — item 30
11. `Ayar: the outline tree, its evidence and expected behaviours; jq listed` — item 31
12. `eval matrix and eval outline in the CLI; the broken outline trial scripts removed` — item 34 (may split: matrix + delete trials, then outline port)
13. `Tests for the untested lines: fingerprint values, Word pictures, the langchain client, the in-turn log, bid run, eval search` — item 43
14. `cli: .env read by apply_dotenv directly; owner answers on old readers and eval bid` — item 36b (after answers)
15. `todo: one list; TODO.md, the 2026-12-02 review list, the matrix list and the F plan archived` — item 29
16. `Docs: archive finished plans and reviews` — item 40
17. (optional) `cli split into cli/{extract,bid,cards,web,eval}.py` — item 26
