Archived 2026-12-10: the open items are in docs/todo.md.

# To-do: the code review of 2026-12-02

From [review-2026-12-02.md](review-2026-12-02.md): ten Fable reviewers read the working tree slice by slice, including its
uncommitted edits. This list turns their findings into work. [TODO.md](todo-2026-11-30.md) still holds the open items from the
2026-11-30 review; the one that overlaps is D1 below.

**Status, 2026-12-02 (evening).** Every item that needed no decision from you is applied in the working tree (not committed).
Ticked items are done; "Partly done" notes say what is left. Checked with `OPENAI_API_KEY= uv run pytest -q` (2394 passed),
vitest (174), tsc, the build, and the whole Playwright suite. Not done: Phase 0 decisions and everything they gate, B9,
B11, B16, the remaining P2/P3/P6/P7 items, T1, T9, T11, T13, E1, E6, W2 and W8.

**How to read an item**

- **Source.** `[verified]` means it was re-checked against the code after the review. `[reviewer]` means one reviewer found it and
  nobody has re-checked it yet, so confirm it before fixing.
- **Line numbers** are as of 2026-12-02 and will drift. Search for the symbol named next to the line.
- **Done means** is the check that closes the item. For every item, `OPENAI_API_KEY= uv run pytest -q` passes. Web items also pass
  `npm --prefix web run build`, vitest, and the CLAUDE.md Playwright rules: new tests with `--repeat-each=3`, the whole suite
  once, and a break in the app that turns each new test red.
- **Every change deletes what it made obsolete**: helpers, fields, tests and doc lines.
- **No model calls.** Run everything with `OPENAI_API_KEY=`.

**Order**

1. Phase 0: your decisions. They gate other items.
2. Phase 1: bugs.
3. Phase 2: deletions. Do these before Phase 3, because they shrink what Phase 3 has to merge.
4. Phases 3 to 5: design, tests and web, in any order.
5. Phase 6: DECISIONS.md, after `prompts-into-markdown` is merged or rebased (see D2).
6. Phase 7: docs and repo hygiene, at any time.

---

## Phase 0: decisions only you can make

- [ ] **D1. Remove the split-layers and JSON-output trials?**
  - DECISIONS 8.12–8.13, `docs/split-layers.md` and `docs/structured-output.md` all say "not adopted".
  - The API never sets either mode; only the CLI, `bid/process.py`, `scripts/rebuild_bid.py` and tests do.
  - The code is about 650 lines (source plus `tests/extract/test_split.py` and `tests/extract/test_json_output.py`).
  - This is the same question as TODO.md line 36. Answer it once and tick both.
  - Gates: P2.1, P2.2, P3.1, and parts of P6.
- [ ] **D2. Merge order for `prompts-into-markdown`.**
  - The branch has 7 commits; its worktree is `~/workspace/fact-extractor-prompts`.
  - It conflicts with the uncommitted edits on main in `chat/prompt.py` and `chat/tooltext.py`.
  - It re-pins about 70 DECISIONS line citations against its own tree.
  - Options:
    - (a) Commit main's work, rebase the branch, merge.
    - (b) Merge the branch first and replay main's edits on top.
  - Either way, do P6.2 (cite symbols, not lines) right after, or as part of the rebase.
- [ ] **D3. Retire RELATE BREAKS once RULES is measured (E30)?**
  - RULES (DECISIONS 7.33) covers most of what BREAKS does.
  - BREAKS still uniquely covers two cases: a unit with no fact, and a buyer document breaking an earlier buyer rule
    (`tests/bid/test_ladder.py:180-185`).
  - Until you decide, do P3.2 so the two paths at least share code.
- [ ] **D4. Should `summarise` and `chart` run while the chat is exploring, before a plan is approved?**
  - Today they count as read tools, because `Tool.changes` is empty (`chat/tools.py:116`, `chat/guards.py:53`).
  - `summarise` costs a model call.
  - Decide, then do P3.10: add an explicit flag, or record the choice in DECISIONS.
- [ ] **D5. Should the chat stay open when you navigate between pages?**
  - Today nav links drop `?chat=1`, which aborts an answer that is still streaming. Gates W2.
- [ ] **D6. Is `web/mock` and `scripts/capture_mock_data.py` still a design reference?**
  - It captures nothing for the matrix, pictures, charts or write-ups.
  - If it is not, delete both. If it is, extend it (P7.12).
- [ ] **D7. Keep the `FACT_EXTRACTOR_PLANNING` refusal shim, or set a removal date?**
  - Where: `settings.py:94-100` (`_planning`), DECISIONS 16.4 and 17.3, and the `test_chat_plan.py:75-78` test.
- [ ] **D8. Wire `FACT_EXTRACTOR_PARALLEL` up, or delete it?** Gates P2.3.
- [ ] **D9. Keep `tests/test_ayar_citations.py` pinning `path:line`, or cite by symbol and text?**
  - It went red 4 times during the review, from line shifts alone. Gates T9.
- [ ] **D10. Keep the facts-API filter parameters as a curl surface?**
  - The parameters: `statuses, page_from, page_to, split_only, edited, include_deleted, levels`. No page sends them.
  - Gates P2.8.
- [ ] **D11. Durham in `runs/` against `runs-live/`** (TODO.md line 37). Also decide where `caldera-2` lives (B11).

---

## Phase 1: bugs

Write a failing test first for each, then fix it.

### Backend

- [x] **B1. A "breaks a rule" conflict cannot be rejected.** `[verified]`
  - Where: `src/fact_extractor/bid/ladder.py:243` (`_breaks`) against `_reached`.
  - Cause: the rejected check uses `relation_id(..., "BREAKS", ...)`, but `_reached` records the relation on the facts with
    `said.kind == "DISAGREES"`. `Ledger.reject_relation` (`ledger/service.py:216`) accepts only an ID it finds on a fact, so the
    BREAKS ID can never be rejected.
  - Fix: use one ID for both the check and the record.
  - Test: rewrite `tests/bid/test_ladder.py:186` to reject the relation ID it reads from the built fact, not one built by hand,
    then assert the conflict is gone after a rebuild.
  - Done means: the new test is red before the fix and green after.
- [ ] **B2. A breach found by RULES ignores rejections and records no relation.** `[reviewer]` **Partly done 2026-12-02:** rejections are honoured; recording a relation for a RULES-only breach waits on you.
  - Where: `bid/breaches.py:120-141` and `bid/build.py:134-138` (`_apply_answers` is not passed `rejected`).
  - Fix: pass the rejected set into `breaches.conflicts`. Record the same relation on both facts that the RELATE path records.
    Use one principle for "the user says this is no breach", together with B1 and P3.2.
  - Test: a RULES breach that has been rejected does not come back after a rebuild, and the relation shows on both facts.
- [x] **B3. `fact_numbers` walks the whole range the model wrote.** `[verified]`
  - Where: `summaries/parse.py:27-29`.
  - Cause: `fact_numbers("1-30000000", 5)` takes 3 s, and a longer number hangs. It runs synchronously in `SummaryService.build`,
    on the event loop.
  - Fix: clamp `lo` and `hi` to `1..count` before calling `range`.
  - Test: `fact_numbers("1-99999999999", 5) == [1,2,3,4,5]` and finishes in under 50 ms.
