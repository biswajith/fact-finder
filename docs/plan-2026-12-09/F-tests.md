## Part F: Test suite and the larger drops

Planner's notes, read first.

- **Baseline** (run once on e247145, `OPENAI_API_KEY= uv run pytest -q --durations=15`): **4,667 passed in 116.4 s**. The slow ones:
  `tests/golden/test_old_matches.py::test_tagging_matches` 23.9 s (it reads the Ulster PDF, 14 s, and the Oracle addendum PDF, 5.5 s);
  `tests/api/test_api_conflict_choice.py::test_an_answered_conflict_is_refused` 4.8 s (a bug, see H6); the two function-shape tests
  1.6 + 1.4 s; the 1,466 parametrized ids of `tests/architecture/test_layers.py` take about 10 s together. Full output:
  `/tmp/claude-1000/s/143184727956/scratchpad/F-baseline.txt`.
- **Expected after this part** (estimates, not measured): about **100 s** with every test, about **80 s** with `-m "not slow"`.
  Where the time goes: architecture rules 10 s to about 3.5 s (H3, H4); the poll bug 4.8 s to about 0.1 s (H6); the golden suite's
  21 s becomes the reading snapshot's 20 s, now marked `slow` (item 38); snapshots and trial tests about -0.5 s. The number of test ids
  falls from 4,667 to about 3,080 (1,460 fewer architecture ids, 88 + 52 fewer snapshot ids, 27 trial tests, 7 golden tests, about 10
  low-value or duplicate tests), with no rule checked less.
- **Gates for every commit below**: item 9 (strict mypy clean) lands first. `mypy` covers `src/fact_extractor` only (pyproject
  `files`), so test-only commits need `uv run mypy` only to prove nothing in `src` moved.
- **Prompt snapshot** command (from `tests/prompt_snapshot/update.py`): `OPENAI_API_KEY= uv run --offline python tests/prompt_snapshot/update.py`.
- **Ayar citations**: there is no update script. Run `OPENAI_API_KEY= uv run pytest tests/test_ayar_citations.py -q`; for each failure,
  find the quoted text in the cited file (`grep -n`) and change only the line number in `.claude/skills/ayar/{SKILL,TICKETS,EXPECTED}.md`.
- **Must not touch in this part**: `web/e2e/{helpers.ts,outline-live.spec.ts,server.py}` and the four untracked specs (another
  session's work). Every plan below keeps the names `server.py` imports (`chatkit`, `apikit`, `ledger_kit`, `apikit_bids`, `conftest`,
  `load.new_runs_copy`, `harbor`), so none of them needs `server.py` changed. The one step that would (the `tests/support` package) is
  deferred: "wait until committed".

Recommended build order: H (test hygiene) first, it is independent and cuts the run time; then 37; then 33 (if approved); then 38
(the safe steps today, the deletion when confirmed); then 25 phase 1.

---

### H. Test hygiene (the paragraph under item 40)   (size M · risk low)

Ten small pieces. Each is its own commit (see "Suggested commits"). Order inside H: H1, H2, H6, H5, H3, H4, H7, H8, H9, H10.

#### H1. Tests are not isolated from the developer's environment (the review said ".env"; it is the shell)   (S · low)

- **Problem**: five tests in `tests/test_cli.py` fail when the developer's shell has `FACT_EXTRACTOR_PROVIDER=anthropic` or
  `FACT_EXTRACTOR_RUNS` set. Worse, with `FACT_EXTRACTOR_PROVIDER=anthropic` and a real `ANTHROPIC_API_KEY` in the shell, a "no key" test
  would take the has-a-key path and reach a real client.
- **Verified**: the `.env` file is NOT read by tests: `tests/conftest.py:91-99` (`no_real_key`) already patches `cli.load_env` for the
  default path. But it removes only `OPENAI_API_KEY`:
  ```python
  monkeypatch.delenv("OPENAI_API_KEY", raising=False)
  monkeypatch.setattr(cli, "load_env", lambda path=".env": None if path == ".env" else apply_dotenv(path))
  ```
  Reproduced (no model can be reached: both keys empty):
  `OPENAI_API_KEY= ANTHROPIC_API_KEY= FACT_EXTRACTOR_PROVIDER=anthropic FACT_EXTRACTOR_RUNS=<scratch> uv run pytest tests/test_cli.py -q`
  gives **5 failed, 34 passed**: `test_eval_chat_lists_cases_and_needs_a_key_to_run`, `test_eval_conflicts_lists_cases_and_needs_a_key_to_run`,
  `test_eval_chat_list_shows_every_case_and_fails_when_some_cannot_be_resolved`, `test_cards_run_writes_the_cards_inline_and_a_second_run_writes_none`,
  `test_cards_run_needs_the_bid_and_a_key`.
- **Decision check**: DECISIONS 15.1 (no real model calls or network in tests). This closes a gap in it.
- **Change**: `tests/conftest.py`, replace `no_compose_call` and `no_real_key` with one autouse fixture:
  ```python
  @pytest.fixture(autouse=True)
  def clean_environment(monkeypatch):
      """No test sees the developer's environment: every variable Settings reads (FACT_EXTRACTOR_*, OPENAI_API_KEY,
      ANTHROPIC_API_KEY) is removed, and the CLI's default `.env` is not read. A test that wants a value sets it; `load_env` with
      an explicit path still reads that file. The chat's compose call is off unless a test turns it on."""
      import os
      from fact_extractor import cli
      from fact_extractor.settings import PROVIDER_KEYS, apply_dotenv

      for name in [n for n in os.environ if n.startswith("FACT_EXTRACTOR_")] + list(PROVIDER_KEYS.values()):
          monkeypatch.delenv(name, raising=False)
      monkeypatch.setenv("FACT_EXTRACTOR_CHAT_COMPOSE_EFFORT", "off")
      monkeypatch.setattr(cli, "load_env", lambda path=".env": None if path == ".env" else apply_dotenv(path))
  ```
- **Delete**: the now-redundant `monkeypatch.delenv("OPENAI_API_KEY", raising=False)` lines in `tests/test_cli.py:71,93,107,184,197,214`.
- **Tests / failing-first**: rerun the reproduction command above: 39 passed. Before the change, 5 failed.
- **Done means**: `OPENAI_API_KEY= uv run pytest -q` all pass; the reproduction command all pass.
- **Touches**: `tests/conftest.py`, `tests/test_cli.py`. **Must not touch**: `src/`.
- **Order and collisions**: item 36 may delete `cli.load_env` (a one-line wrapper, cli.py:48-50). Whoever lands second changes the
  patch target to `cli.apply_dotenv` (the name `main` would then call). `web/e2e/server.py` imports `conftest` for `ScriptedClient` only:
  unaffected.
- **Behaviour change**: none (tests only).

#### H2. Duplicate import test   (S · low)

- **Verified**: `tests/test_api.py:168-177` runs `import fact_extractor.api` in a subprocess and checks pymupdf/fitz/openai are not loaded.
  `tests/architecture/test_harness_contract.py:74-77` does the same for `fact_extractor.api`, `.llm`, `.models`, and also checks
  `langchain_openai`. The second check in test_api.py (`import fact_extractor`) adds nothing: importing `fact_extractor.api` already
  imported the package.
- **Change**: delete `test_importing_the_api_loads_no_pdf_or_model_library` and the now-unused `subprocess`, `sys` imports of `tests/test_api.py`
  (the file moves in H7; do H2 first).
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/test_api.py tests/architecture/test_harness_contract.py -q`.

#### H3. `test_function_shape.py` scans every file twice   (S · low)

- **Verified**: `tests/architecture/test_function_shape.py:123-133`: both tests run `breaches(p)` for every file (one pass = 1.1 s, measured).
- **Change**:
  ```python
  @functools.cache
  def _all_breaches() -> tuple[Breach, ...]:
      return tuple(b for p in NEW for b in breaches(p))

  def test_new_packages_keep_the_shape() -> None:
      bad = [b for b in _all_breaches() if b.key not in ALLOWED]
      assert not bad, "\n".join(f"{b.path}: {b.function}: {b.detail}" for b in bad)

  def test_the_allowlist_holds_only_real_exceptions() -> None:
      live = {b.key for b in _all_breaches()}
      ...  # unchanged below
  ```
  Also add `@functools.cache` to `parse` in `tests/architecture/source.py` (it returns an `ast.Module` nobody mutates), so H4's tests and
  these share one parse per file.
- **Failing-first**: add a 61-line function to any `src` file on a scratch checkout: the first test names it with its path. Revert.
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/architecture -q --durations=5`: the two shape tests together about 1.2 s.

#### H4. Architecture rules: 1,466 test ids, one per file and rule   (S · low)

- **Verified**: `tests/architecture/test_layers.py:44-121`: five rules, each `@pytest.mark.parametrize("path", NEW, ids=ID)` over 293 files.
  Messages name the file by `path.name` only (`service.py:12 imports ...`), which is ambiguous across packages once the ids are gone.
- **Change**: one test per rule, each looping over every file and collecting every breach; every message names the file by its path
  relative to the package. Sketch:
  ```python
  def _rel(path: Path) -> str:
      return str(path.relative_to(PKG))

  def _downward_breaks(path: Path) -> list[str]:
      layer = layer_of(path.relative_to(PKG))
      if layer is None and path.stem == "models":
          return []
      mine = LAYERS.index(layer) if layer else -1
      bad = []
      for name, line in _imports(path):
          ...  # the body of today's test, appending f"{_rel(path)}:{line} imports {name} (a higher layer)" etc.
      return bad

  def test_imports_go_downward_only() -> None:
      bad = [b for path in NEW for b in _downward_breaks(path)]
      assert not bad, "\n".join(bad)
  ```
  The same shape for `test_only_the_named_layer_imports_a_sdk`, `test_environment_is_read_only_in_settings`, `test_no_print_outside_cli`
  (each breach `f"{_rel(path)}:{lineno} print()"`) and `test_no_any_cast_or_type_ignore` (`_banned_typing` builds its strings with
  `_rel(path)` instead of `path.name`). Delete `ID` and the `pytest` import if unused.
