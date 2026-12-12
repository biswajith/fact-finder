# Review plan, 2026-12-09

The build plan for the findings of the 2026-12-09 architecture review. Written against commit `e247145`.

- `items.md`: every finding, numbered 1 to 43, with the evidence the review gave.
- `A-storage.md` to `F-tests.md`: one part per area; `G-new-facts.md` was added later the same day. Each item has the current code quoted, the exact edits, the tests,
  what to regenerate, the checks to run, the files it touches, and what must land before it.
- This file: the one build order across all parts, the collisions between items, the decisions that wait for the owner,
  and the rules every builder follows.

How the plan was made: seven Opus reviewers read the repo, then six Opus planners read the code behind each item and
wrote the parts. The main session read every part's ordering notes, file map and open questions, and read items 1 and
20 in full. The other item sections were not re-read line by line: a builder who finds a step that does not match the
code stops and reports it, and does not improvise.

Line numbers were right at `e247145`. Every step that lands shifts them. Find code by the quoted text or the function
name, never by the number alone.

Some "Verified" notes mention throwaway probe scripts in a scratchpad folder. Those scripts are gone; the result
stated in the note is what counts.

## Status: stages 0 to 3 and 5 complete; stage 4 built except 4.10, 4.11, 4.16 (2026-12-10)

The owner parked the plan after most of stage 2, then asked for all of stage 2 plus Part G. Nothing is in progress.

Done and pushed (`5d2721a` to the commit of step 2.14; 4,643 tests green):

- Stage 0: all of it (0.1 to 0.6).
- Stage 1: all of it (1.1 to 1.13).
- Stage 2: all of it (2.1 to 2.15). Steps 2.8 and 2.9 are one commit.
- Part G (`G-new-facts.md`): a Decisions call picks the cards to write again after the team adds a fact.

- Stage 3: all of it (3.1 to 3.10; `9808678` to the commit of step 3.10).

- Stage 4: 4.1 to 4.9 and 4.12 to 4.15, on the branch `worktree-plan-stage-4` (see "Still to do").

- Stage 5: all of it (5.1 to 5.4).

Not started: 4.10, 4.11, 4.16; the "After the owner answers" steps.

Stage 3 as built, where it differs from Part D:

- 3.1 found a fault 2.14 made: an uploaded file showed twice for a moment. `useUpload` now settles on the bid's
  refetch only. Left unscoped: two lines of `timing.spec.ts` and one `.first()` in `outline-page.spec.ts`.
- 3.7: the declared fields are optional in the generated types (`Wire.sparse`), so the pages read them with `??`.
  `DevReport.build`, a document's `report` and a session's `events` are still untyped on the server; `api/blobs.ts`
  has one `typeof` reader for each, with tests.
- 3.8: the labels come from `GET /api/labels` (`useLabels`), not the status. `LEVEL_WORDS` stays in the web: the
  server has no `counts_as`. Three category labels changed on screen (D7).
- 3.5 installed `happy-dom` 21.0.4, not 20.x: every 20.x has an open high-severity advisory. `src/test/render.tsx`
  makes react-query notify synchronously, so hook tests wait on no timer. A file still uploading is not sent again (D9).