- [x] **B4. A model call that times out leaves no log entry.** `[verified]`
  - Where: `llm/calllog.py:64` (`Logged.complete`).
  - Cause: it catches only `CallFailed` and `RateLimited`. `asyncio.wait_for` (`extract/calls.py:211,237`) cancels the call with
    `CancelledError`.
  - Fix: record the call in `except BaseException` or `finally` (error `"timeout"` or `"cancelled"`), then re-raise.
  - Test: `call_with_retry` over a slow scripted client with a 0.05 s timeout gives one log entry with an error.
- [x] **B5. The picture reader blocks the event loop, and one bad picture fails the whole read.** `[verified]`
  - Where: `extract/pictures.py:185-202` (`PictureReader._one`). `picture_image` is called directly.
  - Fix: `await asyncio.to_thread(picture_image, ...)`, the way `api/exhibits.py:72` does it. Wrap it in a `try` that adds 1 to
    `report.unreadable` and returns `None`.
  - Test: when `picture_image` raises, the document still reads, with `unreadable == 1`.
- [x] **B6. A fact you add takes its `doc_id` from the first document in the bid.** `[reviewer]`
  - Where: `ledger/replay.py:78` (the template is set at `:147`).
  - Fix: take `doc_id`, `run_id` and `deal_id` from the first citation, the way `:83-84` already does for `doc_no` and `level`.
    Fall back to the bid.
  - Test: a fact citing `d2:p1.2` has `doc_id == "ADD1"`, and the CSV document column says so (`ledger/listing.py:244`).
- [x] **B7. The summary figure check looks in two different places.** `[reviewer]`
  - Where: `summaries/check.py:18` (`passes`: `text` + `source_text`) against `:38` (`unverified`: `text` + citation texts). A
    third copy is at `chat/charts.py:52`.
  - Fix: one `sources_of(fact)` that covers text, source_text and citation texts, used by all three.
  - Test: a user fact whose figure appears only in its citation passes the check.
- [x] **B8. The CLI's stored-result lookup hard-codes `"rfp@1"`.** `[reviewer]`
  - Where: `cli.py:149`. Use `load_playbook("rfp").key`.
  - Test: with a playbook key set to `rfp@2`, `extract FILE` finds the stored result.
- [ ] **B9. Only extraction and Decisions retry.** `[reviewer]`
  - Where: `llm/retry.py:1` says it is the policy for every call. The chat, completion (summaries and the three matrix steps),
    picture and embed clients have `max_retries=0` and no retry. Only `extract/calls.py:215,237` and `llm/decisions.py:115` call
    `call_with_retry`.
  - Fix: retry inside the completion and picture clients, or in the shared SDK module (P3.3). Then fix the docstrings
    (`retry.py:1`, `llm/__init__.py:3`).
  - Test: a scripted 429, then success, on a completion call gives one result and two log entries.
- [x] **B10. A wrong document in the matrix reference scores 0 silently.** `[reviewer]`
  - Where: `eval/matrix_score.py:208` (`documents_of`). Raise when a `documents` key does not resolve.
  - Test: scoring against the wrong bid raises a `ValueError` that names the missing document.
- [ ] **B11. The documented matrix score command fails.** `[reviewer]`
  - Bid `caldera-2` is not in `runs/_bids` (only `caldera` and `durham` are).
  - Fix: rename the references, or restore the bid and note where it lives. The references are in
    `evals/matrix/build_caldera.py:16`, `evals/chat/caldera-matrix.yaml:16` and `docs/compliance-matrix-todo.md:5`.
  - Also: `docs/compliance-matrix-todo.md:24` points at `fact-extractor-rewrite/runs`, which no longer exists.
- [x] **B12. `_LEAKED_LABEL` only knows the RFP codes.** `[reviewer]`
  - Where: `extract/state.py:18` (`^[BCGXDSERQ]...`).
  - Fix: build the pattern from `pb.codes`, and pass the playbook into `parse_statements`.
  - Test: a deal-notes statement `"BUDGET: £2m approved"` is stripped to `"£2m approved"`.
- [x] **B13. The SEARCH tool description promises a match by meaning even when no embedder is configured.** `[reviewer]`
  - Where: `chat/tooltext.py:8`, `chat/tools_read.py:41-42`.
  - Fix: add the "words only" note whenever `near is None` and no section is named, not only when vectors exist but failed.
  - Test: with `embed_model=""`, the search result carries the note.
- [x] **B14. The Developer page prices every document at `settings.model`.** `[reviewer]`
  - Where: `api/dev.py:18-33,52`.
  - Fix: write the model into `report.json` at read time, and price from it. Fall back to the setting for old reports.
- [x] **B15. `scratch_runs` deletes whatever root it is given.** `[reviewer]`
  - Where: `web/e2e/server.py:46-50,176`.
  - Fix: refuse a root that has no marker file or is not under `web/e2e/`.
  - Test: `--root runs` exits with an error, and nothing is deleted.
- [ ] **B16. A write-up can check text against the wrong section** (latent). `[reviewer]`
  - Where: `summaries/writeup.py:255`. The written and planned sections are zipped by position.
  - Fix: refuse when the counts or names differ.
- [x] **B17. A missing uploaded file returns a 500.** `[reviewer]`
  - Where: `api/exhibits.py:69` (`path.stat()`). Answer `NotFound` instead.

### Web

- [x] **W1. Switching tabs closes the assistant.** `[verified]`
  - Where: `web/src/matrix/MatrixPage.tsx:62`, `developer/DeveloperPage.tsx:20`, `overview/OverviewPage.tsx:96`,
    `values/ValuesPage.tsx:29`. Each calls `setParams({...})` with a plain object, which drops `chat=1` (and drops `by` on the
    matrix). The dock unmounts and `useChatStream.ts:15` aborts the stream.
  - Fix: add one `useParam(name)` helper in `web/src/lib` or `web/src/ui` that edits a single key with the functional form, the
    way `ConflictsPage.tsx:26` and `RowsPanel.tsx:89` already do. Use it on every page.
  - Test: an e2e test opens the chat on the Matrix page, switches tabs, and the assistant region is still visible with its
    message.
- [ ] **W2. The chat dock is mounted twice and has two toggles.** `[reviewer]` Needs D5.
  - Where: `shell/BidFrame.tsx:13-19,44`, `facts/FactsPage.tsx:53`, `facts/FilterBar.tsx:44` ("Ask in chat"),
    `shell/Header.tsx:28` ("Assistant"), `shell/BidNav.tsx:42-47`.
  - Fix: one dock, in `BidFrame`. Pass the "About [f_…]" draft through context or the URL. Drop the FilterBar button. If D5 says
    the chat persists, carry `chat=1` in the nav links.
  - Test: an e2e test that clicks "Ask about this fact" from the Facts page lands in the one dock.
- [ ] **W3. The matrix comment field writes stale text back.** `[reviewer]` **Partly done 2026-12-02:** the fix is in; its e2e test needs a scripted matrix draft (E1).
  - Where: `matrix/RowsPanel.tsx:27,36`. `useState(r.comment)` is never resynced.
  - Fix: resync when `r.comment` changes, or key `RowAnswer` on it. `intake/Inspector.tsx:33` shows the pattern.
  - Test: change a comment through the API while the page is open, blur the field, and the API keeps the new comment.
- [x] **W4. "Draft the matrix" is enabled with no API key.** `[reviewer]`
  - Where: `matrix/MatrixPage.tsx:18-33`. Check `useStatus().has_key`, like `OverviewPage.tsx:24,29`.