- **Failing-first (and the check the brief asks for: every offending file is named)**: on a scratch checkout add `print()` to
  `src/fact_extractor/domain/ids.py` and to `src/fact_extractor/text/templates.py`; `test_no_print_outside_cli` fails with both
  `domain/ids.py:<n> print()` and `text/templates.py:<n> print()` in one message. Do the same with `import fastapi` in two files for the SDK
  rule. Revert.
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/architecture -q`: about 12 tests (6 here, 2 shape, harness contract), about 3.5 s
  instead of 10 s.
- **Behaviour change**: none. A failure now lists every breach of a rule in one message instead of one red id per file.

#### H5. The low-value test   (S · low)

- **Verified**: `tests/test_cli.py:51-56` `test_the_old_flat_commands_are_gone` (7 ids) checks that argparse refuses seven names that no
  longer exist. Nothing can bring them back by accident; `test_each_subcommand_parses_to_its_function` pins what exists.
- **Change**: delete it. **Done means**: `OPENAI_API_KEY= uv run pytest tests/test_cli.py -q`.

#### H6. The 200-poll test never waits for what it says   (S · low)

- **Problem**: `test_an_answered_conflict_is_refused` takes 4.8 s and does not check that the answer's run ended.
- **Verified** (probe in `/tmp/claude-1000/s/143184727956/scratchpad/F/poll/test_poll_probe.py`, a copy of the fixture run outside the repo):
  `tests/api/test_api_conflict_choice.py:86-90` reads `(...conflicts).json()[0]["run"]`, the **first** conflict of the bid
  (`q:f_b8893a5f8f`), not the answered one (`d:921731b7e4`). The first has no run, so the loop always runs all 200 times (4.3 s) and
  falls through without an assertion. The answered conflict's run had in fact ended (`failed`: the scripted model's reply is not an
  APPLIED line).
- **Change**: move the helper `finished(c, cid)` from `tests/api/test_api_conflict_run.py:36-42` into `tests/apikit.py` as
  ```python
  async def run_finished(c, base: str, cid: str) -> dict:
      """The run of conflict `cid` once it is no longer queued or running; fails after 3 s."""
      for _ in range(300):
          run = next(x for x in (await c.get(f"{base}/conflicts")).json() if x["id"] == cid)["run"]
          if run and run["status"] not in ("queued", "running"):
              return run
          await asyncio.sleep(0.01)
      raise AssertionError("the run did not end")
  ```
  In `test_api_conflict_run.py` replace `finished(c, cid)` by `run_finished(c, BID, cid)` and delete the local copy. In
  `test_api_conflict_choice.py` replace lines 86-90 by `if answered["run"] is not None: await run_finished(c, BASE, k["id"])`.
- **Failing-first**: point `run_finished` at a conflict id that has no run: it raises "the run did not end".
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/api/test_api_conflict_choice.py tests/api/test_api_conflict_run.py -q --durations=3`:
  the test is under 0.5 s.
- **Touches**: `tests/apikit.py` (imported by `server.py`, but only a function is added: safe), the two api test files.

#### H7. Helper kits into their folders; cross-folder test-module imports become kits   (M · low)

pytest runs in the default `prepend` import mode: `tests/` is on `sys.path` (it holds the root `conftest.py`) and each test folder is
put on it when a test module there is imported. So a kit used by one folder can live in that folder (the pattern of
`tests/bid/bidkit.py`, `tests/outline/*kit.py`), and a kit used by several folders stays at the root. Every basename under `tests/` must
stay unique (checked: no duplicates today; none of the moves below creates one).

Who imports each root kit today (counted with grep over `tests`, `web/e2e`, `scripts`, `.claude/skills`):

| kit | importers | plan |
|---|---|---|
| `kit.py` | 8 files in `tests/extract/` | `git mv tests/kit.py tests/extract/kit.py` |
| `homekit.py` | 5 in `tests/chat/` | `git mv tests/homekit.py tests/chat/homekit.py` |
| `briefkit.py` | 2 in `tests/api/` | `git mv tests/briefkit.py tests/api/briefkit.py` |
| `apikit_facts.py` | 8 in `tests/api/` | `git mv tests/apikit_facts.py tests/api/apikit_facts.py` |
| `ledger_kit`, `chatkit`, `apikit`, `apikit_bids`, `cardkit`, `overviewkit`, `conftest` | several folders, and `web/e2e/server.py`, `web/e2e/make_files.py`, `scripts/capture_mock_data.py` | stay |
| `tests/bid/bidkit.py` | 14 in `tests/bid/`, and the new `matrixkit` | `git mv tests/bid/bidkit.py tests/bidkit.py` (shared now) |

No import line changes for these moves: `from kit import ...`, `from homekit import ...` and so on resolve the same way.

Test modules imported as kits from another folder through `sys.path` hacks (these break when files move, and make a test file a kit):
- `tests/chat/test_chat_matrix.py:20-21` and `tests/eval/test_chat_eval_matrix.py:16-17`:
  `sys.path.insert(0, str(Path(__file__).parents[1] / "bid"))` / `from test_matrix import read_bid  # noqa: E402`.
  Change: new `tests/matrixkit.py` holding `RFP` (the bytes at `tests/bid/test_matrix.py:26`), `_answers` (renamed `answers`, :175) and
  `read_bid` (:203-214), importing `fact, new_bid, put, read` from `bidkit` and `ScriptedClient` from `conftest`. Then
  `git mv tests/bid/test_matrix.py tests/matrix/test_matrix.py` (new folder; no `__init__.py`, like the others) and it imports
  `from matrixkit import RFP, answers, read_bid`. In both chat/eval files delete the `sys.path.insert` line and import
  `from matrixkit import read_bid`; drop `sys`/`Path` imports if now unused.
- `tests/api/test_api_team_corrections.py:11-12` and `tests/chat/test_chat_values.py:17-18`:
  `sys.path.insert(0, str(Path(__file__).parents[1] / "ledger"))` / `from test_team_corrections import ...  # noqa: E402`.
  Change: new `tests/teamkit.py` holding `TEAM_AT`, `REASON`, `doc_entry`, `said`, `replaces`, `Kit`, `RFP`, `addendum`, `award`, `due`,
  `LATER` (today `tests/ledger/test_team_corrections.py:18-97`, moved as they are). The ledger test imports them
  `from teamkit import ...`; the api and chat files delete the `sys.path` lines and import from `teamkit`.

Rename: `git mv tests/summaries/test_widget_table.py tests/summaries/test_table.py` (it tests `summaries/table.py`; no importer).

The harness facade tests: `git mv tests/test_api.py tests/api/test_facade.py` (after H2). It imports `from conftest import ScriptedClient, task_name`,
which resolves from `tests/api/`. Its name does not start with `test_api_`, so `tests/api/test_api_routes.py:24-31` (one `test_api_<router>.py`
per router) is not confused by it.

The four Harbor build tests: new `tests/bid/test_harbor_build.py` with the module fixture `harbor_built` and the four tests of
`tests/test_e2e_server.py:37-85`, loading Harbor directly instead of through `server.py`:
```python
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fixtures" / "harbor"))
import harbor  # noqa: E402  (tests/fixtures/harbor/harbor.py)

@pytest.fixture(scope="module")
def harbor_built(tmp_path_factory):
    runs = tmp_path_factory.mktemp("harbor")
    harbor.install(runs)
    bid = Bid(Layout(runs), harbor.BID)
    facts = build(bid)
    return harbor, {f["fact_id"]: f for f in facts}, json.loads(bid.paths.conflicts.read_text())
```
`tests/test_e2e_server.py` keeps its two scratch-folder tests (they are about `server.py`).

The `tests/support` package: **not today**. It would turn ~120 import lines into `from support.x import ...` and must change these
lines, all outside `tests/`:
- `web/e2e/server.py:24` `sys.path[:0] = [str(REPO / "tests"), str(REPO / "tests" / "fixtures" / "golden"), str(REPO / "tests" / "fixtures" / "harbor")]`,
  `:26` `import chatkit`, `:32` `from apikit import ScriptedModels, create_app, make_services, settings_for`, `:33` `from ledger_kit import cite_all`,
  `:34` `from apikit_bids import fake_checker, handler, small_model`, `:35` `from conftest import ScriptedClient`;
- `scripts/capture_mock_data.py:17` `sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tests" / "fixtures" / "golden")]`,
  `:20` `from apikit import ScriptedModels, create_app, make_services, settings_for`, `:21` `from chatkit import ScriptedChat, call, planning`;
- `web/e2e/make_files.py:12,14` `sys.path[:0] = [str(REPO / "tests")]` / `from apikit_bids import CALL, NOTES, RFP`.
  `server.py` has another session's uncommitted edits: wait until committed. What it would add: one folder for the shared kits instead
  of eight files at the root. I would not do it.

- **Done means**: `OPENAI_API_KEY= uv run pytest -q` passes, and each moved folder passes alone (this is what catches a kit that only
  worked because another folder was imported first): `OPENAI_API_KEY= uv run pytest tests/extract -q`, `... tests/chat -q`,
  `... tests/api -q`, `... tests/matrix -q`, `... tests/bid -q`, `... tests/ledger -q`, `... tests/eval -q`, `... tests/summaries -q`.
  Also `OPENAI_API_KEY= uv run python -c "import sys; sys.path[:0]=['tests']; import chatkit, apikit, ledger_kit, apikit_bids"`
  (what `server.py` and the scripts import still resolves).
- **Order and collisions**: item 36 removes `Manifest.edit`, whose only user is `tests/briefkit.py`: if 36 lands first it edits
  `tests/briefkit.py`, else `tests/api/briefkit.py`. Item 35 deletes the library writer in `tests/overviewkit.py` (stays at root). Item 36
  may drop the `Anchor.citation()` assertion at `tests/test_api.py:187` (then in `tests/api/test_facade.py`).

#### H8. Two `make_ledger` functions   (S · low)

- **Verified**: `tests/chatkit.py:59-62` `make_ledger(tmp_path, facts=None, conflicts=None, documents=None)` (facts default `MORE`);
  `tests/ledger_kit.py:57-58` `make_ledger(tmp_path, facts, conflicts=None, checker=None)`. Call shapes seen (grep): never a fourth
  positional argument; `documents=` and `conflicts=` by keyword once; `checker=` never through make_ledger.
- **Change**: one function in `tests/ledger_kit.py`:
  ```python
  def make_ledger(tmp_path: Path, facts: list[dict] | None = None, conflicts: list[dict] | None = None, *,
                  documents: list[dict] | None = None, checker: Checker | None = None) -> Ledger:
      """The ledger of a bid whose build is `facts` (MORE when not given)."""
      return Ledger(make_bid(tmp_path, MORE if facts is None else facts, conflicts, documents=documents), checker)
  ```
  Delete the chatkit copy. In the 29 files that import it from chatkit (`tests/chat/test_card_cites.py`, `test_card_conflict.py`,
  `test_card_runner.py`, `test_chat_ask.py`, `test_chat_breakdown.py`, `test_chat_calendar.py`, `test_chat_chart.py`, `test_chat_contents.py`,
  `test_chat_log.py`, `test_chat_loop.py`, `test_chat_outline_marker.py`, `test_chat_plan.py`, `test_chat_progress.py`, `test_chat_refusals.py`,
  `test_chat_report.py`, `test_chat_sessions.py`, `test_chat_speed.py`, `test_chat_table.py`, `test_chat_values.py`, `test_chat_vectors.py`,
  `test_chat_winners.py`, `test_chat_writeup.py`, `test_conflict_runner.py`, `test_conflict_run.py`, `test_headless.py`, `test_turn.py`,
  `tests/eval/test_chat_eval.py`, `tests/ledger/test_consistency.py`, `tests/outline/test_outline_stored.py`) move `make_ledger` from the
  `chatkit` import to `from ledger_kit import make_ledger`. If chatkit itself calls `make_ledger`, it imports it from `ledger_kit`
  (it already imports `MORE, cite_all, make_bid` from there).
- **Done means**: full suite passes; `grep -rn "def make_ledger" tests` shows one.

#### H9. API tests that re-check ledger rules (the test-by-test pass)   (S · low)