- 3.6: `usePopover` keeps its two elements in state and hands out callback refs (the lint rule on refs refused the
  plan's version).
- 3.10 was built. `charts.spec.ts` had a stale expectation from before this plan (chip text); it is corrected.
- Not run: `outline-live.spec.ts` and the four untracked specs (the other session's). No one has clicked through the
  real app on 8765 with stage 3 in it; the server and the built pages must be restarted together.

What differs from the plan as written, for whoever resumes:

- 2.13 was built as option B: `Services.changed(ledger)` is the routes' one notice helper and
  `tests/architecture/test_route_notices.py` fails on a route that writes and does not call it. There is no hook on the
  ledger and no new trigger: a matrix decision and an Overview change still send no notice (listed as exceptions in that
  test). So 2.14 keeps every notice on the event loop, after the `await asyncio.to_thread(...)`.
- 2.12 landed before 2.10/2.11; the trial options are gone from `process.Options` now. `read_bid`'s signature is
  `read_bid(bid, ledger, models, *, opts, decisions)` and its test is in `tests/bid/test_reading.py`.
- 2.8 added `Wire.sparse` in `api/wire.py`: a declared field that the stored record lacks is left out of the response,
  so the JSON did not change. The plain alternative (always send the default, e.g. `relations: []`) changes the JSON;
  decide it with 14 phase 3.
- 0.5 also committed two mock data files that an ignore rule had hidden (`web/mock/data/durham/facts.json`,
  `report.json`).
- 1.9 left `coerce_numbers_to_str` in place, as its section says.
- The web sections for the outline (Part D) were written before the M1 and M2 outline commits (`dc52898`, `68f1c41`):
  re-check their quoted code. Steps 3.7 and 3.8 can start: their server sides (2.7 to 2.9) are in.

Owed to the owner:

- Prompt wording: the new `chat/prompts/card-new-facts.md` is a draft (DECISIONS 10.17); the `get_values` description
  could say an unknown key refuses the call (1.9); item 11 as before.
- Part G is unmeasured: the 0.3 threshold and the wording have not been run on a model. A card answered "no" for a new
  fact shows nothing on the page (the answer is in `cards/_new_facts.jsonl`).
- Fixed 2026-12-11: a fact ID is `f_` (read from a document) or `u_` (added by the team) everywhere in text: a card can
  cite a team-added fact (`card_cites.py`), and a plan step may name one (`plan.py`), the fast path and winner pairs
  take one (`fastpath.py`, `winners.py`); one definition in `domain/ids.py`. `[q:...]` stays `f_` (a `q:` conflict is
  only made for a document's contradiction fact). Tests now run a chat edit, delete, value change, restore and add
  through to the card (`tests/chat/test_chat_reaches_cards.py`). Also fixed 2026-12-11: a change to only a cited fact's
  note, and a conflict raised, settled or taken back on a cited fact, now make the card out of date (the hash joins the
  note and the open conflict IDs only when there are some; DECISIONS 13). Still open, for the owner: see the chat-to-card
  gaps reported 2026-12-11 (a failed or stopped tool after its write, the offline decision call).
- The Matrix page does not show the "still being read" refusal a draft now gets (1.1).
- The other session's untracked `web/e2e/home-chat.spec.ts` has 5 type errors; CI's typecheck fails once it is
  committed unless its `chips` helper takes `Page | Locator`.
- Keep `Wire.sparse`, or send declared fields with their defaults?
- No model was called for any step: nothing here has been tried on a live run.

## Owner's answers (2026-12-11)

- D2, D3: the Java port does not read the old golden recordings. Retire them and take fresh snapshots from today's
  code. Step 6.2 can start.
- D16: no. A reading stays reusable across bids. Step 6.3 is dropped.
- D21: yes, drop the old-format readers (the ledger migration stays). D22: yes, drop `eval bid`. Step 6.1 can start.

## Still to do (2026-12-10)

The "Done" column in the build order marks each finished step: 61 done, 10 left.

Stage 4 was built on the branch `worktree-plan-stage-4` (a worktree), so the chat work on main was not disturbed. The
branch has main merged in and is green (3,316 tests, mypy, ruff on src and tests). It is not on main until it is merged.

- Stage 4, 3 steps left: 4.10 and 4.11 edit chat files another session is changing (`chat/guards.py`, `chat/turn.py`,
  `chat/headless.py`, `outline/gather.py`): build them when that work has landed. 4.16 waits for the owner (D4).
- After the owner answers, 7 steps (6.1 to 6.7): each waits on a decision (D2, D3, D16, D21, D22) or on the other
  session's files.
- Owed to the owner: the list just above (prompt wording, Part G unmeasured, `u_` facts in cards, the Matrix page
  refusal, `home-chat.spec.ts`, `Wire.sparse`, no live run).
- Never checked by hand: the real app on 8765 with stages 0 to 4 in it.

Stage 4 as built, where it differs from the parts:

- 4.2: each architecture rule is one test over all files, so the suite went from 4,760 test ids to 3,252 with the
  same rules. 4.7's name check is one test too, with an empty allow-list.
- 4.3: `tests/homekit.py` was not moved (only the chat tests use it). The `tests/support` package is still step 6.7.
- 4.7: no prompt or model-facing string named a test bid; only comments, docstrings and argparse help were reworded.
- 4.9: `eval outline` has no `--json` option. `evals/outline/durham.yaml` expects 17 prescribed parts and the local
  stored outline has 13: the key needs a person's update before it can score.
- 4.12: `new_runs_copy` copies with `dirs_exist_ok`; `tests/structure/test_structure.py` read the old layout and was
  re-pointed. The old recordings and `tests/golden/test_old_matches.py` stay (step 6.2).
- 4.13: `domain/stored_fact.py` describes `facts.json` only. Team-added (`u_`) facts live in the ledger log and are not
  in it. Its test needs Python 3.12 or later (`typing.TypedDict` with pydantic); `requires-python` says 3.11.
- 4.14: the langchain client in `llm/decisions.py` is still untested.
- 4.15: `eval cards` and `eval home` have cases for one stored bid only; the second bid is not in the local store, so
  there is no held-out file yet. No model has been called. Neither eval measures Part G's new-fact call.
Stage 5 as built, where it differs from Part E:

- 5.1 ran before 4.10, 4.11 and 4.16: the README test count ("about 3,300") and the package table are as of
  2026-12-10. The README package table was rebuilt from the real imports.
- 5.2: Ayar has T12 (ten outline ticket paths), E33 to E39 and gap G10, written against the outline as reworked after
  the plan. "Out of date" is not stored on disk; the skill reads it from the API.
- 5.3: `docs/todo.md` is the one list; the old sections keep their order and the other lists' open items are in new
  sections at its end. Twelve items are marked "check" (could not be settled from the code).
- 5.4: left in `docs/` because a doc the other session is using links them: `chat-speed-review.md`, the two outline
  trial pages, `wording-for-approval-2026-12-07.md`. The owner commands (folders, stashes, branches) were not run.

- `uv run ruff check` over the whole repo reports 8 old findings in `docs/mocks` and `examples`; `src` and `tests` are
  clean.

## Where an item is

| Item | Part | Item | Part |
| --- | --- | --- | --- |
| 1 rounds ran out | B | 23 chat turn reloads everything | D |
| 2 results index | A | 24 event loop blocks | A |
| 3 matrix file | A | 25 typed facts (first step) | F |
| 4 one append per operation | A | 26 cli split (optional) | E |
| 5 Host/Origin check | C | 26-Also a, b, c (keys, Settings fallbacks, kinds) | E |
| 6 picture retry | E | 27 CI | E |
| 7 report attribution | B | 28 web typecheck of mock and e2e | D |
| 8 readings shared across bids | A | 29 one to-do list | E |
| 9 mypy | E | 30 wrong docs | E |
| 10 damaged log lines | A | 31 Ayar and outlines | E |
| 11 tool descriptions per offer | B | 32 test-bid names | E |
| 12 set_value.kind | B | 33 trial modes | F |
| 13 get_values unknown keys | B | 34 poc scripts, eval matrix/outline | E |
| 14 undeclared fields | C (server), D (web) | 35 library suggestions | E |
| 15 422 vs 400 | C | 36 dead code | B (chat), C (api), D (web 36a, 36b), E (36a ruff, 36b owner) |
| 16 ValueError mapping | C | 37 raw prompt snapshots | F |
| 17 one read_bid | C | 38 golden recordings | F |
| 18 server-served labels | C (server), D (web) | 39 e2e specs | D |
| 19 due switch, clash check | C | 40 docs archive | E; test hygiene H1-H10 in F |
| 20 change notice hook | C | 41 tests for the fixes | with each fix |
| 21a prefix / 21b stale / 21c JSON / 21d stream / 21e usage | B / C / C / D / E | 42 web hook tests | D |
| 22 record playbooks | B | 43 evals (B), coverage gaps (E) | B, E |

Two parts use the labels "36a" and "36b". Write `E-36a` (ruff findings and dead Python) and `D-36a` (dead web code) so
they are not confused.

## Rules for every builder

1. One builder at a time. One item (or the tight group named below) per commit. The main session reviews the diff, runs
   the checks itself and commits; the builder does not commit or push.
2. Read the item's whole section first. Then read its "Order and collisions" note and the "What changes under you"
   table below, because earlier steps have already changed the code the section quotes.
3. Never call a model. Every command runs with `OPENAI_API_KEY=` (empty). `env -u` is not enough: `.env` is still read.
4. Leave `web/e2e/helpers.ts`, `web/e2e/outline-live.spec.ts`, `web/e2e/server.py` and the untracked specs
   (`home-chat`, `home`, `overview-agent`, `overview-chat`) alone until the other session has committed them. Leave
   `docs/todo.md` to item 29, and rebase before editing it: another session commits to it often.
5. No behaviour change beyond the item. Each section has a "Behaviour change" line: the commit message repeats it.
6. Delete what the change makes dead, in the same commit.
7. No words from a test bid (Durham, Ulster, Caldera, Harbor as a bid name) in prompts, code, comments or tool
   messages. After item 32 a test enforces this.
8. Prompt wording changes need the owner's approval. Item 11 is the only one in this plan.
9. Checks before handing back, every time:
   - `OPENAI_API_KEY= uv run pytest -q` (whole suite; about 2 minutes)
   - `OPENAI_API_KEY= uv run mypy`
   - `uv run ruff check` (after item 27)
   - `OPENAI_API_KEY= uv run pytest tests/test_ayar_citations.py -q`: any edit that shifts a line cited in
     `.claude/skills/ayar/*.md` must re-point the citation in the same commit.
   - If `api/wire*.py` or a route changed: regenerate `web/openapi.json` and `web/src/api.gen.ts` with the commands
     in Part C item 15. Never hand-merge either file.
   - If a prompt or a tool description changed: update the prompt snapshot with the command in Part F item 37.
   - Web changes: `export PATH=/home/biswa/.local/node/bin:$PATH`, then `npm --prefix web run typecheck`, `test`,
     `lint`, `build` (Part D, "How to run the web checks").
10. A new test must be seen red first: the section's "failing-first" line says which break in the app turns it red.
    Show that output.
11. Stop and report when: a quoted line is not where the section says and the text search finds nothing; a check
    fails for a reason the section does not predict; the step needs a file listed under "Must not touch".

## Build order

Steps run top to bottom. "Needs" lists steps that must be in first. A step marked OWNER waits for an answer in the
"Decisions" section; skip it and go on.

### Stage 0: a green base (so every later step is checked)

| Step | Item | Part | Needs | Size | Done |
| --- | --- | --- | --- | --- | --- |
| 0.1 | 9 mypy clean | E | | S | yes |
| 0.2 | E-36a ruff findings, unused imports, small dead Python (covers the import lines of B-36 and C-36) | E | 0.1 | S | yes |
| 0.3 | 27 CI, ruff config, Node pinned | E | 0.2 | M | yes |
| 0.4 | H1 tests do not see the developer's `FACT_EXTRACTOR_*` or provider keys | F | | S | yes |
| 0.5 | 28 web typecheck covers mock and e2e | D | | S | yes |
| 0.6 | 37 raw prompt snapshots dropped (88 entries) | F | | S | yes |

### Stage 1: bugs

| Step | Item | Part | Needs | Size | Done |
| --- | --- | --- | --- | --- | --- |
| 1.1 | 3 matrix file under the bid lock; no draft while reading | A | | S | yes |
| 1.2 | 2 results index lock; cleanup removes only its own folder | A | | S | yes |
| 1.3 | 4 one append per operation; a cut line no longer swallows the next | A | 1.2 | S | yes |
| 1.4 | 10 damaged change-log lines named in the developer report | A | 1.3 | S | yes |
| 1.5 | B-36 `HeadlessResult.written`/`totals`, `card_state.STATES` (imports already gone in 0.2) | B | 0.2 | S | yes |
| 1.6 | 1 running out of rounds is an error; the fake model honours "tools off" | B | 1.5 | S | yes |
| 1.7 | 7 the unmade check and the report count only this turn's writes | B | 1.4 | S | yes |
| 1.8 | 12 `set_value` without `kind` is refused | B | | S | yes |
| 1.9 | 13 `get_values` refuses an unknown key | B | | S | yes |
| 1.10 | 26-Also b: model clients take their model from the caller | E | | M | yes |
| 1.11 | 21e one OpenAI usage reader, one SDK-error mapping | E | 1.10 | M | yes |
| 1.12 | 6 pictures retried (with its rate-limit test) | E | 1.11 | S | yes |
| 1.13 | H6 the conflict-choice test waits for the right run | F | | S | yes |

### Stage 2: API contract and server structure

| Step | Item | Part | Needs | Size | Done |
| --- | --- | --- | --- | --- | --- |
| 2.1 | 15 refusals declared once as 4XX; no 422 in the schema | C | | S | yes |
| 2.2 | 16 `Refused` (400) vs damaged file or fault (500) | C | 2.1, 1.4 | M | yes |
| 2.3 | 5 Host and Origin checked (403) | C | 2.1 | M | yes |
| 2.4 | 21b one outline stale check | C | | S | yes |
| 2.5 | 21c one JSON-object parser in `domain` | C | | S | yes |
| 2.6 | 19 due switch and clash check out of the routes | C | 2.2 | M | yes |
| 2.7 | 18 server: `undoable`, playbook labels, `GET /labels` | C | 2.6 | M | yes |
| 2.8 | 14 phase 1: declare the fields the pages read | C | 2.7 | M | yes |
| 2.9 | 14 phase 2: typed rows for report, timeline, sessions | C | 2.8 | M | yes |
| 2.10 | 33 remove the split-layers trial. OWNER | F | 0.1 | M | yes |
| 2.11 | 33 remove the JSON-output trial. OWNER | F | 2.10 | M | yes |
| 2.12 | 17 one `read_bid` for the web job, the CLI and the rebuild script | C | 2.11 if approved, 1.10 | M | yes |
| 2.13 | 20 the ledger tells the card runner after each write | C | 2.6, 1.3, 1.4, 1.7 | M | yes |
| 2.14 | 24 first step: Bids list, briefing and Undo off the event loop; old jobs pruned | A | 2.6, 2.13 | S | yes |
| 2.15 | 8a a reading another bid uses is copied, not rewritten; RELATE compares file hashes | A | 1.2 | M | yes |

### Stage 3: web

| Step | Item | Part | Needs | Size | Done |
| --- | --- | --- | --- | --- | --- |
| 3.1 | 39 e2e: delete the screenshots spec, merge overlaps, scope locators | D | 0.5 | M | yes |
| 3.2 | D-36a dead components and helpers | D | 0.5 | S | yes |
| 3.3 | 21d one `openStream()` | D | | S | yes |
| 3.4 | 23 a chat turn reloads only what its `changed` events name | D | 3.3 | S | yes |
| 3.5 | 42 hook tests (needs the `happy-dom` answer). OWNER | D | 3.4 | M | yes |
| 3.6 | Accessibility: focus restored after the drawer and popovers | D | 3.5 | S | yes |
| 3.7 | 14 web: read the declared fields without casts | D | 2.9, 3.4 | M | yes |
| 3.8 | 18 web: labels, types and undo from the server | D | 2.7, 3.7, 3.5 | M | yes |
| 3.9 | D-36b unexport names used only in their own file | D | 3.8 | S | yes |
| 3.10 | Route-level `lazy()` (optional) | D | | S | yes |

### Stage 4: drops, structure, tests

| Step | Item | Part | Needs | Size | Done |
| --- | --- | --- | --- | --- | --- |
| 4.1 | H2, H5 two low-value tests dropped | F | | S | | yes |
| 4.2 | H3 + H4 architecture rules scan once and report all breaches in one test | F | | S | | yes |
| 4.3 | H7 kits live with their folder; matrix and team kits | F | | M | | yes |
| 4.4 | H8 one `make_ledger` | F | 4.3 | S | | yes |
| 4.5 | H9 API tests check the route; ledger rules tested once | F | 4.3 | S | | yes |
| 4.6 | 26-Also a: standard keys to `domain/keys.py` | E | 2.11 if approved | S | | yes |
| 4.7 | 32 no test-bid names in code; check over every prompt and source file | E | | S | | yes |
| 4.8 | 35 dead widget library removed | E | | S | | yes |
| 4.9 | 34 `eval matrix`, `eval outline`; broken trial scripts removed | E | 4.7 | M | | yes |
| 4.10 | 22 record and internal playbooks from the header | B | 1.7, 2.7 | S | |
| 4.11 | 21a one builder for the chat prefix | B | 1.5, 1.7 | S | |
| 4.12 | 38 steps 2 to 5: wire body, judge request, IDs pinned without the recording; Durham fixture in the current layout | F | 4.3 | M | | yes |
| 4.13 | 25 first step: the stored fact's shape written down and checked | F | 4.12 | S | | yes |
| 4.14 | 43 coverage gaps (fingerprint, Word pictures, in-turn log, CLI) | E | 1.11 | M | | yes |
| 4.15 | 43 `eval cards` then `eval home`, built and tested offline | B | 1.6, 4.9 | M | | yes |
| 4.16 | 11 tool descriptions name only offered tools. OWNER (mechanism and wording) | B | 0.6 | M | |

### Stage 5: docs

| Step | Item | Part | Needs | Size | Done |
| --- | --- | --- | --- | --- | --- |
| 5.1 | 30 README, `.env.example`, AGENTS, CHAT, DECISIONS, layout docstring | E | 4.8, and count tests last | S | | yes |
| 5.2 | 31 Ayar learns outlines; `jq` listed | E | 5.1 | M | | yes |
| 5.3 | 29 one to-do list | E | all code steps | M | | yes |
| 5.4 | 40 finished docs archived | E | 5.3 | S | | yes |

### After the owner answers

| Step | Item | Part | Done |
| --- | --- | --- | --- |
| 6.1 | E-36b old-format readers, `eval bid`, `cli.load_env` | E | |
| 6.2 | 38 steps 1, 6, 7: retire the old recordings, fresh snapshots | F | |
| 6.3 | 8b readings belong to the bid that read them | A | |
| 6.4 | 14 phase 3: stop sending undeclared fields | C | |
| 6.5 | 26 cli split (optional) | E | |
| 6.6 | 25 later phases: typed load and dump adopted boundary by boundary | F | |
| 6.7 | H7's `tests/support` package (needs `web/e2e/server.py` free) | F | |

### What fits in one day

About 75 commits, one builder at a time. At 15 to 25 minutes a step, that is two to three working days, not one.
A realistic first day is stages 0 and 1 and the start of stage 2 (steps 2.1 to 2.5): all the confirmed bugs, CI, and
the error contract. Everything after that is independent enough to stop at any step.

## What changes under you

The item sections quote the code as it was at `e247145`. By the time a step runs, earlier steps have changed it:

| File | Changed by (in order) | What a later builder finds |
| --- | --- | --- |
| `store/fs.py` | 1.2, 1.3, 1.4, 2.2 | a file lock helper; `append_jsonl` takes a batch and repairs a cut last line; a reader that reports damaged lines; `DamagedFile` raised for a damaged whole file |
| `store/results.py` | 1.2, 2.15 | index read-modify-write under the lock; `relate_again` saves a copy through `save` when another bid uses the reading |
| `ledger/service.py` | 1.3, 1.4, 1.7, 2.6, 2.7, 2.13, 4.6 | `_append` writes one batch; a method listing damaged lines; a property beside `tagging` for "own entries"; `_picks` raises `Clashing`; `undoable` computed here; public writers wear `@_writes` and `_append` sets `wrote = True`; `clean_key` imported from `domain/keys` |
| `chat/rounds.py` | 1.6, 2.13 | `_end` sets the error on `r.last`; the manual `notify_change` after a tool is gone, the `changed` event stays |
| `chat/headless.py` | 0.2, 1.3, 1.5, 1.6, 1.7, 4.11 | unused imports gone; `written` and `totals` gone; no report for turns that offer no change tool; the prefix comes from `chat/prefix.py` |
| `chat/guards.py` | 1.7, 4.10 | `made_ids` filters on the run tag; `RECORD_PLAYBOOKS` replaced by a header lookup |
| `chat/args.py`, `chat/tools_write.py` | 1.8, 4.6, 4.16 | `kind` truly required; key imports from `domain/keys`; description variants per offer |
| `llm/*.py` clients | 1.6, 1.10, 1.11 | `scripted.py` refuses a tool call with tools off; constructors require the model; usage and SDK errors go through `llm/openai_common.py` |
| `api/errors.py` | 2.1, 2.2, 2.6 | a `Refusal` response declared once; `Refused` mapped to 400 and anything else to 500; a `Clashing` handler |
| `api/app.py` | 2.1, 2.3, 2.13 | the 4XX response on the constructor; the local-only middleware; a lifespan that binds the card runner's loop |
| `api/changes.py` | 2.6, 2.7, 2.13, 2.14 | rows built in `api/feed.py`; `undoable` on each row; no manual notice; `undo` runs in a thread |
| `api/conflicts.py` | 0.2, 2.6, 2.13 | unused imports gone; the clash pre-check gone (the ledger raises); no manual notice |
| `api/wire.py` | 1.1, 1.4, 2.1, 2.7, 2.8, 2.9 | regenerate `openapi.json` and `api.gen.ts` after every one of these; never merge them by hand |
| `bid/process.py` | 2.10, 2.11, 2.15 | no layer or output options; `VERSION` instead of `version_for(...)`; `needs_relate` compares hashes |
| `cli.py` | 1.10, 2.10, 2.11, 2.12, 4.7, 4.9, 4.15 | no `--layers`/`--output` flags; `bid run` calls `read_bid`; help text without bid names; new `eval matrix`, `eval outline`, `eval cards`, `eval home` commands |
| `scripts/rebuild_bid.py` | 1.10, 2.10, 2.11, 2.12 | calls `read_bid`; no trial flags |
| `playbooks/__init__.py` | 2.7, 4.10 | both add header keys: 4.10 reuses the key list 2.7 edited |
| `web/src/api/changed.ts`, `lib/chatStream.ts` | 3.4, 3.7 | `SHOWN_IN` maps each `what` value to query kinds; event types come from the generated schema |
| `web/src/lib/changesView.ts`, `api/types.ts` | 3.2, 3.7, 3.8, 3.9 | casts gone; `canUndo` reads `undoable`; dead aliases gone |
| `tests/` helper kits | 4.3, 4.4 | `kit.py`, `homekit.py`, `briefkit.py`, `apikit_facts.py` moved into their folders; one `make_ledger` |
| `tests/fixtures/prompts/**` | 0.6, 2.10, 2.11, 4.16 | only assembled prompts are stored; trial fixtures gone |
| `.claude/skills/ayar/*.md` | most steps | citations re-pointed by each step that shifts a cited line |
| `README.md` | 0.3, 2.10, 4.9, 4.15, 5.1 | 5.1 runs last and counts tests then |
| `docs/DECISIONS.md` | 0.3, 1.6, 1.7, 1.12, 2.3, 2.10, 2.15, 4.8 | each adds a dated sub-bullet under the entry its section names; no entry is rewritten |

Hard orders (a wrong order breaks something, not just a merge):

- 2.13 (the hook) after 1.3: the new `_append` must keep the `wrote = True` line.
- 2.14 (threads) after 2.13: a write made in a worker thread reaches the card runner only through 2.13's
  `call_soon_threadsafe`.
- 3.4 (narrow reload) relies on the `changed` event keeping its shape `{"type": "changed", "what": [...]}`. Steps 1.7
  and 2.13 edit near it and must not rename a `what` value; if one does, `SHOWN_IN` in `web/src/api/changed.ts` gets
  the new name in the same commit.
- 3.7 and 3.8 (web) only after their server steps 2.8/2.9 and 2.7 and a fresh `gen:types`.
- 2.12 (`read_bid`) after 2.10/2.11 when those are approved; if they are not, 2.12 keeps the three trial keyword
  arguments as pass-throughs.
- 4.12 (Durham fixture layout) before 4.13 (the fact shape test reads the fixtures unconverted).
- 5.1 counts tests, so it runs after every step that adds or deletes tests.

## Planner's notes on single items

- **20 (the hook) is the riskiest step.** It also starts the stale-card check after matrix decisions, Overview
  changes from the chat and `apply_documents`, which do not start it today. A card is rewritten only if its answer
  hash changed, but a rewrite costs a model call. If that is not wanted, use the section's option B (one helper and a
  scan test) and drop the hook.
- **7 was corrected by its planner.** The chat's "what changed" list is right. The bugs are `made_ids` counting any
  writer, and a card's or conflict run's logged report claiming the chat's writes.
- **1 changes outcomes on purpose.** A card or a conflict run that uses every round becomes `failed` instead of
  `done`/`applied`. No local log shows this ever happening, so it should be rare.
- **16 changes status codes.** A damaged `bid.json` becomes a 500 that names the file, where it was a 400 with a raw
  parser message.
- **18 changes three labels on screen** if the server's words are used: "Decision maker" becomes "Decider or
  influencer", "Budget" becomes "Buyer budget", "Competitor" becomes "Competitor intelligence".
- **36: keep, not drop.** `Route.source "forced"` (stored, logged, read by `eval chat` and Ayar), the conflict runs
  route (DECISIONS 9.54), the four unread wire fields, `Bid.edit`, `invariants_checked`, `read_result`, the "pinned"
  card kind, the `FACT_EXTRACTOR_CHAT_PLANNING` guard (DECISIONS 9.34).
- **37 is 88 entries**, not the 75 the review estimated.
- **39**: the overlap is between `outline.spec.ts` and `outline-page.spec.ts` only.
- **D accessibility**: the outline drawer is non-modal on purpose. No `aria-modal`; focus is restored on close.

## Decisions for the owner

Each has the planner's default. A step marked OWNER above waits for its answer; everything else goes ahead.

| # | Question | Default | Blocks |
| --- | --- | --- | --- |
| D1 | Remove the two trial modes (split layers, JSON output)? | Yes, two commits | 2.10, 2.11 |
| D2 | Does the Java port read the old golden recordings? | Assume yes until told | 6.2 |
| D3 | If not: fresh snapshots from today's code, or plain deletion? | Fresh snapshots | 6.2 |
| D4 | Item 11: which mechanism (option A in Part B), and the restricted wording | Option A; wording is yours | 4.16 |
| D5 | A card that runs out of rounds: fail, or keep a partial answer? | Fail | 1.6 goes ahead with "fail" |
| D6 | Should the Bids-page chat also report running out? | Leave as is | none |
| D7 | Category names on screen: the server's words (3 labels change)? | Server's words | 2.7, 3.8 |
| D8 | Add `happy-dom` as a web dev dependency for hook tests? | Yes | 3.5 |
| D9 | A file added again while it is still uploading: skip it? | Yes | 3.5 |
| D10 | Delete `screenshots.spec.ts` instead of rewriting it? | Delete | 3.1 |
| D11 | Item 20: the hook (option A) or one helper plus a scan test (option B)? | Hook | 2.13 |
| D12 | Should matrix and Overview writes also start the stale-card check? | Yes | 2.13 |
| D13 | Origin must match Host exactly? | Yes | 2.3 |
| D14 | Name the damaged file in the 500 message? | Yes | 2.2 |
| D15 | Where `read_bid` lives: `api/reading.py` or a new layer? | `api/reading.py` | 2.12 |
| D16 | Give up reusing a reading across bids (readings belong to one bid)? | Yes | 6.3 |
| D17 | RELATE answers stored before file hashes: compare by name, or re-run (costs tokens)? | By name | 2.15 |
| D18 | A damaged results index stops reading with an error naming the file? | Yes | 1.2 |
| D19 | Damaged change-log lines shown on the Developer page? | Yes | 1.4 |
| D20 | Finished jobs kept for one hour? | Yes | 2.14 |
| D21 | Drop the old-format readers (pre-columns layout, version-1 outlines)? Ledger migration stays | Yes | 6.1 |
| D22 | Drop `eval bid` (no key file exists)? | Yes | 6.1 |
| D23 | Delete the broken `poc/outline` trial scripts? | Yes | 4.9 |
| D24 | Chat log records 0 instead of null when the API gives no cached-token count? | Yes | 1.11 |
| D25 | CI on Python 3.13 only? | Yes | 0.3 |
| D26 | A written fact schema in `domain/` now, ahead of the typed migration? | Yes | 4.13 |
| D27 | `get_values` with an unknown key: refuse the call, or return known rows plus `unknown_keys`? | Refuse | 1.9 |
| D28 | Go-ahead for the first card-eval model run (about 12 card turns) | Build offline now; run when you say | none |
| D29 | Does a place the team confirmed in the matrix bind the outline? | Not planned; needs a design | none |
| D30 | Pause outline growth until one scored live run? | Yes | none |

Owner-only housekeeping (commands are in Part E item 40): the local `runs-live*` folders, `poc/graphchat`,
`poc/unit_trial`, `.deepeval`, the two stashes, the two merged remote branches.

## Not in this plan

- Merging the card runner and the conflict runner (low priority, medium risk).
- Retrying completion and chat calls (review 2026-12-02 B9): only pictures are done here; it stays on the to-do list.
- Splitting a PDF page that is too large for one LABEL call: unproven risk, no case seen.
- Moving the HTTP code out of the `api` package: optional, pinned facade stays where it is.
- Playwright in CI: the suite needs a scripted server and one worker; not yet.