- [x] **W5. Overview and Bids can show "Sept" where a chart shows "Sep".** `[reviewer]`
  - Where: `lib/chartView.ts:36-37,76`, `lib/overviewView.ts:14`, `lib/bidsView.ts:18`.
  - Fix: one `dayText` in `lib/`, used by all three.
  - Test: a vitest for 2026-09-05 gives "5 Sep 2026" everywhere.

---

## Phase 2: delete what no feature uses

Grep each item across src, tests, web, scripts, evals and .claude before deleting, then delete its tests and doc lines too.

- [ ] **P2.1 Split-layers mode** (needs D1). Delete:
  - `Config.layers` (`extract/config.py`)
  - the split branches in `extract/pipeline.py` (`SPLIT_VERSION`; `:117-122,145,150-154,158-161,315-343`)
  - `extract/label.py:40-42,85-103,202-205`
  - `Options.model` and `Job.model` (they exist only to price split layers; `pipeline.py:329`)
  - `--layers`, `--key-votes` and `--mention-votes` (`cli.py:121-123,171-175,184-188,324,372-373`)
  - the pass-throughs in `scripts/rebuild_bid.py:71-72,97-98,115-117`
  - `tests/extract/test_split.py`
  - the DECISIONS 8.12 status: mark it "removed" with the date and keep `docs/split-layers.md` as the measurement record
- [ ] **P2.2 JSON-output mode** (needs D1). Delete:
  - `extract/label_json.py`
  - `Config.json_shape`, `JSON_VERSION`, `--output` and `--json-shape`
  - `CallSpec.schema` and `calls.ends` (`extract/calls.py:32-34,54`)
  - `tests/extract/test_json_output.py`
  - the DECISIONS 8.13 status, as above
  - Then fix the report version (`pipeline.py:297`, `"pipeline": VERSION`, which no longer needs `version_for`).
- [ ] **P2.3 `Config.keys`** (after P2.1).
  - It is never False outside split mode and tests.
  - Remove it from `label_task(keys=)`, `_layers`, `_vote_all` (`pipeline.py:372-374`), `label_schema`, and the `keyed is not
    None` branches (`extract/facts.py:117-123`).
  - Make `FactRecord.keyed` plain fields.
- [ ] **P2.4 `Settings.parallel`** (needs D8). `[verified]`
  - It is parsed at `settings.py:20,30,45,68,103-112` and never read.
  - Either wire it into `extract/config.py:18` (`max_parallel`, hard-coded to 48), or delete the field, the env var, `_parallel`
    and `README.md:60,153`.
- [x] **P2.5 The unused typed model in `domain/`.**
  - Delete `Fact`, `Citation`, `Relation`, `Value`, `LedgerEntry` (`domain/facts.py:16-66,101-110`), `Status`
    (`domain/types.py:17`), and the re-exports in `domain/__init__.py:6`.
  - Delete the `Conflict` fields `text`, `bid_id`, `resolution`, `note` and `acknowledged` (`domain/facts.py:90-92,97-98`).
- [x] **P2.6 Playbook header keys.**
  - Delete `Playbook.sections` (`playbooks/__init__.py:58,222`), the `sections:` line in all 7 `.md` files, and the line in
    `tests/foundation/test_playbooks.py:43`.
  - Delete `relate_to` (`:30,54,193`) and the guards at `bid/process.py:102,122`, which can never be false.
- [x] **P2.7 The unused Overview payload.**
  - Delete `ledger/listing.py:163-192` (`_entries`, `overview`, and `VIEWS` at `:22` if nothing else needs it) and
    `OverviewView.overview/views/has_post_award` (`api/wire.py:156`).
  - Delete the tests `tests/ledger/test_listing.py:252-269` and `tests/api/test_api_summaries.py:189-209`.
  - Regenerate `web/openapi.json` and `web/src/api.gen.ts`.
- [ ] **P2.8 Facts filter parameters** (needs D10).
  - Delete `api/facts.py:39-48`, the matching `listing.Filters` fields (`ledger/listing.py:58-70`), and
    `tests/api/test_api_facts.py:71-84`.
- [x] **P2.9 The old plan parser in the web.**
  - Delete the `plan_steps`/`covers` branches in `web/src/lib/chatBlocks.ts:83-91,104-126` and the test at
    `chatBlocks.test.ts:114-122`.
  - Move `planLines`, `stepItems`, `planMessage` and `PlanStep` into `lib/planView.ts`, so `chatBlocks.ts` only splits blocks.
- [ ] **P2.10 Chat router leftovers** (`[reviewer]`, confidence medium). **Partly done 2026-12-02:** reduced: Route.mode and its log field are gone.
  - Drop `Route.mode` (`chat/plan.py:91-92`).
  - Rename `Route("forced")` to `"new"` and the call purpose `plan_heavy` to `plan_json` (`turn.py:157`, `explore.py:74`).
  - Update `web/src/lib/devView.ts:24`, `.claude/skills/ayar/TICKETS.md:145`, `tests/chatkit.py:97`,
    `tests/eval/test_chat_eval.py:57`, `tests/chat/test_chat_log.py:59` and `tests/chat/test_chat_plan.py:231,234`.
  - Add one line to Ayar's notes: old logs still say `plan_heavy`.
- [x] **P2.11 Plans that never list their changes** (`changes is None`) can no longer happen.
  - Make `changes` a plain `list[Change]`.
  - Drop the `None` returns and checks at `chat/plan.py:57-59,97,127-128`, `chat/ctx.py:20,39`, `chat/guards.py:62`,
    `chat/turn.py:220` and `chat/explore.py:103`.
  - `tools_plan.py:92` becomes `ctx.plan is not None`.
- [ ] **P2.12 Configurations no real run uses.** **Partly done 2026-12-02:** (a) only: Planning.judge is required; Agent.planning stays optional (DECISIONS keeps the plain loop).
  - Make `Agent.planning` and `Planning.judge` required. Drop the `is None` branches at `chat/agent.py:26`,
    `chat/turn.py:132,148-149` and `chat/plan.py:158,167`.
  - Fix the test-only users: `tests/chat/test_turn.py:106`, `tests/ledger/test_consistency.py:23`, `scripts/openapi.py:46` and
    `tests/chat/test_chat_plan.py:463`.
  - Change `Services.planning` to `Planning` (`api/services.py:118`).
- [x] **P2.13 `fill_costs` backfill** (`chat/log.py:153-201`).
  - First check `runs/` and `runs-live*/` for any session log without `cost_usd`.
  - If there are none, delete `fill_costs`, `_price_llm_call`, `_price_decisions`, `cost_added_later`, and the test at
    `tests/chat/test_chat_log.py:120`.
- [ ] **P2.14 Empty speaker fields.**
  - `call_info` emits `email/title/affiliation/organisation/note` as `""` (`bid/intake.py:74-78`).
  - Remove them from `Speaker` (`bid/manifest.py:55-56`), the prompt columns (`extract/speakers.py:28,102`) and
    `web/src/intake/PeopleList.tsx:26`. Alternatively, fill them.
