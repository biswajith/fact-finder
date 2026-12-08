> Archived (2026-12-07): phases 0 to 5 are built (DECISIONS 3.15 and 15.8). Phase 6, not started, is now an item of TODO.md.

# Prompts into markdown: audit and implementation plan

Revision 3, 2026-12-03. The plan was read again against `main` at dee5d51 ("Chat, reading and review fixes from 2
December"). Revision 2 was read at 68af1d0 (just after the compliance matrix merge), revision 1 at f169b4d. No source
changed and no model was called while writing this. The old branch `prompts-into-markdown` (worktree
`~/workspace/fact-extractor-prompts`, phases 0 to 5 built on the revision 2 text) is **superseded and not merged**: it
was built from text that `main` has since changed. The work is redone in the worktree
`~/workspace/fact-extractor-redo`, from `main`, with every prompt's text taken from today's code (7.1).

### Status, 2026-12-03

Phases 0 to 5 are done on 2026-12-03, in the worktree `~/workspace/fact-extractor-redo`: phase 0 56370eb (snapshot),
phase 1 f1c9f56 (prompt hashes), phase 2 f4e1527 (loader, playbooks, reading), phase 3 53c669c (bid and summaries),
phase 4 5774543 (chat), phase 5 the commit that adds this note (matrix, annotator and the final sweep). What changed from the plan:
`label-json-parts.md` was added (the JSON task's parts); `sections.md` holds one entry per summary section key;
`decisions.md` holds the decisions preamble; the chat's state message stays in code, with the customer-facing strings
(`ASK_APPROVAL`, `ASSUMING`, `CANCELLED`, `NO_PLAN`, `NOT_MADE_NOTE`). **Phase 6 (content fixes) has not started and
needs its own approval.**

### Revision 3: what changed since revision 2

The design (5.2 to 5.6) does not change. One commit, dee5d51, changed the inventory:

| Change in dee5d51 | Effect on this plan |
|---|---|
| New call: the question's parts (`chat/breakdown.py`, DECISIONS 9.25): `BREAKDOWN_SYSTEM`, `NOTE` | two chat texts; `asked_with` builds the user message from the bid's value names and the customer's earlier questions (data, stays in code) |
| New call: what a winning fact points to (`chat/winners.py`, DECISIONS 9.28): `WINNERS_SYSTEM`, `NOTE` | two chat texts; user message in code |
| New call: our plans against the buyer's rules (`bid/breaches.py`, DECISIONS 7.32): `RULES_SYSTEM`, `rules_task` | a bid prompt, asked through `CallSpec("RULES")` with its own system; its answer is stored in `answers/breaches.json` (a phase 1 row) |
| `ANSWER_NOW` (`chat/planprompts.py`, DECISIONS 9.26): the one-step answer written at once | one more planning text |
| `CHART` tool description (`chat/tooltext.py`, the `chart` tool in `tools_chart.py`) | 23 tool descriptions, not 22; `SEARCH` was reworded |
| Chat rules 17 (charts) and 18 (replaced facts); rule 3 and rule 11 reworded; `SYSTEM_PROMPT` is 13,428 characters, not 11,446 | the 16-rule wording in 4.8 and the phase 4 text is now 18 rules |
| `COMPOSE_INSTRUCTION` reworded (rule uses, what happens when a rule is broken, roles named by a fact) | size only |
| RELATE: a spoken unit is led by `(speaker, side)` (`relate.said`, `_SIDE_WORDS`); `SYSTEM` is 2,221 characters | one more variant in the snapshot: units with a speaker and each side |
| `group_task` always takes `doc_labels` (no `None` branch) | the GROUP variants in the snapshot |
| `tests/chat/test_chat_bytes.py` was deleted | the pins that remain are listed in the phase 0 section; docs that still name the file (`docs/CHAT.md` 66 and 291, `docs/DECISIONS.md` 561 and 1101) are stale |
| `llm/chat.py` repeats a runaway tool call once (DECISIONS 9.23) | no new text: the same request is sent again, so nothing to move |
| `chat/fastpath.py` | sends no text of its own (it decides whether `ANSWER_NOW` is used) |

Checked and unchanged: the playbooks and `definitions.py`, `extract/*` tasks, PICTURE, the pair check, the summaries, the
write-up, the matrix prompts, the annotator and `extract.VERSION` (`x-6`), `READ_VERSION` (`pic-3`) and the layer
versions. `eval/chat_eval.py` and the other `eval/` modules send no instructions of their own. Embeddings
(`llm/embed.py`) send no instructions.

Baseline on `main` at dee5d51: see the gate in the phase 0 report; the phase 0 commit adds 231 snapshot tests.

## 1. Goal

Every instruction written for a model lives in a markdown file next to the code that sends it. Phases 0 to 5 change
no byte sent to a model. Rewording is phase 6, kept separate and measured.

Not goals: a prompt editor, reloading without a restart, re-reading stored documents, a version number per prompt.

## 2. What changed since revision 1 (kept as it was in revision 2)

| Change on main | Effect on this plan |
|---|---|
| goldset and `eval/golden.py`, `eval/deepeval_suite.py` removed (880f7a7) | goldset's loader copy, its folder, its cache-key fix and old decision 2 are gone. Findings on goldset are dropped. |
| PICTURE: one call per picture, stored by image hash under `runs/_pictures/pic-3/` (`extract/pictures.py`) | new prompt; a stored answer that is keyed by a hand-bumped `READ_VERSION` |
| Compliance matrix: BLOCKS, CROSSWALK, PLACE (`matrix/`), answers in `answers/matrix.json` | new layer `matrix`, between `summaries` and `chat`; three prompts; three stored answers |
| Write-up: PLAN and WRITE (`summaries/writeup.py`), stored in the bid's chat folder | two prompts; a stored answer whose ID hashes its own content |
| Unit-label annotator (`eval/annotate.py`) | a system prompt and a task, written into label files |
| LABEL trial modes, off by default: `--layers split` (KEY and MENTIONS tasks) and `--output json` (`extract/label_json.py`) | more LABEL variants; split mode keeps hand-bumped layer versions (`label-1`, `key-1`, `mentions-1`) in the report |
| Chat: rules 15 (write-ups) and 16 (matrix), 5 new tool descriptions, `NOT_MADE`, matrix wording in the plan rules and the judge | more chat texts; the golden test now patches the recording for each |
| Summaries: `SHOWN_PICTURES` appended to the fixed-row systems; facts read off a picture are marked in the task | one more summary fragment |

## 3. Inventory

Paths are under `src/fact_extractor/`. Sizes are characters of the constant or the literal part of its f-string.

| Area | Prompt | Now in | Size |
|---|---|---|---|
| Reading | Round-one system of 7 playbooks (LABEL, STATE, CHECK, XREF share it) | `playbooks/*.md`, f-string in `playbooks/__init__.py` | 4,693–6,215 |
| | 15 category definitions, 5 flag tests | `playbooks/definitions.py` | 4,790 |
| | LABEL task, key rules, mention rules (each with an `alone` variant for split mode) | `extract/label.py` | about 3,000 |
| | KEY and MENTIONS tasks (split mode) | `extract/label.py`, `_layer_task` | small |
| | LABEL task for JSON output | `extract/label_json.py` | 644 |
| | STATE, CHECK, XREF tasks | `extract/state.py`, `check.py`, `xref.py` | 799 / 940 / 3,093 |
| | CLASSIFY, WHO, SPEAKERS (system and task) | `extract/classify.py`, `speakers.py` | 568–961 |
| | PICTURE system and task | `extract/pictures.py` | 1,624 + task |
| Bid | RELATE system, 7 kind lines, task wrapper | `bid/relate.py` | 2,221 + 747 |
| | GROUP system | `bid/group.py` | 1,139 |
| | Pair check: INSTRUCTIONS, DEPENDS (Decisions API) | `bid/pairs.py` | 774 / 503 |
| | RULES system (our plans against the buyer's rules) | `bid/breaches.py` | 999 |
| Summaries | Fixed-row system, KEEP_FIGURES, SHOWN_PICTURES, DATES_SYSTEM, decisions preamble | `summaries/prompt.py` | 1,108 / 239 / 314 / 1,922 |
| | Section `about` text and row guides | `summaries/sections.py` | |
| | Write-up PLAN and WRITE systems | `summaries/writeup.py` | 1,549 / 717 |
| Matrix | BLOCKS, CROSSWALK, PLACE systems | `matrix/blocks.py`, `crosswalk.py`, `places.py` | 3,276 / 1,386 / 990 |
| Chat | System prompt (18 rules and the answer form), ANSWER_FORM, COMPOSE, WRAP_UP | `chat/prompt.py` | 13,428 / 567 / 1,387 / 155 |
| | Planning texts, ANSWER_NOW, NOT_MADE, feedback judge | `chat/planprompts.py` | up to 1,718 |
| | 23 tool descriptions (CHART new) | `chat/tooltext.py` | about 10,300 |
| | Question breakdown system and note | `chat/breakdown.py` | 1,061 / 335 |
| | Winning-fact lookups system and note | `chat/winners.py` | 1,131 / 201 |
| Eval | Annotator system and task | `eval/annotate.py` | 848 / 416 |

Model-facing text that stays in code (5.4): tool errors and result notes (`chat/guards.py`, `tools_*.py`, for example
`NO_CHANGES`, `NOT_DRAFTED`, `STALE_NOTE`, `RECORDS_NOTE`, `DECIDED_NOTE`), tool argument descriptions, JSON schema field
descriptions (`label_json.py`, the PICTURE `SCHEMA`), data headers and user-message builders (matrix
`user_message`, `writer_input`, `catalogue`, `breaches.rules_task`, `breakdown.asked_with`, `winners.asked_with`), `domain/words.py` `ORIGIN_MEANING`, the judge's context framing, and
the chat strings shown to the customer and replayed as history (`ASK_APPROVAL`, `ASSUMING`, `CANCELLED`, `NO_PLAN`,
`NOT_MADE_NOTE`). Not ours: langchain's own templates.

One exception to "tool errors stay in code": the planning refusals that live in `planprompts.py` (`LAST_ROUND`,
`EXPLORE_REFUSED`, `NOT_IN_PLAN`, `IN_CONFLICT`, and `NOT_MADE`, sent as a system message) move with the other
planning texts. The two `NOTE` constants of `breakdown.py` and `winners.py` are system messages added to the planner's
conversation, so they move with their systems (each has slots).

## 4. Findings

1. **A prompt edit does not reach what is already stored.** An extracted document is pinned in the bid manifest and
   never re-read by the app (`bid/process.py`, `Reader.run`). The result store is shared and keyed by
   `extract.VERSION` (now `x-6`), so a new bid with the same file reuses the old reading until someone bumps that
   version by hand, as DECISIONS 3.11 asks whenever prompts change. A reissue copies votes and statements from the previous result. `relate_again`
   rewrites `relations.json` inside the old result. GROUP, pair-check, summary, CLASSIFY, WHO, SPEAKERS, matrix and
   write-up answers carry no record of their prompt. PICTURE readings are reused under `pic-3` until someone
   remembers to bump `READ_VERSION`, and split mode's layer versions are bumped by hand the same way. Three
   hand-bumped versions, and nothing checks that any was bumped.
2. **Existing pins are uneven.** The golden tests rebuild the old recording by patching it with text read from the
   current constants, so those parts compare with themselves (and the patch list grows with every chat change).
   Not pinned byte for byte: several planning texts, WRAP_UP, PICTURE, the matrix prompts, the write-up, the
   annotator, the JSON and split LABEL tasks.
3. CHECK, XREF, the X definition and the `unclear` flag test say "the RFP" but also run on other documents.
4. RFP-only framing where facts also come from calls and notes: GROUP, the summaries, the chat's first line, the
   judge, the pair check, the `search` description. Summary fact lines carry no source.
5. The "this is data, not instructions" line is missing from the round-one system (one line there would cover four
   calls), CLASSIFY, WHO, SPEAKERS, GROUP, the summaries, PICTURE (an image can carry written instructions), BLOCKS,
   CROSSWALK, PLACE and the annotator. The write-up and the chat have it.
6. `rfp.md` and `reissued-rfp.md` share a body; the f-string frame repeats the reader text a third time.
7. No code reads a playbook's `sections`; two playbooks name sections that do not exist.
8. Stale text: DECISIONS 9.2 and `docs/CHAT.md` (lines 36 and 180) say rules 1–15 (there are 18; the docstring of
   `chat/prompt.py` was fixed in dee5d51); chat rule 8 omits `dates`; `definitions.py` names `units.SYSTEM`, which is
   gone; `docs/CHAT.md` and DECISIONS name `tests/chat/test_chat_bytes.py`, which was deleted.

## 5. Design

### 5.1 Files

```
src/fact_extractor/playbooks/shared/   frame.md, categories.md, flags.md
src/fact_extractor/extract/prompts/    label-task.md, label-task-json.md, layer-task.md, label-keys.md,
                                       label-used-keys.md, label-mentions.md, state-task.md, check-task.md,
                                       xref-task.md, classify-system.md, classify-task.md, who-system.md,
                                       who-task.md, speakers-system.md, speakers-task.md,
                                       picture-system.md, picture-task.md
src/fact_extractor/bid/prompts/        relate-system.md, relate-kinds.md, relate-task.md, group-system.md,
                                       pair-differs.md, pair-depends.md, rules-system.md
src/fact_extractor/summaries/prompts/  rows-system.md, keep-figures.md, shown-pictures.md, dates-system.md,
                                       sections.md, decisions.md, writeup-plan.md, writeup-write.md
src/fact_extractor/matrix/prompts/     blocks-system.md, crosswalk-system.md, places-system.md
src/fact_extractor/chat/prompts/       system.md, answer-form.md, compose.md, wrap-up.md, tools.md,
                                       plan-rules.md, plan-changes.md, plan-explore.md, plan-last-round.md,
                                       plan-json.md, plan-revise.md, plan-execute.md, plan-approved.md,
                                       plan-over.md, plan-refused.md, plan-not-listed.md, plan-not-made.md,
                                       plan-in-conflict.md, feedback-setting.md, feedback.md,
                                       feedback-choices.md, plan-answer-now.md, breakdown-system.md,
                                       breakdown-note.md, winners-system.md, winners-note.md
src/fact_extractor/eval/prompts/       annotate-system.md, annotate-task.md
```

Where one rule has two wordings (key and mention rules with and without `alone`), both are entries of one sectioned
file, so the difference is visible side by side.

### 5.2 Loader

One module, `fact_extractor/text/templates.py`. The `text` layer is below every layer that needs it, `matrix`
included (`tests/architecture/source.py`, `LAYERS`).

```python
def load(package: str, path: str, *, slots: tuple[str, ...] = ()) -> str
def load_sections(package: str, path: str, *, names: tuple[str, ...],
                  slots: Mapping[str, tuple[str, ...]] | None = None) -> dict[str, str]
def fill(template: str, **values: str) -> str
```

- Read with `importlib.resources` when the module is imported, so a missing or broken file fails at startup.
- A file is the prompt byte for byte, minus exactly one final newline. No front matter, no rewrapping. Constants
  written with a backslash at the end of a line (PICTURE, the write-up systems) are one long line each in the file,
  because that is what is sent.
- A slot is `{name}` with `name` matching `[a-z_]+`. `load` raises unless the slots in the file equal the declared
  ones. JSON braces such as `{"steps": …}` or `{"title": "...", …}` do not match and are left alone.
- `fill` replaces slots in one `re.sub` pass with a function as the replacement, so braces or backslashes inside a
  value (a fact, a playbook body) are never expanded or read as escapes. It takes `str` values only and raises when
  one is missing or unused. Callers that pass numbers or JSON values to `.format` today (`explore_prompt`'s
  `rounds`, `max_steps`, `max_ids`; `IN_CONFLICT`'s conflict ID in `chat/guards.py`) wrap them in `str()`, which
  gives the same text.
- Every `.format` and chained `.replace` on a moved text becomes `fill` (one exception in 5.3). A module constant
  keeps its name and its raw slots, so `SYSTEM_PROMPT` (hashed into the chat cache key, `chat/history.py`) and
  `DEPENDS` (in a golden fixture) stay the same strings.
- Glue stays in Python: leading or trailing spaces and newlines that join fragments (`" " + CHANGES_RULE`,
  `_SETTING + "\n\n"`, COMPOSE + `" "` + ANSWER_FORM, EXPLORE + `"\n"` + plan rules, the `"\n"` before
  KEEP_FIGURES and SHOWN_PICTURES).
- Sectioned files: each entry starts with a line `## NAME`; one blank line separates entries; the entry is the lines
  in between without that separator. A missing, extra or repeated name raises. Order comes from `names` in Python,
  never from the file, because dict order reaches the model (choices, kinds, flags).

### 5.3 What stays in Python

Conditions, loops, parsing, limits, data layout, and text that is also a contract with code: `STANDARD_KEYS`, summary
row names and section keys, `CLASSIFY_FORMAT`, category codes, flag and relation names, picture `KINDS`, matrix kinds,
the JSON schemas, and the JSON shape strings the parsers expect.

Two special cases:

- `propose_json_prompt()` keeps its `.replace` of the plain JSON shape with the listed one. `plan-json.md` holds
  today's raw text, plain shape included, so the raw constant does not change. The module raises at import if the
  plain shape is not in the file, so an edit can no longer silently drop `changes`. `plan-json.md` has no slots of
  its own: the `{max_steps}` and `{max_ids}` of the joined constant come from `plan-rules.md`.
- The CLASSIFY system prompt repeats the answer format. `classify-system.md` takes it as a `{format}` slot filled
  with `CLASSIFY_FORMAT`; the bytes are the same.

### 5.4 Left in code on purpose

The texts listed under the inventory. Each is tied to the branch or data around it. Move one only if someone needs to
tune it.

### 5.5 One cost

LABEL is joined from fragments by conditions (keys on or off, known keys, split, JSON), so no one file shows what is
sent. The phase 0 snapshot is the readable view.

### 5.6 New prompts after this plan

From phase 2 on, a new prompt starts as markdown in its package's `prompts/` folder, is added to the snapshot, and
records its hash where its answer is stored (phase 1). `docs/deepeval-plan.md` (not started) would add GEval
criteria in `eval/`: they follow this rule.

## 6. Phases

Phases run in order, one commit each. Phases 0 to 5 end with the same gate (7.2).

### Phase 0: snapshot what is sent

New files, no source change:

- `tests/prompt_snapshot/build.py`: `build() -> dict[str, str]`, name to assembled text.
- `tests/prompt_snapshot/update.py`: writes the dict to `tests/fixtures/prompts/<area>/<name>.txt`, exact bytes.
- `tests/test_prompt_snapshot.py`: built equals stored, and the set of names equals the set of files.

Cover every branch that changes text. Where a text is written inline in a call, capture the request with the
scripted clients the tests already use (`ScriptedClient`, `llm.Scripted`, a fake `PictureClient`).

| Area | Variants |
|---|---|
| Playbooks | `system()` of all 7 |
| LABEL | all 7 playbooks (flags differ); keys on and off; with and without known keys; JSON task in both shapes; KEY and MENTIONS tasks |
| STATE, CHECK, XREF | both nouns for STATE |
| CLASSIFY, WHO, SPEAKERS | full request; WHO first batch and a later batch; SPEAKERS with empty and filled context |
| PICTURE | `SYSTEM`; `task_for` with and without section, alt text and neighbours; `SCHEMA` as JSON |
| RELATE | `system()` for each playbook's kinds and for all kinds; task with and without rules and a heading candidate; a call transcript whose units carry a speaker and each side (buyer, ours, unknown, the buyer's adviser, other) |
| GROUP | system; task for every category code, with all documents labelled and with one fact unlabelled |
| RULES | `RULES_SYSTEM`; `rules_task` for a fixed pair of plans and one rule |
| Pairs | both instructions filled; question keys |
| Summaries | `system_for` each of 8 sections; user message with and without decisions and with a picture fact |
| Write-up | PLAN and WRITE systems; the plan user message and the writer input for a small fixed bid |
| Matrix | the three systems; each `user_message` for a fixed small input |
| Chat | raw `SYSTEM_PROMPT`, `system_prompt()`, `state_message` with and without keyed values, `cache_key` of a fixed absolute path that is not a symlink (it calls `resolve()`), every constant of `planprompts` (`ANSWER_NOW` included), `chat/prompt.py` and `tooltext` (`CHART` included), `explore_prompt`, `propose_json_prompt`, filled EXECUTE, NOT_IN_PLAN, NOT_MADE and IN_CONFLICT, judge choices in order, and the Decisions request the judge sends |
| Breakdown, winners | `BREAKDOWN_SYSTEM` and its filled `NOTE`; what the call is shown, with no value names and no earlier questions and with both; `WINNERS_SYSTEM` and its filled `NOTE`; what the call is shown for one and for two replaced facts. The turn state is faked down to the fields `asked_with` reads |
| Tools | `PLAN_TOOL_SPECS` as JSON (it contains every spec, `chart` included) |
| Eval | annotator `system_prompt` and `task_text` for the rfp and call-transcript playbooks |

JSON snapshots keep dict order (no `sort_keys`). Done when the test passes on unchanged code and a deliberate one
character edit in each area makes it fail.

The existing pins (`tests/foundation/prompt_snapshot.json`, `tests/foundation/test_playbooks.py`,
`tests/extract/test_prompt_bytes.py`, `tests/golden/`) stay; the new snapshot adds to them and replaces none.
`tests/chat/test_chat_bytes.py` no longer exists (deleted in dee5d51), so the golden test and this snapshot are the
only byte pins of the chat texts. The snapshot run in the redo worktree has 230 entries.

### Phase 1: record which prompt gave each stored answer

Done 2026-12-03 (one commit on the redo worktree). Where the text above says a function, it is: `prompt_hashes` (pipeline),
`carried_prompts` (reissue), `reading_prompt`, `relate_prompt`, `group_prompt`, `pair_prompt`, `rules_prompt`, `summary_prompt`,
`writeup_prompt`, `classify_prompt`, `who_prompt`, `speakers_prompt`, `annotate_prompt`; the matrix hashes `SYSTEM` inline.

Record only. Nothing is re-asked, no cache key, storage key or ID changes, and a record without the field reads as
unknown.

`domain/ids.py` gets `prompt_hash(*parts: str) -> str`: the first 12 hex of SHA-256 over
`json.dumps(list(parts), ensure_ascii=False, separators=(",", ":"))` in UTF-8. Each module builds the parts by
rendering its own prompt with fixed placeholder inputs, when the answer is recorded and not at import (so a test can
patch a constant). The hash covers wording that code adds, does not depend on the document, and is unchanged by
phases 2 to 5.

| Answer | Hash of | Stored in |
|---|---|---|
| LABEL (joined, split or JSON), STATE, CHECK, XREF | system, and each task kind that ran, rendered with the run's config (keys, one dummy known key, layers, JSON shape) | new `Result.prompts: dict[str, str]` (keys `system`, `label`, `key`, `mentions`, `state`, `check`, `xref`), written to the result's `meta.json` by `Reader._save` |
| Reissue carry-over | per call, the distinct hashes of the previous result's `prompts` and its `carried_prompts` (`unknown` when it has neither) | `reissue.extract` reads `before.paths.meta` and sets `Result.carried_prompts`; `Reader._save` writes `meta.json` field `carried_prompts: dict[str, list[str]]`. Not set when nothing was carried |
| PICTURE | `SYSTEM`, a fixed task and `SCHEMA` as JSON | field `prompt` added where `PictureReader._one` writes the reading (not in `_as_json`, which cannot know it); `parse_reading` ignores it. The storage path keeps `READ_VERSION` |
| RELATE | `system(kinds)` and a one-row dummy task | `relations.json` field `prompts`: the distinct hashes that contributed (answers kept by `only` keep theirs, or `unknown`). Omitted when nothing was ever asked; `_nothing_to_ask` keeps a stored value |
| GROUP | system and an empty task for the category | each category entry of `groups.json`, field `prompt` |
| Pair check | INSTRUCTIONS or DEPENDS by reason | each answered entry of `pairs.json`, field `prompt`; none when skipped |
| Summaries | `system_for(section)` and the decisions preamble | the section record, field `prompt`; a failed call leaves the old one; a section with no facts makes no call and stores `""` |
| Write-up | PLAN_SYSTEM and WRITE_SYSTEM | field `prompt` of the stored write-up, added after `id` is computed, so the ID formula does not change. `WriteupView` forbids unknown fields (`api/wire.py`, `Wire`), so `api/chat.py` `writeup()` drops `prompt` before `model_validate`; the OpenAPI file does not change |
| RULES (our plans against the buyer's rules) | `RULES_SYSTEM` and `rules_task` of a one-plan, one-rule dummy | `answers/breaches.json`: field `prompt`, written by `breaches.check_rules` when the call answered; a kept stored answer keeps its own |
| Matrix | the step's system | `answers/matrix.json`: field `prompt` on each document's BLOCKS record and on the crosswalk record; on each row entry PLACE answered |
| CLASSIFY, WHO, SPEAKERS | system and dummy task | new `BidDocument.prompts: dict[str, str]`, read by `from_json` and written by `to_json` only when not empty (so `bid.change()` keeps it); set by `set_proposal`, `set_voices`, `set_speaker_model` only when they keep the answer |
| Annotator | `system_prompt(pb)` and a dummy task | label file metadata line `# annotator_prompt: <hash>`, set in `cli.py` `run_eval_label_annotate` next to `annotator` and `annotator_effort` |

For classify and speakers the inline task strings become small functions so they can be rendered. `report.json`,
facts, `input_hash` and the matrix `input` hash do not change. Chat replies, the add/edit consistency check and the chat's
question-breakdown (`chat/breakdown.py`) and winning-fact (`chat/winners.py`) calls are not recorded: their output is not
stored as an answer, it lives only in the session log.

`BidDocument.prompts` is an internal record. `DocumentView` passes unknown fields through (`api/wire.py`, `Open`), so
`api/views.py` `document_view` drops the key. The OpenAPI file does not change.

Tests: for each row, a changed constant gives a different stored hash; old fixtures without the field still load; the
document view has no `prompts` key; a stored picture reading without `prompt` is still reused; a write-up made by
`write_up()` is fetched through the API (`GET .../chat/writeups/{id}`) without error. The existing API test writes its
own fixture without `prompt`, so it would not catch that. The hashes are in the
phase 0 snapshot as one added entry, `hashes/all` (`tests/prompt_snapshot/build.py` `_hashes`), so phases 2 to 5 must leave every
hash unchanged. One existing assertion changes: `tests/bid/test_pairs.py` expects the keys of a stored pair answer
to be `probability`, `at`, `skipped`; answered pairs now also have `prompt`. Look for other exact-dictionary
assertions on these files (`tests/bid/test_matrix.py`, `tests/summaries/test_writeup.py`,
`tests/extract/test_picture_reading.py`) and update them in the same commit.

### Phase 2: loader, playbooks, reading

1. Write `fact_extractor/text/templates.py` with tests: slot mismatch, a value containing braces, a value containing
   a backslash, a non-`str` value, section errors, final newline.
2. Add a test that walks every `prompts/` and `shared/` folder under `src/`: LF only, exactly one final newline, no
   trailing spaces, and every file is read by some module (no orphan).
3. Move `definitions.py` text to `categories.md` and `flags.md`. Keep `CORE_DEFINITIONS`, `EXTRA_DEFINITIONS`,
   `FLAG_TESTS`, `CORE_FLAG_TESTS`, `PRECEDENCE` and `definition()` with the same names and order. Fix the stale
   `units.SYSTEM` comment while there (a comment, not a prompt).
4. Move the f-string in `Playbook.system()` to `frame.md` with slots `reads`, `body`, `categories`, `precedence`,
   `flag_tests`. The two RFP playbooks keep their own full body.
5. Move the extract texts, the JSON and split LABEL tasks and PICTURE included. `label_task`, `key_rules`,
   `mention_rules`, `key_task`, `mentions_task`, `label_task_json`, `state_task`, `CHECK_TASK`, `xref.TASK`,
   `pictures.SYSTEM` and `task_for` keep their names and signatures.
6. Add a DECISIONS entry: where prompts live, the slot rule, the recorded hashes. Check `docs/AGENTS.md` and
   `docs/CHAT.md` for text that says where a reading prompt lives, and update it.

### Phase 3: bid and summaries

Move the texts in 5.1, `RULES_SYSTEM` (`bid/breaches.py`, to `rules-system.md`) included. Keep `relate.SYSTEM`,
`relate._KIND_LINES`, `GROUP_SYSTEM`, `RULES_SYSTEM`, `INSTRUCTIONS`, `DEPENDS`, `KEEP_FIGURES`, `SHOWN_PICTURES`,
`DATES_SYSTEM`, `PLAN_SYSTEM`, `WRITE_SYSTEM` by name (tests read them).
`ask(instructions=…)` fills with `fill`. `sections.py` keeps keys, titles, codes and row names; `about` and the row
guides come from `sections.md` (names such as `buyer.about`, `buyer.Contacts`).

### Phase 4: chat

Move system, answer, planning (`ANSWER_NOW` included), judge and tool texts (`CHART` included), and the systems and
notes of `chat/breakdown.py` (`BREAKDOWN_SYSTEM`, `NOTE`) and `chat/winners.py` (`WINNERS_SYSTEM`, `NOTE`); the
`NOTE`s keep their slots (`parts`; `pairs`, `questions`) and are filled with `fill`. `tooltext.py` stays as the module of constants, loading
`tools.md`. `chat/history.py` does not change. Update `docs/CHAT.md` where it says the descriptions, rules and
planning prompts are in `tooltext.py`, `prompt.py` and `planprompts.py` (lines 33, 36, 180, 206 and the "where to
change" table at 284) to name the `chat/prompts/*.md` files. The golden test's patch helpers (`with_about`, `_with_matrix`, …)
read the constants by name and keep working.

### Phase 5: matrix and eval

Move the BLOCKS, CROSSWALK and PLACE systems (keep `SYSTEM` in each module) and the annotator texts
(`system_prompt`, `task_text` keep their signatures).

### Phase 6: content fixes (separate approval)

Findings 3 to 8, one commit each, each with a before and after on the measures the project uses now: the unit labels
(`eval labels`) for reading prompts, `fact-extractor eval chat` for chat texts, the matrix scorer for matrix prompts.
These call a model, so each needs a yes first. The snapshot and the recorded hashes change with each, on purpose.

Until a decision below changes it, DECISIONS 3.11 stands: a fix to a reading prompt (round-one system, LABEL, STATE,
CHECK, XREF) bumps `extract.VERSION` in the same commit, and a PICTURE fix bumps `READ_VERSION`.

Candidates that phase 1 makes possible, each its own decision:

- Replace the hand-bumped `extract.VERSION` rule for prompt changes with the recorded hashes in the result key (the
  version would then change only for cutting and storage). This re-reads every document once.
- Replace the hand-bumped split-mode layer versions (`LABEL_LAYER`, `KEY_LAYER`, `MENTIONS_LAYER`) with the recorded
  hashes, and delete the constants.
- Key stored picture readings by the prompt hash instead of `READ_VERSION`, so a prompt edit re-reads pictures
  without anyone remembering to bump it. This costs a re-read of every picture once.

## 7. Rules for execution

### 7.1 Where to work

All phases are done in one worktree, `~/workspace/fact-extractor-redo`, on a detached HEAD made from `main` at dee5d51,
one commit per phase, each on top of the last. Nobody edits the `main` checkout, commits to `main` or pushes from the
worktree; the coordinator checks each commit and fast-forwards `main` to it. The old branch `prompts-into-markdown`
and its worktree `~/workspace/fact-extractor-prompts` are superseded: not merged, not rebased, not deleted, and no
prompt text is copied from them (only the shape of the loader, the files and the tests may be read).

Before each phase, check the inventory again for prompts that landed on `main` meanwhile: add them to the snapshot
first, then move them in the phase for their package.

### 7.2 Gate for every phase

1. `OPENAI_API_KEY= uv run --offline pytest` passes; any failure is looked into.
2. `OPENAI_API_KEY= uv run --offline mypy` is clean.
3. The snapshot and the golden tests pass without editing a stored file, except phase 1 adding hashes and phase 6.
4. File and line citations the phase moved are updated in the same commit: `.claude/skills/ayar/*.md` (tested by
   `tests/test_ayar_citations.py`) and `docs/DECISIONS.md` source lines (not tested, so check each by hand). Cited
   files this plan edits include `bid/process.py`, `bid/manifest.py`, `bid/intake.py`, `bid/pairs.py`,
   `extract/pipeline.py`, `extract/label.py`, `extract/pictures.py`, `summaries/service.py`, `summaries/sections.py`,
   `summaries/writeup.py`, `matrix/service.py`. `.claude/skills/ayar/TICKETS.md` names `answers/breaches.json`, not a
   line of `bid/breaches.py`; grep the files a phase touches anyway.
5. The golden tests are not edited by phases 0 to 5. They are the only link to the old-code recording.
6. From phase 2 on: `OPENAI_API_KEY= uv build --wheel --offline --out-dir <scratch>` makes a wheel that lists every
   markdown file the phase added (`unzip -l`), and the modules that load them import from the wheel. Offline, the
   wheel's own files go to a scratch folder and the dependencies come from the project's venv:
   `uv pip install --offline --no-deps --target <scratch>/site <wheel>`, then
   `OPENAI_API_KEY= .venv/bin/python -c "import sys; sys.path.insert(0, '<scratch>/site'); import fact_extractor,
   fact_extractor.extract, ...; assert fact_extractor.__file__.startswith('<scratch>/site')"`. The `assert` makes
   a wheel that left out a markdown file fail instead of importing silently from `src/`.

### 7.3 Rollback

Each phase reverts alone, last first. Phase 1's extra fields are ignored by older code, with two exceptions: saving a
manifest with older code drops `BidDocument.prompts`, and older code cannot serve a write-up stored with `prompt`
(its `WriteupView` forbids the field). Reverting phase 1 therefore keeps the one line in `api/chat.py` that drops it.

## 8. Decisions for the owner

1. **Record hashes (phase 1) before the move?** Recommended: yes. Markdown invites edits, and without it nobody can
   tell which stored answers came from which wording. Showing or re-reading stale answers would be a later feature.
2. **Eval in scope?** Recommended: yes. It is two small texts, and the annotator's wording matters to the label set.
3. **Tool descriptions:** one `chat/prompts/tools.md` (recommended) or 22 files.
4. **The three phase 6 candidates** (`extract.VERSION`, layer versions, picture key): decide when phase 6 starts.

## 9. Limits

- Found by reading source; live requests were not captured.
- The LABEL trial modes are off by default; they are covered because they send prompts when used.
- The JSON schemas and field descriptions stay in Python and are only snapshotted.
- `.claude/skills/ayar` is already markdown and was not audited as a prompt.
- Prompts were not judged for quality beyond section 4.