The rule: an API test checks the route, the status code, the wire shape and one sign that the service ran; the rule itself is
tested once, in `tests/ledger` or `tests/bid`.

`tests/api/test_api_team_corrections.py` (7 tests) against `tests/ledger/test_team_corrections.py` and `tests/bid/test_team.py`:

| test | verdict | already covered by |
|---|---|---|
| `test_a_value_under_review_names_its_team_conflict_and_the_conflict_offers_the_three_choices` | **cut to smoke**: keep `(v["value"], v["status"], v["review"])` and the three option labels; drop the title, `meaning` and description text asserts | title/description/options: `tests/bid/test_team.py:100-107`; under_review: ledger `test_the_upload_time_decides_not_the_issue_date...`, `test_ask_the_buyer_keeps...` |
| `test_a_document_whose_only_news_is_a_team_correction_has_a_row_that_lists_it` | **move the rule to the ledger, then cut to smoke**: add to ledger `test_a_disputed_key_offers_use_the_documents...` an assert on `k.ledger.document_changes()` for ADD: `corrections == [{"conflict_id": ..., "key": "award.date", "ours": "2027-01-02", "theirs": "2027-01-22", "status": "asked", ...}]` and the empty `values/replaced/removed/raised/kept/settled`; the API test keeps only that the `doc:2` row exists with one correction | nothing today covers the no-replacement case in the ledger |
| `test_use_the_documents_on_a_disputed_key_retires_the_team_value_by_the_documents_and_their_dispute_asks_again` | **delete**, after adding one line to the same ledger test: `[x["status"] for x in ...document_changes()[1]["corrections"]] == ["applied"]` after `resolve(option=0)` | ledger `test_a_disputed_key_offers_use_the_documents_and_its_retire_names_no_one_document` (options, retire fields, value `needs_review`, `retired_by` "the documents"); the answer route: `tests/api/test_api_conflict_answer.py` |
| `test_setting_the_value_under_review_again_keeps_ours_and_the_value_is_decided` | **cut to smoke**: keep the PUT's 200 and `(value, status, review)`; drop the conflict, feed and doc-row asserts | ledger `test_setting_the_same_value_again_under_review_is_keep_ours_with_the_reason_given[ui,chat]`, `test_keep_ours_leaves_the_team_value_decided` ("kept") |
| `test_use_the_document_retires_the_team_value_into_its_history_and_the_feed_says_so` | **cut to smoke**: keep the answer's 200 and `v["earlier"][-1]["retired_by"] == "Addendum 1"` (the wire carries `earlier`) | ledger `test_a_retired_team_value_keeps_its_entry_and_shows_in_earlier` (the whole `earlier` row), `test_a_document_issued_after...` (effects text), `test_use_the_document_retires_and_reopen_restores` (no retire row of its own) |
| `test_the_documents_own_choice_is_a_resolve_from_the_document_with_its_label` | **delete** | ledger `test_a_document_issued_after_the_teams_change_retires_the_value_with_a_notice` (source, label, reason, corrections row, effects) |
| `test_the_due_date_row_says_who_won_and_the_other_date_comes_back_both_ways` | **keep** | nothing: the due row is built in `api/changes.py:35-85`. After item 19 moves it out of the route, re-check this one |

Second file, `tests/api/test_api_values.py` (7 tests, 2.2 s: each builds the Durham copy) against `tests/ledger/test_ledger_service.py`,
`tests/chat/test_chat_values.py`:

| test | verdict | already covered by |
|---|---|---|
| `test_values_list_the_current_value_its_sources_and_its_conflict` | **keep** (the values view's wire shape on a real bid) | |
| `test_the_key_conflict_is_in_the_conflicts_too` | **keep** (two lines; the key conflict's title is otherwise only in `tests/chat/test_chat_values.py` once the golden suite goes) | |
| `test_setting_a_value_settles_it_and_undo_takes_it_back` | **keep** ("The value was set" resolution label is asserted nowhere else: `grep -rn "The value was set" tests` finds only this file) | undo/description: ledger `test_set_value_is_one_change_that_every_fact_shows_and_undo_takes_back` |
| `test_choosing_an_option_of_the_conflict_sets_the_value_and_reopening_takes_it_back` | **keep** (a `set_value` change inside a conflict option, then reopen: not in `tests/ledger/test_answers.py`) | |
| `test_the_same_value_changes_nothing_unless_it_settles_a_dispute` | **cut to smoke**: keep `r.json()["unchanged"] is True`; drop the feed assert | ledger `test_set_value_is_one_change...:318` (`unchanged`, `len(log) == 1`) |
| `test_set_value_refusals` | **keep** (route validation and status mapping) | |
| `test_a_new_key_may_be_set_when_asked` | **cut to smoke**: fold into `test_set_value_refusals` as one accepted case (`new: True` gives 200 and `decided`) and delete the test | ledger `:323` (`new=True`), `tests/chat/test_chat_values.py:80` |

- **Failing-first** for the two ledger asserts added: change the expected `status` to `"kept"`: red. Revert.
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/api/test_api_team_corrections.py tests/api/test_api_values.py tests/ledger/test_team_corrections.py -q`.
- **Behaviour change**: none.

#### H10. Item list note: "tests/bid/test_matrix.py -> tests/matrix/" and "test_widget_table.py -> test_table.py"

Both are inside H7 above. The matrix move is only safe with `matrixkit` and `bidkit` at the root; moving the file alone breaks
`pytest tests/matrix` (no `bidkit` on the path) and the two `sys.path` hacks.

---

### Item 37: Prompt snapshot entries that are byte copies of a markdown file   (size S · risk low)

- **Problem**: every edit of a prompt file needs the snapshot regenerated and gives a second, identical diff to review: 88 of the 268
  snapshot entries are the markdown file itself.
- **Verified**: script `/tmp/claude-1000/s/143184727956/scratchpad/F/raw_entries.py` (output `.../F/raw_entries.out`) builds the snapshot
  and compares each entry with every markdown file under `src/fact_extractor` as loaded (file minus its final newline) and with every
  `## NAME` entry of one: **268 entries, 88 raw, 180 assembled** (the review's "~75" is low). Byte proof on a sample, stored fixture
  against the markdown bytes: `breakdown/system`, `cards/buyer`, `cards/buyer_told`, `cards/changed`, `cards/competitors`,
  `tooltext/ABOUT`, `tooltext/ADD_FACT`, `tooltext/ANSWER_MATRIX_ROWS`: all `True`.
  Raw by area: tooltext 30 (all of `chat/prompts/tools.md`), plan 20, cards 12, outline 6 (all but `plan.system`), chat 5
  (`ANSWER_FORM`, `CARD_TURN`, `CONFLICT_DECISION`, `SYSTEM_PROMPT`, `WRAP_UP`), home 4, matrix 3 (the systems), and one each of
  breakdown, check, group, picture, rules, winners, writeup (`write-system`), xref. The full list is in `raw_entries.out` (`RAW` lines).
  They come from `tests/prompt_snapshot/build.py`: the `vars(mod)` dump of upper-case constants (`:229-232`), the cards loop (`:189-191`),
  `_outline` (`:287-288`), `_home` (`:295-298`), and single lines (`:73-74,100,147,154,176,198-200,258,265`).
  Is each removed text still protected?
  - its words: the markdown file is in git, and `tests/foundation/test_templates.py` walks every prompt folder (LF, one final newline,
    no trailing spaces, every file loaded, slots exactly as the code names them: `text/templates.py:41-45`);
  - its use: the 30 tool texts are inside the assembled `tools/plan-tool-specs` (= `TOOL_SPECS` + the two plan tools, `chat/tools.py:144`),
    `chat/SYSTEM_PROMPT` inside `chat/system-prompt`, the plan texts inside `plan/explore`, `plan/execute*`, `plan/asked`, `plan/propose-json`;
    the outline, matrix, card and other system prompts are sent exactly as the file holds them (that is why they are raw);
  - a later code change that sends something other than the file (say `FIND = load(...) + extra`) must not slip through: see step 1.
- **Decision check**: DECISIONS 15.8 ("a snapshot test pins every text"), 2.18 and R14 (refactors must keep the assembled prompt
  byte-identical). The change keeps 2.18/R14 (assembled texts stay pinned) and needs 15.8 amended (step 3).
- **Change**:
  1. `tests/prompt_snapshot/build.py`: keep every producer as it is (they list every text the package sends) and filter at the end, so an
     entry that stops being a plain file copy comes back on its own and fails the names test:
     ```python
     import re
     import fact_extractor

     _ENTRY = re.compile(r"(?m)^## (\S+)\n")


     def _markdown_texts() -> frozenset[str]:
         """Every prompt file of the package as it is loaded (the file without its final newline) and every `## NAME` entry of one
         (text/templates.py). An entry of the snapshot equal to one of these is that file in git: it is not stored twice."""
         out: set[str] = set()
         for md in Path(fact_extractor.__file__).parent.rglob("*.md"):
             body = md.read_text(encoding="utf-8")[:-1]
             out.add(body)
             parts = _ENTRY.split(body)
             if parts[0] == "" and len(parts) > 1:
                 bodies = parts[2::2]
                 out.update(b[:-2] if n < len(bodies) - 1 else b for n, b in enumerate(bodies))
         return frozenset(out)


     def build() -> dict[str, str]:
         out: dict[str, str] = {}
         for part in PARTS:
             part(out)
         raw = _markdown_texts()
         return {name: text for name, text in out.items() if text not in raw}
     ```
     Update the module docstring: "An entry whose text is exactly one markdown file of the package, or one `## NAME` entry of one, is
     left out: the file in git is that text, and `tests/foundation/test_templates.py` checks it. The assembled texts are pinned."
  2. `tests/test_prompt_snapshot.py` docstring: "This pins the assembled text; a text sent exactly as its markdown file holds is pinned by
     the file."
  3. `docs/DECISIONS.md` 15.8, amend: "*Amended 2026-12-xx: the snapshot pins every assembled text; a text sent exactly as one markdown
     file (or one `## NAME` entry) holds is that file in git and is not stored twice. An entry that stops being a plain copy comes back by
     itself.*"
- **Delete**: the 88 fixture files (the update script deletes them: `update.py:30-31`): `tests/fixtures/prompts/tooltext/*.txt` (all 30,
  the folder goes), `cards/*.txt` (all 12, the folder goes), `outline/{find,place,repair,review-all,review-part,structure}.system.txt`,
  `chat/{ANSWER_FORM,CARD_TURN,CONFLICT_DECISION,SYSTEM_PROMPT,WRAP_UP}.txt`, `home/{bid-note,combine,portfolio,system}.txt`,
  `matrix/{blocks,crosswalk,places}-system.txt`, the 20 `plan/` files listed in `raw_entries.out`, `breakdown/system.txt`, `check/task.txt`,
  `group/system.txt`, `picture/system.txt`, `rules/system.txt`, `winners/system.txt`, `writeup/write-system.txt`, `xref/task.txt`.
- **Tests / failing-first**: `test_the_snapshot_names_every_prompt_and_nothing_else` is the guard. Check: in a scratch checkout change
  `src/fact_extractor/outline/texts.py` so `FIND` gets `+ " "`: the names test fails naming `outline/find.system`. Revert.
- **Regenerate**: `OPENAI_API_KEY= uv run --offline python tests/prompt_snapshot/update.py` (prints "180 prompts written"; 88 deleted).
- **Done means**: `OPENAI_API_KEY= uv run pytest tests/test_prompt_snapshot.py tests/foundation/test_templates.py -q` (181 + 119 ids);
  `git status` shows only deletions under `tests/fixtures/prompts/` plus the two test files and DECISIONS.
- **Touches**: `tests/prompt_snapshot/build.py`, `tests/test_prompt_snapshot.py`, `tests/fixtures/prompts/**` (deletions), `docs/DECISIONS.md`.
  **Must not touch**: any `src` prompt file.
- **Order and collisions**: items 11-13 (chat tool descriptions and `set_value.kind`) change `chat/prompts/tools.md` and the arg models:
  after 37 they regenerate only `tools/plan-tool-specs.txt` (and `chat/system-prompt.txt` if rule text moves), not 30 `tooltext/` files.
  Land 37 first; if 11-13 land first, 37 is unchanged (it re-runs the update). Item 32 extends the test-RFP-name check to every prompts
  folder: it reads `src/**/prompts/*.md`, not the snapshot, so the order does not matter; if its author chose to scan
  `tests/fixtures/prompts` instead, it must scan the markdown files after 37 (the raw copies are gone). Item 33 removes 52 more entries:
  independent; each runs the update command.
- **Behaviour change**: none.
- **Open questions**: none.

---

### Item 33: Remove the two trial modes, `--layers split` and `--output json` (IF THE OWNER APPROVES; TODO.md:36)   (size M · risk low)

- **Problem**: two measured-and-rejected trials (DECISIONS 8.9, 8.10) stay in the extraction code: about 400 lines of src, 27 tests,
  52 snapshot fixtures, 3 prompt files and two command-line switches on `extract`, `bid run` and `scripts/rebuild_bid.py`.
- **Verified** (every reference, grep over src, scripts, tests, fixtures, docs, README, TODO.md, evals, `.claude/skills`):
  - `src/fact_extractor/extract/config.py:8-10` (`Layers`, `Output`, `JsonShape`), `:27-31` (`layers`, `key_votes`, `mention_votes`,
    `output`, `json_shape`), `:37-39` `__post_init__` (only the "json with split" refusal).
  - `extract/pipeline.py:38-39` (import of `label_json`), `:35-36` (imports `KEY_LAYER, LABEL_LAYER, MENTIONS_LAYER, answered, key_task,
    mentions_task`), `:65-66` (`SPLIT_VERSION`, `JSON_VERSION`), `:132-137` `version_for`, `:149` `_Plan.split`, `:152-177` `_Layer.schema`
    and the json/split branches of `_layers`, `:186-187` (`schema=`), `:211-212` (schema in `prompt_hashes`), `:237` (`split` flag),
    `:265-289` `_read_layers` (json and KEY/MENTIONS branches), `:344` + `:357-368` `_layers_report`, `:371-387` `_by_layer`, `:390-393`
    (`split` param of `_call_report`), `:443`.
  - `extract/label.py:41-43` (`LABEL_LAYER, KEY_LAYER, MENTIONS_LAYER`), `:49` `_LAYER_TASK`, `:50-54` the `NONE_ALONE` and `LAST_ALONE`
    entries, `:56-67` the `alone` parameters of `key_rules`/`mention_rules`, `:76-88` `_layer_task`, `key_task`, `mentions_task`,
    `:144-182` the `at` parameter of `parse_keys`/`parse_mentions` (only split passes `at=1`), `:187-190` `answered`.
  - `extract/label_json.py` (171 lines, whole file); prompt files `extract/prompts/layer-task.md`, `label-task-json.md`,
    `label-json-parts.md`; the `## NONE_ALONE` entry of `label-keys.md` and `## LAST_ALONE` of `label-mentions.md`.
  - `extract/calls.py:31-34` `ends()` (`spec.schema is not None or ...`) and `:54` `CallSpec.schema`; `:193` passes it into `Request`.
    No other code sets `CallSpec.schema` (grep `CallSpec(`: pipeline, `bid/group.py:146`, `bid/breaches.py:111`, `bid/relate.py:336`).
  - `extract/__init__.py:11-15` (exports `JsonShape, Layers, Output, version_for`).
  - `bid/process.py:22` (imports), `:46-48` (`Options.layers/output/json_shape`), `:56-58` (`__post_init__`), `:60-66` `config_for`,
    `:294,307` (`version_for(config_for(...))`).
  - `cli.py:121-128` `_extract_config`, `:144,151` (`version_for`), `:177-181` `_output_args`, `:191-195` (`--layers`, `--key-votes`,
    `--mention-votes`), `:336-339` (Options in `bid run` with its `try/except ValueError`), `:384-385` (`bid run --layers` and `_output_args`).
  - `scripts/rebuild_bid.py:70-71,89,97,104-105,114-116,130-131`.
  - `bid/plan.py:16` comment ("the plan prices the default (joined) mode").
  - Tests: `tests/extract/test_split.py` (11 tests), `tests/extract/test_json_output.py` (15 tests, 16 ids; it imports from test_split),
    `tests/bid/test_process.py:54-63` (`test_a_split_result_is_stored_under_its_own_version...`), `tests/foundation/test_prompt_records.py:29-32`,
    `tests/prompt_snapshot/build.py:63-67,69-70,72` and `:311` (`("split", ...), ("json", ...)` rows of `hashes/all`).
  - Fixtures: 52 files in `tests/fixtures/prompts/label/`: per playbook (7) `<pb>.key-layer`, `<pb>.json-{array,object}`,
    `<pb>.json-{array,object}.nokeys`, `<pb>.json-{array,object}.schema` (49), plus `mentions-layer`, `key-rules.alone`, `mention-rules.alone`.
    `hashes/all.txt` changes (two rows per playbook go).
  - Docs: `README.md:96-98` (the switches paragraph), `:203` (links to the two trial docs); `TODO.md:25-26` (table rows 6 and 7), `:36`
    (the decision checkbox), `:115-130` (sections 6 and 7); `docs/AGENTS.md:44`; `docs/split-layers.md`, `docs/structured-output.md`;
    `docs/DECISIONS.md` 8.9 and 8.10. No reference in `evals/`, `web/`, or the Ayar skill's text (`key_votes` there is the joined field, which stays).
  - **`Request.schema`**: pinned by `tests/architecture/test_harness_contract.py:52-54` (field list and default `None`) under DECISIONS
    15.12. After the removal **nothing in `src` sets it** (`calls.py:193` is the only constructor that passed one); `llm/openai_client.py:34-39`
    and `llm/anthropic_text.py:43-47,85` still honour it for a harness caller, and `tests/foundation/test_anthropic_text.py:143-148` tests the
    Anthropic side. The OpenAI side (`_response_format`) has **no test today** (only the picture client's is tested). It stays, with a new test (step 9).
  - **Versions and stored results**: `version_for` gives `x-9` (joined), `x-9+split`, `x-9+json-array|object`. After the change every
    result is looked up under `VERSION` alone. A result stored under a `+split`/`+json-` version is then never found, so it is orphaned
    (never reused, still on disk). Local check (counts only): `runs/_docs/index.json` holds x-6 (7), x-7 (6), x-8 (6), x-9 (1), **no split or
    json**; `runs-golden` none; the only ones are in the git-ignored trial folders `runs-live-split` (2 at `x-2+split`) and `runs-live-json`
    (4 at `x-2+json-*`), already orphaned since x-3. No bid manifest under `runs/` names a split or json result (grep of `*.json` for
    `"x-N+split|+json`: none). The joined version string `x-9` does not change, so no joined result is orphaned.
  - Ayar citations that move (line shifts in files this item edits): `TICKETS.md:192` (`extract/pipeline.py:64` `VERSION = `),
    `SKILL.md:52` (`cli.py:270-274`), `SKILL.md:66` (`cli.py:322-324`), `EXPECTED.md:21` and `TICKETS.md:18` (`bid/process.py:325-326`),
    `TICKETS.md:209` (`process.py:315-316`), `TICKETS.md:220` (`process.py:322`). `label.py:4-5` is above every edit.
- **Decision check**: DECISIONS 8.9 (split built, not adopted, "a split result is stored under its own version"), 8.10 (JSON tried,
  not adopted, "**Nothing was removed**; JSON with split is refused"), 15.12 (harness names: `Request.schema` stays), 15.8 (every prompt
  file is loaded by some module: the three trial files must be deleted with their loaders, or `test_templates` fails). The removal
  contradicts nothing recorded; 8.9/8.10 get an amendment (step 10).
- **Separable?** Yes, two commits: **split first** (its removal also deletes the json-with-split refusal, which leaves the JSON commit
  simpler), then **JSON**. They edit the same functions (`_layers`, `_read_layers`, `_layers_report`, `version_for`, `config_for`, cli args,
  build.py), so each commit leaves the code compiling and green on its own; the final shape is the same either way.
- **Change** (final shape after both commits; the commit split is given after the steps):
  1. `extract/config.py`: delete `Layers`, `Output`, `JsonShape`, the five fields and `__post_init__`; drop the `Literal` import.
  2. `extract/label.py`: delete `LABEL_LAYER/KEY_LAYER/MENTIONS_LAYER` and their comment, `_LAYER_TASK`, `_layer_task`, `key_task`,
     `mentions_task`, `answered`. `_KEYS = load_sections(..., names=("NONE", "RULES"), ...)`, `_MENTIONS = load_sections(..., names=("LAST", "RULES"), ...)`.
     ```python
     def key_rules(pb: Playbook, known: Mapping[str, str] | None = None) -> str:
         """`known`: the keys the bid's other documents already use, each with a value it was given, so this
         document names the same value the same way."""
         none = fill(_KEYS["NONE"], continues=CONTINUES, nothing=NOTHING)
         used = "\n" + fill(_USED_KEYS, known="; ".join(f"{k}={v}" for k, v in known.items())) if known else ""
         return fill(_KEYS["RULES"], none=none, noun=pb.noun, keys=", ".join(STANDARD_KEYS)) + used

     def mention_rules() -> str:
         return fill(_MENTIONS["RULES"], last=fill(_MENTIONS["LAST"], continues=CONTINUES, nothing=NOTHING))
     ```
     `parse_keys(text, ids)` and `parse_mentions(text, ids)` lose `at`; inside, `_tail(line, 3)` and `_tail(line, 4)`; docstrings drop "(the
     second of a KEY line)" / "(the second of a MENTIONS line)". The joined prompt text is unchanged (the `NONE`/`LAST` entries stay).
  3. `extract/prompts/label-keys.md`, `label-mentions.md`: delete the `## NONE_ALONE` / `## LAST_ALONE` entries (keep one blank line between
     the remaining entries). Delete `layer-task.md`, `label-task-json.md`, `label-json-parts.md`, `extract/label_json.py`.
  4. `extract/calls.py`: delete `CallSpec.schema`; `ends()` becomes `return has_end(text)` (or callers call `has_end` and `ends` goes: check
     its callers); `:193` `Request(self.system, self.document, spec.task, spec.effort, spec.max_tokens, self.cache_key)`.
  5. `extract/pipeline.py`: delete `SPLIT_VERSION`, `JSON_VERSION`, `version_for`, `_Layer`, `_layers`, `_layers_report`, `_by_layer`, the
     `cost` and `CallRecord` imports if unused. Keep the call names and order exactly (`LABEL{k}#{vote}`, kind `label`):
     ```python
     def _label_task(pb: Playbook, job: Job) -> Callable[[Sequence[str]], str]:
         return lambda ids: label_task(ids, pb, keys=job.cfg.keys, known=job.known_keys)


     def _label_specs(parts: Sequence[Sequence[str]], pb: Playbook, job: Job) -> tuple[list[CallSpec], list[tuple[int, list[str]]]]:
         cfg, task = job.cfg, _label_task(pb, job)
         specs, wanted = [], []
         for vote_no in range(1, cfg.votes + 1):
             for k, ids in enumerate(parts, start=1):
                 specs.append(CallSpec(f"LABEL{k}#{vote_no}", "label", task(ids), cfg.label_max_output_tokens, tuple(ids),
                                       cover=lambda text, units: label_covered(text, units, pb)))
                 wanted.append((vote_no, list(ids)))
         return specs, wanted
     ```
     `_Plan.layer_parts` becomes `label_parts: list[tuple[int, list[str]]]`; `_Plan.split` goes. `prompt_hashes`:
     `out["label"] = prompt_hash(_label_task(pb, stand_in)(STAND_IN_IDS))` (same hash as today: the joined path never added a schema).
     ```python
     def _read_labels(plan: _Plan, results: Sequence[CallResult], *, pb: Playbook, job: Job) -> tuple[
             list[dict[str, Label]], list[dict[str, KeyValue]], list[dict[str, Names]]]:
         """The label, key and names of each pass: one LABEL line holds all three."""
         n = job.cfg.votes
         passes: list[dict[str, Label]] = [{} for _ in range(n)]
         key_passes: list[dict[str, KeyValue]] = [{} for _ in range(n)]
         mention_passes: list[dict[str, Names]] = [{} for _ in range(n)]
         for (vote_no, ids), result in zip(plan.label_parts, results):
             passes[vote_no - 1].update(parse_labels(result.text, ids, pb))
             key_passes[vote_no - 1].update(parse_keys(result.text, ids))
             mention_passes[vote_no - 1].update(parse_mentions(result.text, ids))
         return passes, key_passes, mention_passes
     ```
     `_report` loses `**_layers_report(job)`; `_call_report(ex, results, seconds)` loses `model` and `split` (and the `by_layer` key);
     `extract()` calls it without them. Update the comment on `VERSION` only if it mentions the modes (it does not).
  6. `extract/__init__.py`: `from .config import Config`; `from .pipeline import VERSION, Carry, Job, Result, chunk_ids, chunks, extract`;
     `__all__` without `JsonShape`, `Layers`, `Output`, `version_for`.
  7. `bid/process.py`: import `VERSION` instead of `JsonShape, Layers, Output, version_for`; delete the three `Options` fields and
     `__post_init__`; docstring "the number of votes, a step listener, a call log" stays.
     ```python
     def config_for(pb: playbooks.Playbook, opts: Options) -> Config:
         """The extraction settings of one document: the caller's (or the defaults) with the votes the caller asked for, else
         the playbook's."""
         base = opts.cfg or Config(votes=pb.votes)
         return dataclasses.replace(base, votes=opts.votes or (opts.cfg.votes if opts.cfg else pb.votes))
     ```
     `:294` and `:307`: `ResultKey(d.doc_id, d.sha256, version_of(VERSION, pb.key))` (the votes never changed the version).
  8. `cli.py`: `_extract_config` without the `try/except` (Config no longer raises):
     ```python
     def _extract_config(args: argparse.Namespace) -> Config:
         cfg = Config(votes=int(args.votes), statements=not args.no_statements, check=not args.no_check, xref=not args.no_xref)
         return dataclasses.replace(cfg, max_parallel=int(args.parallel)) if args.parallel else cfg
     ```
     `run_extract`: drop `from .extract import version_for`; `found = store.find(ResultKey(d.doc_id, d.sha256, version_of(VERSION, load_playbook(d.playbook).key)))`
     with `VERSION` imported from `.extract`. Keep `model=args.model or settings.model` in Options (the call log prices calls with it) and
     change its comment to "the call log prices the calls at it". Delete `_output_args`, the `--layers`, `--key-votes`, `--mention-votes`
     arguments of `_extract_args`, and `--layers` + `_output_args(p, default=None)` of `_bid_run_args`. `run_bid_run`: build `Options(...)`
     without `layers/output/json_shape` and without the `try/except ValueError` (nothing raises there now).
  9. `llm`: no source change. Add to `tests/foundation/test_llm.py` (the only user of `Request.schema` is now the harness):
     ```python
     async def test_a_request_with_a_schema_asks_for_strict_json_and_one_without_sends_no_format() -> None:
         seen: dict[str, object] = {}
         client = OpenAIClient("m", api_key="not-a-key")
         client.client = _fake_sdk([], seen)  # type: ignore[assignment]
         schema: dict[str, object] = {"type": "object", "properties": {}, "required": [], "additionalProperties": False}
         await client.complete(dataclasses.replace(REQ, schema=schema), lambda _t: None)
         assert seen["response_format"] == {"type": "json_schema", "json_schema": {"name": "answer", "schema": schema, "strict": True}}
         seen.clear()
         await client.complete(REQ, lambda _t: None)
         assert "response_format" not in seen
     ```
     (The scripted client's recording of a schema, `test_json_output.py:200`, is not moved: `Scripted` records the whole `Request` and is
     tested in `test_llm.py:466-497`.)
  10. Docs. `docs/DECISIONS.md` 8.9, append: "*Removed 2026-12-xx (commit): the switches, the code, its tests and snapshot entries. A result
      stored under `x-N+split` is never looked up again; none exists under the current version. The measurement above stands; the trial
      notes are in docs/archive/split-layers.md.*" 8.10: replace "Nothing was removed; JSON with split is refused." with "No line parser was
      removed by the trial. *The trial itself was removed 2026-12-xx (commit): `--output json`, `extract/label_json.py`, its prompt files and
      tests; a result stored under `x-N+json-*` is never looked up again; notes in docs/archive/structured-output.md.*"
      `git mv docs/split-layers.md docs/archive/split-layers.md`, `git mv docs/structured-output.md docs/archive/structured-output.md`; add a
      first line to each: "Archived 2026-12-xx: the trial was removed (DECISIONS 8.9/8.10); this is the record of the measurement."
      `README.md:96-98`: delete the trial-switch sentence, keep "the `eval label-*` commands take `--playbook` and `--doc-id`. `--help` on each
      command is complete. The compliance matrix has no command: it is drafted from the web app." `README.md:203`: the row keeps
      `docs/split-votes.md` only. `TODO.md:25-26`: "Trial removed 2026-12-xx (DECISIONS 8.9)" / "(DECISIONS 8.10)" with links to
      `docs/archive/...`; `:36` checked `[x]` with "removed 2026-12-xx"; sections 6 and 7 (`:115-130`): one line each, "Trialled and removed
      (DECISIONS 8.9)", the open sub-items deleted. `docs/AGENTS.md:44`: delete the paragraph. `bid/plan.py:16` comment: drop "(joined)".
- **Delete**: everything listed under Verified, plus `tests/extract/test_split.py`, `tests/extract/test_json_output.py`,
  `tests/bid/test_process.py::test_a_split_result_is_stored_under_its_own_version_and_is_not_taken_for_a_joined_one`, the split/json lines
  of `tests/foundation/test_prompt_records.py:29-32` (keep the joined and call-transcript asserts), `tests/prompt_snapshot/build.py:63-67`
  (`key-layer`, the `for shape` loop), `:69-70,72` (`mentions-layer`, `key-rules.alone`, `mention-rules.alone`; keep `:71`
  `label/mention-rules`), `:24` the `label_json` import, `:311` becomes `rows[f"extract.{pb.name}"] = prompt_hashes(pb, Job("d", Config()))`
  (key renamed: one mode now; the fixture `hashes/all.txt` changes accordingly). `tests/bid/bidkit.py` `reader(..., **opts)` stays (other
  options still pass through).
  Joined-mode checks that live only in the trial files and are worth keeping, move them first to `tests/extract/test_pipeline.py`:
  from `test_split.py:74-80` `test_the_default_sends_the_calls_it_always_sent` the assert `"mode" not in res.report and "by_layer" not in
  res.report and "layers" not in res.report` (append to `test_the_round_is_label_times_votes_then_state_then_check_and_xref`); from
  `test_json_output.py:95-101` the assert `all(r.schema is None for r in client.requests)` (same test). The rest of the default checks are
  already in `test_the_round_is_...` and `tests/extract/test_label.py`.
- **Tests**: no new behaviour; the new OpenAI schema test (step 9) and the two moved asserts. Failing-first for the moved asserts: put
  `"mode": "joined"` into `_report`: red.
- **Regenerate**: prompt snapshot (52 files deleted, `hashes/all.txt` rewritten without the split/json rows and with `extract.<pb>` keys):
  `OPENAI_API_KEY= uv run --offline python tests/prompt_snapshot/update.py`. Check the diff: no file other than `label/*json*`,
  `label/*key-layer*`, `label/*alone*`, `label/mentions-layer.txt` and `hashes/all.txt` may change. No openapi change (no API model touches
  these settings): confirm with `OPENAI_API_KEY= uv run pytest tests/api/test_api_openapi.py -q`. Ayar: re-point the seven citations listed
  above (`OPENAI_API_KEY= uv run pytest tests/test_ayar_citations.py -q` until green).
- **Done means**: `uv run mypy` clean; `OPENAI_API_KEY= uv run pytest -q` all pass; `grep -rnE "label_json|json_shape|SPLIT_VERSION|JSON_VERSION|version_for|key_task|mentions_task|KEY_LAYER|--layers|--json-shape|key_votes=|mention_votes" src scripts tests docs README.md TODO.md .claude/skills`
  finds nothing but `key_votes` of facts/labels and the archived docs; `OPENAI_API_KEY= uv run fact-extractor extract --help` lists no
  `--layers/--output/--json-shape/--key-votes/--mention-votes`.
- **Commit 1 (split)**: config `layers/key_votes/mention_votes` and `__post_init__`; label.py layer pieces and `alone`/`at`/`answered`;
  `layer-task.md` and the two `_ALONE` entries; pipeline split branches, `SPLIT_VERSION`, `_by_layer`, `_layers_report`'s split part,
  `_Plan.split`; cli `--layers/--key-votes/--mention-votes`; `Options.layers` and its `__post_init__`; rebuild_bid `--layers`; test_split.py,
  the test_process test, test_json_output.py's `test_json_with_split_layers_is_refused` and its `import test_split` (copy `CODES, KEYS,
  NAMES, joined_line` into test_json_output.py, which goes in commit 2 anyway), prompt_records split line, build.py key-layer/mentions/alone
  entries and the split hash row; DECISIONS 8.9; `docs/split-layers.md` archived; README/TODO/AGENTS split sentences.
  **Commit 2 (JSON)**: the rest.
- **Touches**: `src/fact_extractor/extract/{config,label,pipeline,calls,__init__}.py`, `extract/label_json.py` (deleted),
  `extract/prompts/{layer-task,label-task-json,label-json-parts}.md` (deleted), `extract/prompts/{label-keys,label-mentions}.md`,
  `src/fact_extractor/bid/{process,plan}.py`, `src/fact_extractor/cli.py`, `scripts/rebuild_bid.py`, `tests/extract/{test_split,test_json_output}.py`
  (deleted), `tests/extract/test_pipeline.py`, `tests/bid/test_process.py`, `tests/foundation/{test_prompt_records,test_llm}.py`,
  `tests/prompt_snapshot/build.py`, `tests/fixtures/prompts/label/*`, `tests/fixtures/prompts/hashes/all.txt`, `docs/DECISIONS.md`,
  `docs/{split-layers,structured-output}.md` (moved), `docs/AGENTS.md`, `README.md`, `TODO.md`, `.claude/skills/ayar/{SKILL,TICKETS,EXPECTED}.md`.
  **Must not touch**: `llm/types.py` (`Request.schema` stays), `llm/openai_client.py`, `llm/anthropic_text.py`, `llm/scripted.py`.
- **Order and collisions**: after item 9 (mypy). Item 17 (reading wired three times) rewrites `cli.py:315-345` and `scripts/rebuild_bid.py:69-93`
  around the same `process.Options(...)` calls: land 33 first (it only removes three keyword arguments there), then 17 has less to
  reconcile. Item 8 edits `bid/process.py:146-159,271-293`: the two `version_for(...)` lines at `:294,307` become `VERSION`; either order,
  a one-token conflict at most. Item 26 (cli split) and item 32 (test-RFP names in cli help at `cli.py:731-749`) shift cli lines: whoever
  lands last re-points the Ayar cli citations. Item 29 (one to-do list) rewrites `TODO.md`: land 33 first or hand 29 the edits above.
  Item 30 (README test count) should count after 33, 37, 38 and H. Item 40 archives other docs into the same `docs/archive/`: no conflict.
  Item 37 also regenerates the snapshot: independent.
- **Behaviour change**: the CLI loses five switches on `extract` and `bid run` and three on `scripts/rebuild_bid.py` (argparse now
  refuses them). A stored result under a `+split`/`+json-` version is no longer found (none exists under x-9). Joined extraction: no change
  in calls, prompts, prompt hashes, report keys or stored version. The Java port: the trial modes are gone from the reference; nothing it
  should port changes.
- **Open questions for the owner**: (1) approve the removal (TODO.md:36). Default: remove. (2) Keep `Request.schema` in the harness
  contract although the app no longer sets it? Default: keep (DECISIONS 15.12; the harness may use it; it costs one field and two short
  branches), now with a test.

---

### Item 38: Retire the golden recordings of the pre-rewrite code (IF THE OWNER CONFIRMS the Java port does not use them)   (size M · risk med)

- **Problem**: `tests/golden/test_old_matches.py` (1,237 lines) compares today's output with recordings of the code before the rewrite,
  through 51 commits' worth of `with_*` / `as_*_now` converters (`:520-870`, `:926-1120`). Each intended change adds a converter; the
  test is slow (21 s) and the Durham fixture it loads is converted from the old layout on every use by 9 other readers.
- **Verified**:
  - What it pins: `test_tagging_matches` (the readers on two real PDFs and the `examples/multi-doc` files, minus pictures, `:905-909`),
    `test_prompts_match` (`:912`, the request bodies of LABEL/STATE/CHECK/XREF/RELATE/WHO/SPEAKERS/CLASSIFY/GROUP/PAIRS/CONSISTENCY/FEEDBACK
    and the OpenAI `WIRE` body, through 9 converters), `test_ids_match`, `test_bid_build_matches`, `test_replay_matches`,
    `test_scripted_extraction_matches`, `test_scripted_chat_turn_matches`, `test_durham_copy_is_the_stored_bid`, `test_fixtures_exist_and_are_small`.
  - `tests/golden/capture.py` runs every `produce_<kind>` and writes `tests/fixtures/golden/<kind>.json[.gz]` through `load.write`; its
    docstring says never to run it now. All `produce_*` use scripted clients only: `ScriptedClient` (conftest), `Scripted`, and `Recorder`
    standing in for the langchain client inside `OpenAIDecisionsClient(invoker=...)`; `_wire_example` sets `OpenAIClient.client` to a fake.
    So capturing calls no model; and with `OPENAI_API_KEY=` the real clients refuse before any network
    (`tests/foundation/test_llm.py::test_a_missing_key_is_a_clear_error_not_an_sdk_one`).
  - `tests/extract/test_prompt_bytes.py` (27 lines) imports `test_old_matches` and runs `produce_prompts()` to check that every round-one
    call shares system, document and cache key, and the key starts `fx-`.
  - `tests/foundation/test_llm.py:45-55` `_golden(kind)` loads `load.py` by path; the only use is `:426`, the FEEDBACK requests of the
    judge (decisions client), not the extraction wire body. The extraction wire body is pinned only by `WIRE` in `test_prompts_match`; I
    checked that today's body equals the recording exactly (`True`):
    `{"max_completion_tokens": 123, "messages": [{"content": "SYSTEM", "role": "system"}, {"content": "DOCUMENT", "role": "user"}, {"content": "TASK X", "role": "user"}], "model": "m", "prompt_cache_key": "key-1", "reasoning_effort": "low", "stream": true, "stream_options": {"include_usage": true}}`.
  - `tests/foundation/test_ids.py` already pins exact `fact_id` (3 of 4), `relation_id` (2 of 3), `conflict_id` (1 of 3), `group_id` (1),
    `pair_id` (1 of 2). Missing against `ids.json`, values recomputed today and equal to the recording: `fact_id("rfp","p2.3") == "f_ee1f036cfc"`,
    `fact_id("add1","p1.2") == "f_19c4d90848"`, `relation_id(("add1","p1.2"),"REMOVES",("rfp","p2.3")) == "r_8f015c9782"`,
    `conflict_id(["f_ee1f036cfc","f_19c4d90848"],"disagrees") == "d:52c7d706f6"`,
    `group_id("doc","list",["f_35186f19c2","f_ee1f036cfc"]) == "g_51a1095fad"`, `group_id("doc","list",["f_3505769ce1","f_35186f19c2"]) == "g_aa838e525d"`,
    `pair_id("f_ee1f036cfc","f_19c4d90848","depends") == "p_7770c2905e"`. (The "later group wins" in `produce_ids` is test-side logic, not code.)
  - `tests/fixtures/golden/load.py`: `new_runs_copy(dest)` converts `runs/` from the old layout (`<doc>/<run>`, `source_call`, `line` on
    units, `_bids/durham/{groups,pairs}.json`) into `_bids/durham` + `_docs/<doc>/<result>` on every call. Readers of `new_runs_copy`:
    `tests/structure/test_structure.py:234`, `tests/chat/test_search_ranking.py:21`, `tests/outline/stepkit.py:27`, `tests/api/test_api_values.py:22`,
    `tests/api/test_api_conflict_choice.py:29`, `tests/golden/test_old_matches.py:144`, `scripts/golden_store.py:38` (the chat eval's store,
    `evals/chat/durham.yaml` via `--store runs-golden`), `scripts/capture_mock_data.py:90`, `web/e2e/server.py:65` (**uncommitted edits by
    another session**), `.claude/skills/ayar/tickets/lib.sh:21`. `tests/eval/test_score.py:40` reads the old-layout run folder directly
    (`runs/RFP24_..._Addendum_1/run_2026_11_24_2ceda9/facts.json`, with `source_call`). `tests/fixtures/golden/runs/_bids/durham/{facts,conflicts,report}.json`
    (912 KB) are read only by `test_durham_copy_is_the_stored_bid`. The converted tree (measured): 1.8 MB, 25 files.
  - Time: `test_tagging_matches` 23.9 s of which reading the Ulster PDF is 14.2 s and the Oracle PDF 5.5 s (measured); the other golden
    tests about 1 s together.
- **Decision check**: DECISIONS 12.14 ("Stored runs and golden fixtures were the baseline" of the rewrite), 15.10 (the Durham copy in the
  golden fixtures loads without shims), 15.12 (harness names), 9.x notes at `:549` and `:555` (the golden chat turn's replacement pairs:
  history), 2.18/R14 (byte-identical prompt snapshots: the prompt snapshot, not the golden recording, is the refactor test).
  `docs/CHAT.md:75` says the golden turn pins the system prompt and tool lists. Memory: the app is the reference for the Java port with
  "parity via recorded answers": that is why the owner must confirm the port does not read `tests/fixtures/golden/*.json(.gz)`.
- **What can be done today regardless** (steps 2, 3, 4 and the `test_prompt_bytes` rewrite): they remove every dependency on the
  recordings except the golden test itself, and change no app behaviour.
- **Change**:
  1. **(If confirmed) A reading snapshot from today's code, marked `slow`.** New `tests/reading_snapshot/` (a package like
     `tests/prompt_snapshot/`: `__init__.py`, `build.py`, `update.py`) and `tests/test_reading_snapshot.py`; fixture
     `tests/fixtures/reading/tagging.json.gz`. `build.py` holds today's `produce_tagging` (`test_old_matches.py:155-173`: the two PDF names,
     `_tag_files`, the `norm` it needs) with nothing converted: pictures and `ref` stay in the snapshot. `update.py` writes the file with
     `gzip.GzipFile(..., mtime=0)` and `json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True) + "\n"` (today's `load.write`), and
     ends with `assert not {"openai", "anthropic", "langchain_openai"} & set(sys.modules)` (the read layer sits below `llm`; this proves
     nothing loaded a client). The test:
     ```python
     pytestmark = pytest.mark.slow  # reads two real PDFs (about 20 s)

     def test_the_readers_give_what_they_gave():
         assert build() == stored(), "a reader changed; if that is meant, run tests/reading_snapshot/update.py and read the diff"
     ```
     Register the marker in `pyproject.toml` `[tool.pytest.ini_options]`: `markers = ["slow: reads real PDFs; skip with -m 'not slow'"]`.
     The default run still runs it (accuracy over speed); `-m "not slow"` is for quick loops.
     Capture: `OPENAI_API_KEY= ANTHROPIC_API_KEY= uv run --offline python tests/reading_snapshot/update.py`.
  2. **(Today) The wire body pinned in `test_llm.py`.** New test beside `test_the_client_streams_text_and_reads_usage_and_truncation`:
     ```python
     async def test_the_extraction_client_sends_exactly_this_body() -> None:
         seen: dict[str, object] = {}
         client = OpenAIClient(model="m", api_key="not-a-key")
         client.client = _fake_sdk([], seen)  # type: ignore[assignment]
         await client.complete(Request("SYSTEM", "DOCUMENT", "TASK X", "low", 123, "key-1"), lambda _t: None)
         assert seen == {"model": "m", "messages": [{"role": "system", "content": "SYSTEM"}, {"role": "user", "content": "DOCUMENT"},
                                                     {"role": "user", "content": "TASK X"}],
                         "max_completion_tokens": 123, "prompt_cache_key": "key-1", "reasoning_effort": "low", "stream": True,
                         "stream_options": {"include_usage": True}}
     ```
     And replace the recording in `test_choice_sends_the_request_the_old_judge_sent_and_reads_the_answer` (`:425-428`) by the literal shape
     (the instruction text is pinned by the assembled snapshot entry `plan/FEEDBACK_INSTRUCTIONS`):
     ```python
     assert rec.requests == [{"input": inputs, "questions": {"q": {"type": "Choice", "instructions": P.FEEDBACK_INSTRUCTIONS,
                                                                   "choices": sorted(P.FEEDBACK_CHOICES)}}}]
     ```
     Rename the test to `test_choice_sends_the_inputs_and_one_choice_question_and_reads_the_answer`; delete `_golden` (`:45-55`); docstring
     line 1-2: "The wire body of the extraction client is pinned here (`test_the_extraction_client_sends_exactly_this_body`)."
     Failing-first: add `"temperature": 0` to the body in `llm/openai_client.py` on a scratch checkout: red.
  3. **(Today) Exact id pins in `tests/foundation/test_ids.py`**: add the seven values listed under Verified to the existing tests
     (`test_fact_id_holds_only_the_document_and_the_unit`, `test_relation_id_is_stable`, `test_conflict_id_is_the_set_of_facts_and_a_reason`,
     `test_group_id_is_the_recorded_one`, `test_pair_id_is_the_two_facts_in_any_order_and_the_reason`). Failing-first: change the hash
     length in `domain/ids.py` on a scratch checkout: red.
  4. **(Today) The Durham fixture stored in the current layout, so `load.py` stops converting.** One-off, from the repo root:
     ```bash
     OPENAI_API_KEY= uv run --offline python - <<'EOF'
     import json, shutil, sys, tempfile
     from pathlib import Path
     sys.path.insert(0, "tests/fixtures/golden"); import load
     before = Path(tempfile.mkdtemp()); old = load.new_runs_copy(before)          # what every reader gets today
     shutil.rmtree(load.RUNS); shutil.copytree(old, load.RUNS)                   # store exactly that
     EOF
     ```
     Then `load.new_runs_copy` becomes a copy (keep its name and signature: `server.py`, `lib.sh`, `golden_store.py`, `capture_mock_data.py`
     and the six tests call it unchanged):
     ```python
     def new_runs_copy(dest: str | Path) -> Path:
         """The Durham bid and its three results, stored in the current layout (`store/layout.py`), copied to `dest/runs`; returns the
         runs root. `build/` is not stored: it is rebuilt from the results."""
         root = Path(dest) / "runs"
         shutil.copytree(RUNS, root)
         return root
     ```
     Delete `_read_json`, `_write`, `_convert_result` and the module docstring's conversion paragraph. Proof that nothing changed for the
     readers: before committing, run the converter once more into a second temp folder from `git stash`-ed `load.py` (or from `git show
     HEAD:tests/fixtures/golden/load.py` saved in the scratchpad) and compare both trees file by file (`json.load` equality for `.json`,
     bytes for the rest); expect equal. The stored data keeps `version: converted/<playbook>` in `_docs/index.json` and each `meta.json`
     (Ayar G9 relies on it). `tests/eval/test_score.py:40`: read
     `fixtures/golden/runs/_docs/RFP24_0031_for_Oracle_ERP_Implementation_Partner_-_Addendum_1/run_2026_11_24_2ceda9/facts.json`; the
     facts now have `origin`, so the `source_call` rename half of the test goes: rename it
     `test_the_stored_durham_run_scores_0_971_by_source_id` and keep `assert (gold, recall, recall_same_code, units_used) == (238, 0.971, 0.866, 415)`.
     `test_durham_copy_is_the_stored_bid` (golden) reads `runs/_bids/durham/facts.json`, which the new layout drops: delete it in the same
     commit (it only re-checks what `test_bid_build_matches` already checks). Text updates: `.claude/skills/ayar/SKILL.md:193` (G9) "is converted from an older
     layout" -> "was converted once from an older layout and is stored in the current one"; `.claude/skills/ayar/tickets/README.md:23`
     "always converts" -> "always copies"; `.claude/skills/ayar/tickets/lib.sh:6` comment likewise (its line 21 call is unchanged).
     `.gitignore:50` comment "rewrite golden fixtures" -> "the Durham test bid and the reading snapshot".
     Size: the fixture drops from about 2.9 MB (old runs + `_bids/durham/{facts,conflicts,report}.json`) to 1.8 MB.
  5. **(Today) `tests/extract/test_prompt_bytes.py` rewritten into `test_pipeline.py`.** Append to
     `test_the_round_is_label_times_votes_then_state_then_check_and_xref`:
     ```python
     assert len({(r.system, r.document, r.cache_key) for r in client.requests}) == 1  # one cached prefix for the whole round
     assert client.requests[0].cache_key.startswith("fx-")
     assert {r.task.split("\n", 1)[0] for r in client.requests} == {"TASK LABEL", "TASK STATE", "TASK CHECK", "TASK XREF"}
     ```
     Delete `tests/extract/test_prompt_bytes.py`.
  6. **(If confirmed, recommended) Fresh behaviour snapshots instead of plain deletion.** The recordings also pin whole outputs that no
     unit test pins: the Durham build (facts, conflicts, report), the ledger replay after ten scripted operations, one scripted
     extraction, one scripted plan-mode chat turn. Plain option: delete them with the rest (the unit tests cover the rules one by one).
     Heavier option (my default): move `produce_bid_build`, `produce_replay`, `produce_extract`, `produce_chat_turn` and their helpers
     (`norm`, `frozen_ids`, `scripted_client`, `Recorder`, `StubJudge`, `RecordingCompletion`, `chat_calls`, `durham_bid`) as they are into
     `tests/reading_snapshot/` renamed `tests/behaviour_snapshot/` (one package for both), store today's output in
     `tests/fixtures/behaviour/{tagging,bid_build,replay,extract,chat_turn}.json.gz`, one test per kind, `tagging` marked `slow`. No
     converters: an intended change regenerates (`OPENAI_API_KEY= ANTHROPIC_API_KEY= uv run --offline python tests/behaviour_snapshot/update.py`)
     and the diff is read, as for prompts. What it adds: a whole-output net on a real bid at about 1 s, and a current recording the Java
     port can compare against (it cannot run Python converters).
  7. **(If confirmed) Delete**: `tests/golden/test_old_matches.py`, `tests/golden/capture.py` (the folder goes),
     `tests/fixtures/golden/{bid_build.json.gz,chat_turn.json.gz,extract.json,ids.json,prompts.json.gz,replay.json.gz,tagging.json.gz}`,
     `load.py`'s `path`, `read`, `write`, `GOLDEN` if unused, its docstring's capture paragraph. Docs: `docs/CHAT.md:75` (point at the
     prompt snapshot `tests/fixtures/prompts/tools/plan-tool-specs.txt` and, with step 6, the chat-turn snapshot); DECISIONS new 15.13:
     "**The recordings of the pre-rewrite code are retired (2026-12-xx).** Replaced by: the reading snapshot (`slow`), the wire body in
     `test_llm.py`, exact ids in `test_ids.py`, the Durham bid stored in the current layout[, behaviour snapshots of the build, replay,
     extraction and a chat turn]. Why: 51 converters of intended changes made each change cost a converter, and the recording described
     the old code. The Java port compares against [the behaviour snapshots / not these files] (owner, date)." Amend 12.14 with
     "*the golden recordings were retired, 15.13*".
- **Tests**: listed per step with their failing-first checks. Rename suggestion for later (not today, it touches `server.py`):
  `tests/fixtures/golden/` -> `tests/fixtures/durham/`.
- **Regenerate**: steps 1 and 6 as given; no prompt snapshot or openapi change; Ayar: G9 is text, not a `path:line` citation (no
  citation into `load.py` exists).
- **Done means**: `OPENAI_API_KEY= uv run pytest -q` all pass; `OPENAI_API_KEY= uv run pytest -q -m "not slow"` all pass and skips one
  (or one per slow kind); `OPENAI_API_KEY= uv run python scripts/golden_store.py <scratch>/runs-golden` then
  `OPENAI_API_KEY= uv run fact-extractor eval chat evals/chat/durham.yaml --store <scratch>/runs-golden --list` lists every case as before
  (no model call: `--list`); `.claude/skills/ayar/tickets/lib.sh` still sources (run whatever entry it documents with `OPENAI_API_KEY=`).
  `grep -rn "test_old_matches\|fixtures/golden/.*\.json\.gz\|_golden(" tests scripts docs .claude` finds nothing after step 7.
- **Touches**: today: `tests/foundation/{test_llm,test_ids}.py`, `tests/fixtures/golden/load.py`, `tests/fixtures/golden/runs/**`,
  `tests/eval/test_score.py`, `tests/golden/test_old_matches.py` (only `test_durham_copy_is_the_stored_bid` deleted), `tests/extract/{test_pipeline,test_prompt_bytes}.py`,
  `.claude/skills/ayar/{SKILL.md,tickets/README.md,tickets/lib.sh}`, `.gitignore`. If confirmed: `tests/golden/**`, `tests/fixtures/golden/*.json*`,
  new `tests/behaviour_snapshot/**`, `tests/test_behaviour_snapshot.py`, `tests/fixtures/behaviour/**`, `pyproject.toml`, `docs/CHAT.md`, `docs/DECISIONS.md`.
  **Must not touch**: `web/e2e/server.py` (its call to `load.new_runs_copy` keeps working), `scripts/golden_store.py`, `scripts/capture_mock_data.py`.
- **Order and collisions**: steps 2-5 any time after H (H6 also edits `test_api_conflict_choice.py`, which reads the Durham copy: no
  conflict). Step 4 before H9 or after: `test_api_values.py` keeps calling `new_runs_copy`. Item 33 deletes the split/json snapshot rows; the
  golden `prompts` recording has no trial entries: no interaction. Items 11-13 change tool descriptions: until step 7 lands, each such
  change also needs a converter in the golden test (today's cost); after step 6, a regenerate. Item 41 adds tests to `test_llm.py`: append-only merges.
- **Behaviour change**: none in the app. Test-run: `-m "not slow"` becomes available.
- **Open questions for the owner**: (1) Does the Java port read `tests/fixtures/golden/*.json(.gz)` for parity? Default: assume yes until
  told; do steps 2-5 now, step 1/6/7 after the answer. (2) Plain deletion or fresh behaviour snapshots (step 6)? Default: fresh snapshots.

---

### Item 25: Facts are untyped dicts after creation: first step   (size S for the step, L for the whole · risk low)

- **Problem**: a fact is a `FactRecord` only inside `extract/facts.py`; from `to_json()` on it is `dict[str, Json]` read through
  `text(f, "x")`, `strs(f, "x")` and subscripts. Nobody can see in one place which fields a stored fact has, which are always there, and
  which only sometimes (`key/value/key_votes/playbook` only when keyed, `mentions`, `uses` only when non-empty).
- **Verified**: `extract/facts.py:71-133` (`FactRecord`, `to_json`). Size of the rest (grep, a lower bound: only variables named `f`,
  `fact`, `g`, `old`, `new`, `x`): **389 helper calls on a fact** (`text/strs/items/recs/sub/number/flag`) by package: outline 116, bid 111,
  ledger 95, chat 79, summaries 47, eval 27, matrix 13, api 10, domain 7; plus **181** `f["x"]`/`f.get("x")`. Over all records (not only
  facts): `text(` 1,349 calls in 125 files, `strs(` 219, `recs(` 209, `as_list(` 105, `items(` 95, `rec_list(` 91, `sub(` 70, `number(` 60;
  165 imports of `domain.records`; 1,524 mentions of `Rec`. Stored facts read at `bid/stored.py:22` (a result's facts),
  `ledger/service.py:81` (the bid's built facts). The committed fixture facts (481, old code) carry `level` and `source_call`, which
  today's `to_json` does not write.
- **Decision check**: none on typing stored records (grep DECISIONS for FactRecord/TypedDict/untyped: nothing). 15.3 (no new dependency
  without need: pydantic is core, but `domain/` imports no third-party package today), 15.11 (strict mypy, no `Any`).
- **Why not a typed boundary today**: a `TypedDict` is not assignable to `dict[str, Json]` or `Mapping[str, Json]` under mypy, so a typed
  `to_json()` or typed load makes every caller that passes the fact to `text()`/`rec_list` fail strict mypy; a pydantic model at a load
  boundary changes behaviour on a damaged file (it raises), which is item 16's question. So the safe first step is the written schema and
  a test, with no runtime use.
- **Change (phase 1, today)**:
  1. New `src/fact_extractor/domain/stored_fact.py` (stdlib only):
     ```python
     """What a document's `facts.json` holds for one fact, as `extract/facts.py` writes it (FactRecord.to_json). Documentation the tests
     enforce (tests/foundation/test_stored_fact.py); nothing reads facts through it yet."""

     from __future__ import annotations
     from typing import NotRequired, TypedDict

     class Citation(TypedDict):
         doc_id: str; id: str; page: int; page_label: str; section: str; text: str
         bbox: list[float] | None
         speaker: NotRequired[str]
         side: NotRequired[str]

     class ExtractedFact(TypedDict):
         fact_id: str; deal_id: str; doc_id: str; run_id: str; category: str; also: str | None; text: str
         text_from: str  # "model" or "rfp"
         source_text: str; citations: list[Citation]; unresolved_ids: list[str]; flags: list[str]; note: str; status: str
         votes: list[str]; agreement: str
         origin: str  # LABEL; CHECK, XREF or CHECK,XREF for a contradiction
         problems: list[str]; conflicts: list[str]; group_id: str; group_kind: str; group_title: str
         key: NotRequired[str]; value: NotRequired[str]; key_votes: NotRequired[list[str]]; playbook: NotRequired[str]  # a coded unit
         mentions: NotRequired[list[str]]  # only when there are some
         uses: NotRequired[list[Citation]]  # only when there are some
     ```
     (one field per line in the real file; the semicolons are for the plan only). Fields written only by older readings that still load
     (DECISIONS 15.10: `level`, `source_call`) are listed in a second TypedDict `OlderExtractedFact(ExtractedFact, total=False)` with a
     comment, so the fixture test can accept them without loosening today's shape.
  2. Test `tests/foundation/test_stored_fact.py`:
     - `test_every_fact_an_extraction_writes_has_exactly_the_written_fields`: run `extract.pipeline.extract` on the `doc` fixture
       (`tests/conftest.py`) with a `ScriptedClient` that labels a few units, with keys, mentions and a CHECK contradiction (copy the
       handler shape of `tests/extract/kit.py::scripted`; do not import `kit` from `tests/foundation`). For each fact: `ExtractedFact.__required_keys__ <= set(f) <= ExtractedFact.__required_keys__ | ExtractedFact.__optional_keys__`,
       and `pydantic.TypeAdapter(ExtractedFact).validate_python(f, strict=True)` passes (types).
     - `test_the_stored_fixture_facts_have_the_written_fields_or_older_ones`: the same over every `facts.json` under
       `load.new_runs_copy(tmp_path)/_docs/` (Durham) and under Harbor (`harbor.install(tmp_path)`), against `OlderExtractedFact`.
     - Failing-first: add a field to `FactRecord.to_json()` (`out["x"] = 1`): the first test fails naming `x`.
- **Later phases (not today)**: P2: typed read at `bid/stored.py:22` once item 16 settles what a damaged stored file does (raise a named
  error, not "Expecting value..."). P3: `BuiltFact` for `bid/build` output and the ledger's state facts (they add `doc_no`, `level`,
  `relations`, `replaced_by`, `stale`, `deleted`, `value_now`, `corrections`...), with the same kind of test on Durham and Harbor builds.
  P4: package by package, replace helper calls on facts by a typed accessor layer (bid 111, ledger 95, outline 116, chat 79, ...), one
  package per commit, behaviour frozen, the scripted suites as the net. P5: `api/wire.py` `FactView` built from the schema (item 14's
  undeclared extras). Estimate for P2-P5: several weeks; P4 is the bulk.
- **Touches**: `src/fact_extractor/domain/stored_fact.py` (new), `tests/foundation/test_stored_fact.py` (new). Must not touch: `extract/facts.py`.
- **Order and collisions**: after item 38 step 4 (the fixture facts then read without conversion: the Durham facts keep `level` and
  gain `origin`; the test's "older" shape covers `level`). Item 14 (FactView extras) is the natural consumer later. Item 36 deletes
  `models.Anchor.citation()`: `Citation` here is independent.
- **Behaviour change**: none.
- **Open questions for the owner**: is a written fact schema in `domain/` wanted now, ahead of the typed migration? Default: yes, it is
  the document the Java port needs anyway.

---

### File map

| file | items |
|---|---|
| `tests/conftest.py` | H1 |
| `tests/test_cli.py` | H1, H5 |
| `tests/test_api.py` -> `tests/api/test_facade.py` | H2, H7 |
| `tests/architecture/source.py`, `test_function_shape.py`, `test_layers.py` | H3, H4 |
| `tests/apikit.py` | H6 |
| `tests/api/test_api_conflict_choice.py`, `tests/api/test_api_conflict_run.py` | H6 |
| `tests/kit.py`, `homekit.py`, `briefkit.py`, `apikit_facts.py`, `tests/bid/bidkit.py` (moves) | H7 |
| `tests/matrixkit.py` (new), `tests/bid/test_matrix.py` -> `tests/matrix/test_matrix.py`, `tests/chat/test_chat_matrix.py`, `tests/eval/test_chat_eval_matrix.py` | H7 |
| `tests/teamkit.py` (new), `tests/ledger/test_team_corrections.py`, `tests/chat/test_chat_values.py` | H7, H9 |
| `tests/api/test_api_team_corrections.py` | H7, H9 |
| `tests/summaries/test_widget_table.py` -> `test_table.py` | H7 |
| `tests/test_e2e_server.py`, `tests/bid/test_harbor_build.py` (new) | H7 |
| `tests/ledger_kit.py`, `tests/chatkit.py`, 29 importers of `make_ledger` | H8 |
| `tests/api/test_api_values.py` | H9 |
| `tests/prompt_snapshot/build.py` | 37, 33 |
| `tests/test_prompt_snapshot.py` | 37 |
| `tests/fixtures/prompts/**` | 37, 33 |
| `docs/DECISIONS.md` | 37 (15.8), 33 (8.9, 8.10), 38 (15.13, 12.14) |
| `src/fact_extractor/extract/{config,label,pipeline,calls,__init__}.py`, `extract/label_json.py`, `extract/prompts/*` | 33 |
| `src/fact_extractor/bid/{process,plan}.py`, `src/fact_extractor/cli.py`, `scripts/rebuild_bid.py` | 33 |
| `tests/extract/{test_split,test_json_output}.py` (deleted), `tests/bid/test_process.py`, `tests/foundation/test_prompt_records.py` | 33 |
| `tests/extract/test_pipeline.py` | 33, 38 |
| `tests/foundation/test_llm.py` | 33, 38 |
| `README.md`, `TODO.md`, `docs/AGENTS.md`, `docs/{split-layers,structured-output}.md` -> `docs/archive/` | 33 |
| `.claude/skills/ayar/{SKILL,TICKETS,EXPECTED}.md` | 33 (citations), 38 (G9 text) |
| `.claude/skills/ayar/tickets/{README.md,lib.sh}` | 38 |
| `tests/foundation/test_ids.py`, `tests/fixtures/golden/load.py`, `tests/fixtures/golden/runs/**`, `tests/eval/test_score.py`, `tests/extract/test_prompt_bytes.py`, `.gitignore` | 38 |
| `tests/golden/**`, `tests/fixtures/golden/*.json*`, `tests/behaviour_snapshot/**`, `tests/test_behaviour_snapshot.py`, `tests/fixtures/behaviour/**`, `pyproject.toml`, `docs/CHAT.md` | 38 (if confirmed) |
| `src/fact_extractor/domain/stored_fact.py`, `tests/foundation/test_stored_fact.py` | 25 |

### Suggested commits

1. `tests: no test sees the developer's FACT_EXTRACTOR_* or provider keys` (H1)
2. `tests: drop the import check test_api.py repeated from the harness contract` (H2)
3. `tests: the conflict-choice test waits for the answered conflict's run, not the first conflict's` (H6)
4. `tests: drop the check that removed CLI commands stay removed` (H5)
5. `tests: architecture rules scan each file once and report every breach of a rule in one test` (H3 + H4)
6. `tests: kits live with the folder that uses them; matrix and team kits replace sys.path imports of test modules` (H7)
7. `tests: one make_ledger` (H8)
8. `tests: API tests check the route; the team-correction and value rules are tested once in the ledger` (H9)
9. `Prompt snapshot: a text sent exactly as its markdown file holds is not stored twice` (37)
10. `Remove the split-layers trial (DECISIONS 8.9)` (33, commit 1; after approval)
11. `Remove the JSON-output trial (DECISIONS 8.10); Request.schema stays for the harness, now tested` (33, commit 2)
12. `tests: the extraction wire body, the judge's request and every recorded ID pinned without the golden recording` (38 steps 2, 3)
13. `tests: the Durham fixture is stored in the current layout; load.py copies it` (38 step 4)
14. `tests: the one-prefix check of a round moves into test_pipeline` (38 step 5)
15. `tests: retire the pre-rewrite recordings; reading and behaviour snapshots from today's code` (38 steps 1, 6, 7; after confirmation)
16. `domain: the stored fact's fields, written down and checked against every extraction and fixture` (25 phase 1)