- [x] **P2.15 Dead constants and helpers, in one sweep.** Grep each one, then delete it:
  - `bid/`
    - `bid/build.py:179` `counts()` (or call it from `process._with_held_q`)
    - `bid/conflicts.py:31` `KINDS`
    - `bid/keys.py:37` `OPEN`
    - `bid/ladder.py:34-37` `REASONS`
    - `bid/manifest.py:24` `STATUSES` (or validate with it; Ayar `TICKETS.md:199` cites it)
    - `bid/relate.py:49` `MAX_HEADINGS` (the slice at `:191` is a no-op)
    - `bid/relate.py:371` `"votes"`, and the docstring at `:20`
  - `ledger/`
    - `ledger/entries.py:27` `CHANGE_OPS`
    - `ledger/replay.py:31` `State.live`
    - `CUSTOM_LABEL` in `ledger/service.py:20,419`
    - `options_for`'s verb (`ledger/consistency.py:60`, `service.py:385`)
  - `domain/`, `summaries/`, `playbooks/`
    - `playbooks/__init__.py:22` `EXTRA_DEFINITIONS as DEFINITIONS`
    - `domain/units.py:85` `Document.by_id`
    - `pinned` in `summaries/stored.py:11,15`
    - `summaries/sections.py:84` `FIRST_FIVE`
    - the `"document"` source (`ledger/entries.py:25`)
  - `matrix/`
    - `matrix/model.py:27` `ANSWERS`: use it in `chat/args.py:224`, `api/wire.py:607` and `decide._check`, or delete it
    - `matrix/service.py:116` `self.log`
    - CROSSWALK and PLACE `problems` (`matrix/service.py:255,313`): show them in the view or stop storing them, and reset them on
      `fresh`
  - `llm/`
    - `llm/openai_client.py:46` `base_url`
    - `llm/cost.py:58` `kind=`
  - `eval/`
    - `eval/score.py:32` `Item.same_code`
    - `Item.flags` and `_flags_of` (move what `tests/extract/test_check.py:6` needs)
  - `extract/`
    - `extract/xref.py:607` `call_failed=`
    - `extract/pictures.py:110` `picture_label(u, ...)`
  - Exports to trim
    - `read/__init__.py`: `split_long`, `split_sentences`, `Block`, `Span`
    - `text/__init__.py:8` `unglue`
    - `store/__init__.py:12-18`: `ResultId`, `DOCUMENT_FILES`, `safe_join`, `source_file_name`
- [x] **P2.16 Parameters only tests pass.** Drop each one, and have the tests pass real arguments:
  - `bid/reissue.py:62` `align` (only `test_reissue.py:47`)
  - `bid/plan.py:56` defaults (`votes=3`, `playbook=None`)
  - `bid/group.py:50` `doc_labels=None`
  - `bid/group.py:113` `eligible(min_facts=)`
  - `bid/pairs.py:352` `settle(threshold=, review=)`
  - `extract/pipeline.py:74` `Job.run_id` (keep it if tests need stable IDs)
  - `store/results.py:117` `results()`
  - `store/results.py:158` `rebuild_index()`: expose it as a CLI command or Ayar step, or delete it
  - `bid/manifest.py` `Bid.edit`: use it in `bid/details.py:78`, or delete it
  - `settings.py:51` `Settings.load(dotenv=)`
  - `conflicts.py:29` `ORIGINS` (used only by tests)
- [x] **P2.17 Web dead code.**
  - CSS:
    - `developer/DeveloperPage.module.css:7-11` (`.h .events .event .kind .what`)
    - `shell/Shell.module.css:6` `.unused`
    - `ui/Page.module.css:3,9` `.wide .stack`
    - `overview/SectionCard.module.css:6` `.spacer`
    - `intake/ReviewStep.module.css:17` `.gap`
    - `intake/Inspector.module.css:9` `.busy`
    - `intake/DocumentsStep.module.css:14` `.sampleLink`
  - TypeScript:
    - `lib/devView.ts:122` `callWords`, and its test
    - `api/types.ts:35,46` `ConflictOption`, `MatrixPart`
    - `ChangedWhat` (`useChatStream.ts:29,39`, `lib/chatEvents.ts:32`, `lib/chatStream.ts:31`): pass `e.what` to `changed(...)`
      so only what changed reloads, or delete the type
- [ ] **P2.18 `poc/` leftovers on disk** (untracked).
  - Delete `poc/graphchat/`, `poc/unit_trial/`, `poc/precision.grades.json` and `poc/ablation/judge.*.json`.

---

## Phase 3: design

- [ ] **P3.1 One way to read a bid** (after P2.1 and P2.2).
  - Problem: there are three copies, and they have diverged.
    - `api/jobs.py:43-55`: pictures only when there is a key, and a `CallLog` per job.
    - `cli.py:302-334`: always builds `OpenAIPicture`, and no log.
    - `scripts/rebuild_bid.py:90-91`: no pictures and no summaries, so a rebuilt Durham has no picture readings.
  - Fix: add `bid.read_bid(bid, models, options, log)`, and call it from all three.
  - Move `OpenAIModels` out of `api/services.py:56-74`. It has nothing to do with HTTP.
  - Delete the CLI's `_small_client` and `_pictures` (`cli.py:111-116,209-210`).
  - Reword `scripts/rebuild_bid.py:1-12`; the wording is left over from the migration.
  - Done means: the rebuild script's Durham has picture readings when a key is set (check offline with a scripted picture
    client).
- [ ] **P3.2 One breach path** (see also D3, B1, B2).
  - Add `breach_conflict(plan, rule, names)` beside `document_conflict` in `bid/conflicts.py`, and use it from
    `bid/ladder.py:247-254` and `bid/breaches.py:126-141`.
  - Use one rule-selection function. Today:
    - `relate.rules` (`relate.py:230-241`) takes G/X from any earlier document, our own included, with `MAX_RULES = 40`
      (`relate.py:53`).
    - `breaches.rules` (`breaches.py:59-62`) takes G/X at levels 1–2 that are current, with `MAX_RULES = 80` (`breaches.py:29`).
  - Rename one of the two `parse_breaks`.
  - Use the same approach for the two "levels disagree" builders (`pairs.py:286-297`, `ladder.py:346-354`).
- [ ] **P3.3 `llm/_sdk.py`**, one module for what every client needs:
  - `require_key` (move from `llm/chat.py:64`)
  - `effort_param` (from `openai_client.py:22`)
  - a lazy `sdk()` (replacing four copies: `chat.py:130`, `completion.py:51`, `picture.py:71`, `embed.py:43`)
  - `usage_of()` (four copies)
  - a `logged()` wrapper (`completion.py:39-48`, `picture.py:61-69`)
  - one retry, which closes B9
  - Make `OpenAIClient` lazy and call `require_key` in it too.
  - Make `model` a required constructor argument, so clients stop calling `Settings.load()` themselves. Fix the docstring at
    `settings.py:1-6`.
  - Done means: grep finds `AsyncOpenAI(` in only one file.
- [ ] **P3.4 Embedding cost.**
  - `llm/embed.py:51` is neither logged nor priced, and `cost.py:30` has no price for `text-embedding-3-small`.
  - Fix: add the price, and record usage through the `CallLog` so chat and chat-eval totals include it.
  - Update `docs/AGENTS.md` (P7.3).
- [ ] **P3.5 The matrix as one service.**
  - Add `Services.matrix`, built once in `real_services`, and use it in `api/matrix.py:35-36,76-77` and
    `chat/tools_matrix.py:26-27` (and pass it through `Agent`/`Ctx`).
  - Make `view` a module function that needs no model.
  - Then `eval/chat_matrix.py:18,28`, `evals/matrix/score.py:25` and `oracle.py:54,103` no longer import `Scripted`.
  - Make `_read` return a small dataclass, not a 6-tuple (`service.py:131`), and give the oracle a public "store these answers"
    method so it stops calling `_units`, `_read` and `_cross_input`.
  - Make `team_decisions` private (`service.py:97`).
- [x] **P3.6 One unit-ID grammar.**
  - Today there are three: `extract/check.py:36` `UNIT_ID`, `domain/units.py:18` `_ID_SHAPE` and `ledger/records.py:11` `_ID`.
  - Keep one regex in `domain/units.py`. Move `id_position` (`ledger/records.py:71-84`) there. `check._looks_like_ids` becomes
    `kind_of_id(p) != ""`.
  - Keep the picture label's format and its parse together there too (`extract/pictures.py:116-122,159-160` against
    `domain/units.py:42-45`).
- [x] **P3.7 Shared helpers.** Each is one move, with the copies deleted:
  - `first_words(text, n, prefix)` in `text/`, replacing `extract/classify.py:52` `first_text`,
    `extract/speakers.py:61` `opening_text` and `read/files.py:91` `_first_words`
  - `escape` from `read/split.py:71` to `text/`
  - `rarity` and `figures` from `bid/relate.py:147,150` to `text/`; rename `keys.figures` (`keys.py:72`), and drop the
    `terms = content_terms` alias
  - one `when()`: keep `summaries/check.py:43-51`, and have `ledger/listing.py:198-207` format the weekday
  - one `add_value`: `chat/search.py:103-110` and `chat/tools_read.py:77-83` become one in `chat/points.py`
  - `api/facade.py:77-90,148-149`, `ledger/records.py:15`, `summaries/writeup.py:166` and `ledger/listing.py:117`: use the
    `domain.records` helpers (`text`, `strs`, `recs`, `number`, `sub`)
  - replaced and Q checks: `flagged` in `conflicts.py:40-54`; one `is_replaced` and one `is_q` in `domain.records`, used at
    `build.py:99`, `ladder.py:160`, `pairs.py:86,90`, `breaches.py:50`, `group.py:109,122` and `keys.py:187`
  - `ladder.level_of_unit` (`ladder.py:132-141`): call `levels.level_of`, which also fixes the missing `BUYER_ADVISER`
  - `eval/stability.py:25` `_codes_by_id`: use `score.codes_by_id`, or document why they differ
  - one list of upload suffixes (`api/documents.py:22`, `store/results.py:27`)
  - one handler for `api/errors.py:22-28` (`_unavailable` and `_bad_value`); narrow the blanket `ValueError` to a `UserError`
  - charts: `CHART_KINDS` in `chat/charts.py:164`; the charts folder from `store/layout.py` (`charts.py:189`); the same for
    write-ups (`summaries/writeup.py:313`)
- [ ] **P3.8 The checker in one place.**
  - `check_fact` uses `ledger.checker`. Remove the checker from `Agent` (`chat/agent.py:27`), `Ctx` (`chat/ctx.py:32`) and the
    callers in `api/facts.py:108,118`.
  - Move `check_fact` out of `chat/check.py` to sit beside the ranker. The Facts page uses it, so it is not chat code.
  - Alternatively, per the ledger reviewer, drop the constructor field instead. Pick one route.
- [ ] **P3.9 Picture reader I/O.**
  - Give `PictureReader` a get/put cache interface owned by `bid/` or `store/`, so `extract/pictures.py:22-23` stops importing
    `store`.
  - Split `parse_reading` into a dict validator and a JSON wrapper, which removes the round-trip at `:194`.
- [ ] **P3.10 An explicit read or write flag on `Tool`** (needs D4).
  - Add `reads: bool` and stop deriving it from `changes` (`chat/tools.py:97,106,116`, `chat/guards.py:53`).
  - Update `tests/golden/test_old_matches.py:598` (or its replacement after T1).
- [ ] **P3.11 Smaller moves.**
  - `bid/jobs.py` to `api/`. Cap finished jobs in `Jobs._jobs` (`:66`). Rename `Job`, which clashes with `extract.Job`.
  - `read_voices` and `suggest_speakers` from `bid/process.py:71-91` to `bid/upload.py`, so the upload path stops importing the
    whole pipeline.
  - `bid/plan.py:16,99`: pass the config into `plan`, so "stored" uses `version_for(config)`. Price the bid-level calls (RELATE,
    GROUP, pairs, RULES, PICTURE), or say they are excluded.
  - `ledger/listing.py` and `summaries/layout.py` to sit beside their routes (low priority).
  - Key conflicts: give them a `key` field, and match on it in `api/values.py:27`, not `reason == f"key {key}"`
    (`bid/keys.py:210`).
  - `api/exhibits.py`, `api/services.py:77-96,126`: rename `PageCache` to `ImageCache` with a string key, which removes the `-1`
    page sentinel.
  - `chat/vectors.py:95-113`: prune old vectors on save, and lock per store, not per process.
  - `api/chat.py:48`: add `ChatStore.summary(sid)` so one session's details do not read every file. Add a `SessionRow` wire type
    for `list_sessions` (`:38`).
  - `chat/toolrun.py:20`: have `run_tool` return the parsed arguments, so they are not parsed a third time.
  - Renames:
    - `PLAN_TOOL` to `UPDATE_PLAN_TOOL` (`chat/tools.py:111`)
    - `ledger/errors.Conflict` to `Refused` or `AlreadyDone`
    - `summaries/writeup.Section` to `PlanSection`
    - one of the two `_choice`
    - `--runs` against `--store` in the CLI (`cli.py:189,338,400`)
    - drop the `load_env` alias (`cli.py:45-47`)
  - `extract/calls.py:98-108`: separate `CallLimits` (parallel, timeout, retries, backoff) from `Config`, and make `Executor`'s
    `system` and `document` optional. Callers: `bid/group.py:161`, `bid/relate.py:411`, `bid/breaches.py:109`.
  - `domain/ledger.py`: one line saying why it lives in `domain/` (`bid/build.py:114` reads the log).
  - Small inlines: `xref._STOP`, `_clip`, `_GENERIC` against `text.GENERIC`, `facts.fact_id` and `_texts`, `classify`'s format
    string written twice, `pipeline._counts`, `turn._quiet`.
- [ ] **P3.12 Tighten the wire types**, then delete the hand-written shapes in the web (see W8).
  - Type `SummariesView.sections`, `DevReport`, `ChatMessageView` and the `FactView` extras in `api/wire.py`. Regenerate.
- [ ] **P3.13 Trim the wire fields no page reads** (low priority).
  - `PlanView.relate_again`, `SessionsDeleted.chat_cleared`, and `PlanIn.model`/`ProcessIn.model` if nothing sends them.
  - Keep `StatusView.runs_folder`; Ayar uses it.
- [ ] **P3.14 Harness contract check.**
  - Before touching `models.py`, confirm with the harness whether it uses `Anchor.citation` and `TaggedDocument.ids_on_page`.
    Only `tests/test_api.py` uses them in this repo.
  - Point the `models.py:1` docstring at DECISIONS.

---

## Phase 4: tests

- [ ] **T1. Rebuild the golden layer.**
  - Problem: about 280 lines in `tests/golden/test_old_matches.py:543-740,797-880` (`as_*_now`, `_with_matrix`, `_with_chart`,
    `_with_rules`, `with_about`) patch the fixtures before comparing. Several pull the new text from production code, so it is
    compared with itself.
  - Steps:
    1. Record the fixtures again from current main, in the current store layout.
    2. Delete the patch layer, `load.py:54` `runs_copy`, the layout conversion at `load.py:98`, and the three unread files
       (`durham/conflicts.json`, `report.json`, `workspace/summaries.json`).
    3. Rewrite `tests/golden/capture.py:3`, which says to run only on the old code, so the fixtures can be refreshed.
    4. Rename the file, dropping "old".
    5. Fix the docstring at `:1`.
    6. Fix the inbound "DECISIONS 12.20" (`:875`), which should be 9.20.
  - Do after D2, so the prompt move is in the recording.
- [x] **T2. Tool-level tests for `get_values` and `set_value`.**
  - Where: `chat/tools_read.py:122-172` (`value_view`, `_others`, `_sources`) and `chat/tools_write.py:104-125`.
  - Cover the records note, the open-conflict note and the "unchanged" branch. Model them on `tests/chat/test_chat_chart.py`.
- [x] **T3. The chart route.**
  - Draw with the tool, then `GET /chat/charts/{id}` and validate it against `ChartView`.
  - An unknown ID, and an ID containing `..`, each give 404. Put this beside the write-up test at
    `tests/api/test_api_chat.py:221`.
- [x] **T4. The real clients, with a fake SDK.**
  - Test `OpenAIEmbedder.embed`: batching, the blank-string guard, and sorting by index.
  - Test `OpenAIPicture.read` and `data_url`.
  - Use the pattern already in `tests/foundation/test_llm.py`.
- [x] **T5. Delete duplicate tests.**
  - `tests/extract/test_prompt_bytes.py:39` (keep `:44`), and `tests/chat/test_chat_bytes.py`.
  - The same keys/replay test in two places: keep `test_replay.py:155` only for `value_now`.
  - The upload pair at `test_api_documents.py:63/68`: keep one.
  - The per-router "unknown bid is 404" loops (`test_api_conflicts.py:113`, `test_api_changes.py:89`,
    `test_api_summaries.py:229`, `test_api_dev.py:136`, `test_api_pages.py:188`, `test_api_bids.py:215`). Keep
    `test_api_routes.py:39`, `facts:393` and `chat:210`.
- [x] **T6. Delete dead tests.**
  - The `OLD_MODULES`/`NOT_YET_NEW` machinery (`tests/architecture/source.py:23-29`, `test_function_shape.py:139`).
  - `tests/bid/test_group.py:30`, which checks a `web` module that is gone.
  - `tests/api/test_api_smoke.py`.
  - `ScriptedClient(truncate_at=)`, which is silently dropped (`tests/conftest.py:51`).
- [ ] **T7. Weak assertions.** **Partly done 2026-12-02:** all but test_score, whose weak assertions wait on the poc lists.
  - Delete, or fold into behaviour tests, the tests that check constants equal themselves, prompt substrings already pinned by
    golden, or an import alone:
    - `tests/bid/test_plan.py:249`
    - `tests/extract/test_pipeline.py:14`
    - `tests/chat/test_chat_loop.py:293,379,436,442,564,638`
    - `tests/bid/test_conflicts.py:19`
    - `tests/chat/test_chat_plan.py:596`
    - `tests/architecture/test_harness_contract.py:23`
  - Replace the reference implementations with literal expected values: `tests/foundation/test_text.py:25-59` (it copies the
    old tokeniser) and `test_ids.py:43`. Drop `tests/eval/test_score.py:34` once the poc lists retire.
- [x] **T8. Make the PDF tests fast and explicit.**
  - `tests/foundation/test_read.py:158` and `tests/golden/test_old_matches.py:156` glob `REPO/*.pdf`, and take 66 s between them.
  - Name the files explicitly, and use a small PDF for the path-against-bytes check.
- [ ] **T9. Ayar citations** (needs D9): cite by symbol and text, not line.
- [x] **T10. `test_search_ranking.py:28-34,45-46`.** Assert the fact that must come first, not exact hit counts.
- [ ] **T11. Reorganise.**
  - Create `tests/matrix/` with a `matrixkit.py`. Move `tests/bid/test_matrix.py` there, and stop importing `read_bid` through
    `sys.path` in `test_api_matrix.py:13`, `test_chat_matrix.py:21` and `test_chat_eval_matrix.py:17`.
  - Split `tests/api/test_api_matrix.py:16`, one test covering six behaviours.
  - Split search out of `tests/chat/test_chat_loop.py` into `test_chat_search.py`.
- [x] **T12. Duplicate kit helpers.**
  - `use` and `tool` (`tests/chatkit.py:77,142`): keep one.
  - The `doc` fixture is defined twice (`conftest.py:41`, `kit.py:34`).
  - There are two `FakeDecisions` (`chatkit.py:105`, `apikit_facts.py:20`).
- [ ] **T13. Test the matrix oracle**, or accept that it breaks unnoticed (`evals/matrix/oracle.py`; it is lighter after P3.5).

### e2e (follow CLAUDE.md for every item)

- [ ] **E1. `web/e2e/matrix.spec.ts`**, with a scripted draft model in `server.py`. Cover:
  - the tabs (together with W1)
  - Confirm
  - Move to
  - answer
  - exclude and include
  - the draft dialog
  - the xlsx link
  - the comment resync (W3)
- [x] **E2. `pages.spec.ts:55-68` leaves Durham's value at 55.**
  - Undo it through the API at the start, as `resetChat` does, or use a unique value.
- [x] **E3. `facts.spec.ts:43-87` leaves its chat edit in Durham.** Call `resetChat` at the end too, or add a general reset helper.
- [x] **E4. `pictures.spec.ts:43-44` asserts a CSS class.**
  - Put `aria-current` on the marked reading lines (`ui/Exhibits.tsx:35`) and assert that.
- [x] **E5. Locators that break the rules.**
  - `intake.spec.ts:21,43,51,59,92,94`, `facts.spec.ts:13,16` and `pages.spec.ts:73,75,77,109`: remove `.first()`, the CSS
    `input[type=file]` (use the Browse button's file chooser), and the unscoped `getByRole('article')`.
  - `pages.spec.ts:109` accepts any of three texts: make it assert one.
  - `facts.spec.ts:57-59` uses a non-retrying `expect(Number(...))`.
- [ ] **E6. `screenshots.spec.ts`: fix it or delete it** (`:25,36` `waitForTimeout`, `:13` no `removeBid`, `:88-90` changes
  Durham). It has no shots of the matrix, charts or tray.
- [x] **E7. Shared helpers in `helpers.ts`.**
  - `askChat(page, text)`: the sequence repeats in `charts.spec.ts:7-14`, `facts.spec.ts:45-47,64-65` and
    `pictures.spec.ts:80-84`.
  - `fixture(name)`: the path logic repeats in `intake.spec.ts:84` and `pictures.spec.ts:18`.

---

## Phase 5: web design

- [x] **W6. Query keys.** Move `matrixKey` and `layoutKey` into `keys` (`api/matrixQueries.ts:6,26`, `api/overviewQueries.ts:42`).
  Replace the hard-coded `['bid', bid, 'changes']`.
- [x] **W7. Chart types.** Use `S['ChartPointView']` and `S['ChartTaskView']` in `lib/chartView.ts:4-6`, and drop the casts in
  `chat/ChartBlock.tsx:31,152`.
- [ ] **W8. Hand-written API shapes** (after P3.12). Delete `api/blobs.ts:36-41` and the defensive readers in `lib/factExtras.ts`,
  `lib/conflictsView.ts:28-31` and `lib/changesView.ts:77`.
- [ ] **W9. Reuse the existing helpers.** **Partly done 2026-12-02:** canUndo, isReplaced and isOpen are used; dollars and tokens untouched.
  - `activeChanges` (`lib/navView.ts:6`) against `canUndo` (`changesView.ts:72`)
  - the two `dollars` and two token formatters (`intakeView.ts:251,256`, `devView.ts:13,148`)
  - `isReplaced`, inlined at `FactList.tsx:15`, `useFactsList.ts:17`, `SourceSnippet.tsx:17` and `factExtras.ts:53`
  - `isOpen`, inlined at `SourceSnippet.tsx:35` and `valuesView.ts:14`
- [x] **W10. Rename `chat/PlanCard.tsx`** to `PlanViews.tsx`; it exports `Tools`, `WorkLine` and `PlanTray`. Rename the inner
  `Transcript` in `ChatPanel.tsx:65`. Update the WEB_UI §4 pointer.
- [x] **W11. Move pure logic to `lib/`, with tests.** `patchOf` (`facts/FactDetail.tsx:22`) and `pageChoices`
  (`facts/PageImage.tsx:10`).
- [x] **W12. Fix stale comments.**
  - `lib/runView.ts:11-13` (now 5 bid steps)
  - `tokens.css:1-2` ("the mock")
  - `lib/matrixView.ts:39` (`placeLabel` promises "Not in the proposal")

---

## Phase 6: DECISIONS.md

Never renumber. About 70 places cite entry numbers, and `test_ayar_citations` enforces Ayar's. When an entry moves, leave a
one-line stub where it was.

- [ ] **P6.1 Add a compliance matrix section (§21).**
  - Bring over the accepted decisions from `docs/compliance-matrix-proposal.md` ("Decisions", "Built").
  - Include the scores (93/94, 76/93, 25/27) and the ledger `matrix` op.
- [ ] **P6.2 Cite symbols, not lines** (with D2). About 60 of the ~245 `path:line` citations are wrong.
  - Every `path:line` becomes `path` plus a symbol.
  - Known wrong:
    - §2 and §8: `extract/label.py:37,43,144,158,169,170`
    - `extract/facts.py:47,80,136,154,214`
    - `settings.py:81`, which should be `_planning`
    - `read/pdf.py:181,202`
    - `extract/config.py:11,25`
    - `extract/pipeline.py:163,170,255,286`
    - `extract/calls.py:104`, cited for two claims
    - `chat/guards.py:40,57,85`
    - `chat/prompt.py:21-36,64`
    - `chat/search.py:33-39,57,191`
    - `chat/tools_read.py:20`, which should be `MAX_FACTS_PER_GET`
    - `cli.py:90,120`
    - `chat/turn.py:101`
    - `web/e2e/server.py:53`
    - `summaries/sections.py:87,91`
    - `summaries/prompt.py:14,45`
    - `api/jobs.py:50,64`
    - `chat/rounds.py:23-24`, which should be `MAX_ROUNDS`, `PLAN_ROUNDS`
    - 9.22's `NOT_MADE`, which is in `chat/planprompts.py:73`
- [ ] **P6.3 Fix contradicted entries.**
  - 3.12, 3.16 and L934: the pipeline is `x-5`; list x-1 to x-5 and cite `VERSION`. Ayar cites D 3.12.
  - 8.9, 17.7, §19 (L1019, L1049-1051) and 8.10: the live run is done (3e7ebc4, `docs/live-run-2026-11-30.md`). Add its figures
    to the measurements.
  - 15.2: add `matrix` to the layer order. 15.3: add `numpy`.
  - §18 (L1012): drop `src/goldset` from the mypy line.
  - §9 heading (L549): rules 1–17; cite `SYSTEM`.
  - 9.2: add the `matrix` log op.
  - 14.9: 5 bid steps.
  - 17.14: the URL scheme (`intake`, `matrix`, `dev`, `summaries/:id`), or point to `App.tsx:16`.
  - 13.1: CHECK and XREF run at medium effort; say why.
  - 9.16 and 9.7: four markers; cite `MAX_ROUNDS`.
  - 17.12: `llm/` has six clients.
  - 17.15: say `poc/graphchat` and `poc/unit_trial` are deleted, after P2.18.
  - 8.12 and 8.13: the status after D1, and the stale version strings.
  - 1.19 wording: "the model could round…; so code keeps a value only when…".
  - L1096: telemetry opt-out in `evals/conftest.py` and `.env.example`, neither of which has it.
- [ ] **P6.4 Merge duplicates.**
  - Planning-mode removal: keep one entry plus a history line. It appears in 9.17, 9.26, 16.4, 17.2, 17.3, 18#2, Rejected
    23–25 and Reversals L914.
  - `ingest_document`: keep one entry, "proposed, not built". It appears in 2.18, 7.28 and Rejected 28.
- [ ] **P6.5 Add the missing entries.**
  - the split-votes analysis (0b990a9, `docs/split-votes.md`)
  - the LABEL five-field line fix (c75feee)
  - a RELATE target with no ID (4be45b6)
  - breach-first ordering on the Conflicts page (b4fb052)
  - the Costs tab (177a3a9, 85db197)
  - the chat log per question (57eb016)
  - the bid delete button (40a3079)
  - Ayar and its citation test
  - the prompt externalization plan (it touches 2.19 and 3.12)
  - the scope of the cost estimate (13.7, `bid/plan.py`: no PICTURE or RULES)
  - embeddings in cost (after P3.4)
- [ ] **P6.6 Reversals table, both directions.**
  - Mark 1.1 against 1.16, 9.10 against 9.31, and 7.3 against 7.31.
  - Add rows for 17.16, 7.29, 7.31, 9.20, 9.23, 1.15, 10.10 and 14.7.
- [ ] **P6.7 Restructure.**
  - Rewrite "How to read it": four claims in it are now false, and `PLAN.md` is gone.
  - Give every entry a date and a status: current, removed, trial not adopted, or unmeasured. Drop the `[REWRITE]` tags.
  - Add a feature index at the top:
    - pictures: 1.15–1.17
    - write-ups: 1.18
    - charts: 1.19
    - breaches: 7.30–7.33
    - search by meaning: 9.31
    - plan display: 14.7
    - matrix: §21
  - Part A, current decisions by topic: fold 16.3–16.5 and 17.2–17.3 into §9; 17.4–17.5 into §10 and §3; 17.11 into §7;
    17.12–17.13 and §18 rows 4 and 8 into §15; 17.14–17.15 and 16.6 into §14; 17.16 into §12 as "the unit label set", which
    §12 never states today.
  - Part B, measurements, newest first: the live run, the matrix and chat-eval runs, §19 and §20.
  - Part C, history: Rejected, Reversals, and removed code (9.17, 9.24–9.26, 12.2–12.8, 8.8–8.9, 16.1–16.2, 16.7, §18 rows 1–3
    and 5–7), plus the stale-docs list. It can go to `docs/DECISIONS-history.md`.
  - Retitle the §8, §9 and §16 headings; they name things that are gone.
  - Point §9 and §10 to 1.18 and 1.19 (write-ups and charts sit under §1, and about 25 files cite them).
- [ ] **P6.8 Citation test** (`tests/test_decisions_citations.py`, modelled on `test_ayar_citations.py`). It checks that:
  - every backticked path exists
  - every path-plus-symbol pair greps
  - every inbound "DECISIONS n.m" in `src`, `web`, `tests` and `docs` resolves
  - Done means: it fails on today's file and passes after P6.2 and P6.3.

---

## Phase 7: docs and repo hygiene

- [ ] **P7.1 Search by meaning in the user docs.**
  - Add `FACT_EXTRACTOR_EMBED_MODEL` (default `text-embedding-3-small`; `off` disables it) to the README env table and to
    `.env.example`.
  - Say that, with a key set, chat search makes embedding calls by default.
  - Fix `.env.example`'s claim that the key is "used by `fact-extractor extract`".
- [ ] **P7.2 `docs/CHAT.md`.**
  - Add the four matrix tools to the tools table.
  - Change "fifteen rules" to 17 (about line 186).
  - Change "two markers" and "three marker lines" to four (line 181).
  - Add the vectors merge to "Search ranking".
- [ ] **P7.3 `docs/AGENTS.md`.**
  - Add the `Embedder`, the RULES call and the embedding call on chat search.
  - Fix "`FACT_EXTRACTOR_MODEL` for everything but Decisions".
- [ ] **P7.4 `docs/WEB_UI.md`.**
  - §7: add `answers/breaches.json`, `chat/charts/c_<hash>.json` and `chat/vectors/<model>-<dims>.npz`.
  - §3: the matrix `what` values (`same` and `add` no longer exist).
  - §2: `chat=1` applies on every page.
- [x] **P7.5 Stale docstrings.**
  - "spec 4.1/5.2/7/14": `read/cut.py:1`, `read/split.py:58,77`, `read/pdf.py:4`, `text/normalize.py:1`, `llm/types.py:14`,
    `domain/categories.py:1`.
  - `docs/rewrite`: `eval/__init__.py:2`.
  - "the harness's facade": `llm/picture.py:3-4`.
  - "units.SYSTEM": `playbooks/definitions.py:54`.
  - "first five built on read": `summaries/service.py:5-6`, `summaries/sections.py:63`.
  - "picture not read": `domain/units.py:13-14`.
  - "extract-1": `extract/facts.py:86`.
  - The `rules` kind is missing at `extract/calls.py:47`.
  - "of the PDF file": `read/blocks.py:53`.
  - Five clients, not six, and no embedder: `llm/__init__.py:3-4`, `llm/scripted.py:3`.
  - Bid docstrings without RULES: `bid/process.py:3,149,356`, `bid/steps.py:11-12` (also missing `rules` and `queue`),
    `bid/__init__.py:5-6`.
  - `chat/log.py:6-15`: add `unmade_changes`.
  - `chat/vectors.py:2,32`: 9.31 now exists, so check that the reference reads right.
- [ ] **P7.6 Root clutter.**
  - `handoff-caldera.md`, `handoff-caldera-neil.md`, `handoff-caldera-contract-value.md` and `handoff-chat-crash.md`: move them
    to `docs/handoffs/` and commit, then fix the citations in DECISIONS 7.33 and 9.31. Alternatively, inline the trace and
    ignore `handoff-*.md`.
  - Delete `.deepeval/` (a cache from the removed chain). Ignore it only if the DeepEval plan goes ahead.
  - Delete `assistant-resize-handle.jpg`. TODO.md:150-153 already claims it is done, so fix that line too.
  - Move `pictures-in-chat.html` to `docs/archive/`, or delete it.
  - Move `docs/deal-graph-proposal.html` to `docs/archive/` with a "dropped" line. TODO.md also claims this is done.
- [x] **P7.7 `.gitignore:50-51`.** Add `__pycache__/` after `!/tests/fixtures/golden/**`. Drop `!.claude/agents/` (line 7) if
  that folder is never built.
- [ ] **P7.8 Branches and stashes.**
  - Delete branch `feat/goldset-deepeval` (0 commits ahead).
  - Drop `stash@{0}` (the v3 matrix) once P7.10 has noted it as history.
  - Drop `stash@{1}` (a rejected reader, Rejected 13).
- [ ] **P7.9 `docs/deepeval-plan.md`.**
  - Fix the header: the matrix branch has merged.
  - Fix the stale citations: deepeval is not in `uv.lock`, and `api/matrix.py:102` does not exist.
  - Commit it, along with `docs/prompt-externalization-plan.md`, and set that plan's status to "in progress on
    prompts-into-markdown". Its revision 2 does not cover rule 17, RULES or embeddings.
- [ ] **P7.10 `docs/compliance-matrix-proposal.md`.** Mark it as the design history. Mark the "code built so far" table
  (`:364-370`) as v3; it lists files that exist only in the stash.
- [ ] **P7.11 `README.md`.**
  - Add `compliance-matrix-todo.md`, `deepeval-plan.md`, `prompt-externalization-plan.md`, `undo-redo-storage.html` and this
    review to the Documents table.
  - Fix "about 2,270 tests": there are 2,362.
  - Fix `README.md:88` after D1.
- [ ] **P7.12 `web/mock` and `scripts/capture_mock_data.py`** (needs D6). Delete them, or extend them.
  - Either way, change `env -u OPENAI_API_KEY` to `OPENAI_API_KEY=` (`scripts/capture_mock_data.py:5`,
    `web/playwright.config.ts:16`).
- [ ] **P7.13 Small doc fixes.**
  - `examples/multi-doc/KEY.md:5`: the target is now `docs/archive/multi-document-design.html`.
  - `docs/undo-redo-storage.html`: add a status line (half current storage, half an unbuilt proposal), or archive it.
  - `docs/diagnostic-bot-proposal.md:65,501`: optional tidy (`.claude/agents/ayar-evidence.md`, `HUNTING.md` and
    `tickets/setup.sh` were never built).
- [ ] **P7.14 `TODO.md`.**
  - Trim it to its 7 open items, or fold them into this list and `GOAL.md` and archive it.
  - Its intro says it does not cover pictures, yet a pictures item is appended.
- [ ] **P7.15 Delete this review and its to-do once both are worked through.** Record any decision that came out of it in
  DECISIONS.

---

## Keep: checked and found fine

- **Backend core:** `chat/turn.py`, `rounds.py`, `guards.py`, `args.py`, `schema.py` and `judge.py`; `bid/build.py`,
  `ladder.outcome`, `keys.py`, `reissue.py` and `manifest.py`; `ledger/replay.py`, `values.py` and `service.py`; the unit-label
  eval chain; the `matrix/` core; `read/`; `extract/calls.py`; `extract/xref.py`; `text/`.
- **API and harness:** all 48 routes have a web caller, and every CLI command is in the README. `wire.py` is the single contract,
  and the harness contract (`api/facade.py`, `models.py`) stays.
- **Web:** the `lib/*View.ts` plus test pattern; `ChartBlock`, `WriteupBlock` and `Exhibits`; the intake wizard; `e2e/helpers.ts`,
  with `charts.spec.ts` as the model spec.
- **Tests and dependencies:** the test kits and their no-key guard; the tests for breaches, charts, vectors, planning and the
  matrix; the layer rules, with an empty allowlist. Every Python and npm dependency is imported.
