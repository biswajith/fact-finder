# Prompts into markdown: audit and implementation plan

Date: 2026-12-01. Read at commit f169b4d; main has since moved to 9b2c31e, which touches no prompt. No source
changed, no model called.

Baseline: at f169b4d `pytest` had 2,348 passed and 1 failed (a leftover folder), and mypy was clean. The checkout now
holds another session's uncommitted edits (`bid/process.py`, `bid/relate.py`, Ayar and DECISIONS files), which move
cited lines and fail some Ayar citation tests. Measure a fresh baseline in a clean worktree before phase 0.

## 1. Goal

Every instruction written for a model lives in a markdown file next to the code that sends it. Phases 0 to 5 change
no byte sent to a model. Rewording is phase 6, separate and measured.

Not goals: a prompt editor, reloading without a restart, re-reading stored documents, a version number per prompt.

## 2. Inventory

Only the seven playbook bodies (`playbooks/*.md`) are in markdown today. Paths are under `src/fact_extractor/` unless
they start with `goldset/`. Sizes are characters.

| Area | Prompt | Now in | Size |
|---|---|---|---|
| Reading | Round-one system, 7 playbooks (LABEL, STATE, CHECK, XREF share it) | `playbooks/*.md`, f-string in `playbooks/__init__.py` | 4,693–6,215 |
| | 15 category definitions, 5 flag tests | `playbooks/definitions.py` | |
| | LABEL task, key rules, mention rules | `extract/label.py` | 3,668 |
| | STATE, CHECK, XREF tasks | `extract/state.py`, `check.py`, `xref.py` | 826 / 940 / 3,093 |
| | CLASSIFY, WHO, SPEAKERS (system and task) | `extract/classify.py`, `speakers.py` | 786–1,390 |
| Bid | RELATE system, 7 kind lines, task wrapper | `bid/relate.py` | 2,864 |
| | GROUP system | `bid/group.py` | 1,139 |
| | Pair check: INSTRUCTIONS, DEPENDS (Decisions API) | `bid/pairs.py` | 774 / 503 |
| | Summary systems, section `about` and row guides, decisions preamble | `summaries/prompt.py`, `sections.py` | 1,639–2,159 |
| Chat | System prompt (14 rules and answer form), ANSWER_FORM, COMPOSE, WRAP_UP | `chat/prompt.py` | 10,238 |
| | Planning texts and feedback judge | `chat/planprompts.py` | up to 3,149 |
| | 17 tool descriptions | `chat/tooltext.py` | 6,470 |
| Eval | Reference template, writing rules, "same fact" criteria | `eval/golden.py`, `deepeval_suite.py` | about 4,300 |
| goldset | 7 role prompts | `goldset/prompts.py` | 424–2,220 |
| | Gate questions, agreement choices, sweep questions | `goldset/gate.py` | |
| | `query_json` tool description | `goldset/query.py` | 883 |

Model-facing text that stays in code (section 4.4): tool errors and result notes, tool argument descriptions,
structured-output field descriptions, data headers, the judge's context framing, and the four chat strings shown to
the customer and replayed as history (`ASK_APPROVAL`, `ASSUMING`, `CANCELLED`, `NO_PLAN`). Not ours: langchain's and
DeepEval's own templates. `examples/goldset/**/prompts/*.md` are inputs to goldset.

One exception to "tool errors stay in code": the planning refusals that live in `planprompts.py` (`LAST_ROUND`,
`EXPLORE_REFUSED`, `NOT_IN_PLAN`, `IN_CONFLICT`) are raised as tool errors and do move, with the other planning texts.

## 3. Findings

1. **A prompt edit does not reach what is already stored, and a version bump would not fix that.** An extracted
   document is pinned in the bid manifest and never re-read by the app (`bid/process.py`, `Reader.run`). The result
   store is shared, so a new bid with the same file reuses the old reading. A reissue copies votes and statements
   from the previous result. `relate_again` rewrites `relations.json` inside the old result. GROUP, pair-check,
   summary, CLASSIFY, WHO and SPEAKERS answers carry no version. goldset's cache key holds tool names but not the
   tool description.
2. **Existing pins are uneven.** The golden tests patch the old recording with text read from the current constants,
   so those parts compare with themselves. Not pinned: several planning texts, WRAP_UP, the eval prompts, goldset.
3. CHECK, XREF, the X definition and the `unclear` flag test say "the RFP" but also run on other documents.
4. RFP-only framing where facts also come from calls and notes: GROUP, the summaries, the chat's first line, the
   judge, the pair check, the `search` description. Summary fact lines carry no source.
5. The "this is data, not instructions" line is missing from the round-one system (one line there covers four
   calls), CLASSIFY, WHO, SPEAKERS, GROUP and goldset.
6. `rfp.md` and `reissued-rfp.md` share a body; the f-string frame repeats the reader text a third time.
7. No code reads a playbook's `sections`; two playbooks name sections that do not exist.
8. goldset's prompts are written around the example orders data.
9. Stale text: `chat/prompt.py` and DECISIONS 9.3 say rules 1–13 (there are 14); chat rule 8 omits `dates`;
   `definitions.py` names `units.SYSTEM`, which is gone.

## 4. Design

### 4.1 Files

```
src/fact_extractor/playbooks/shared/   frame.md, categories.md, flags.md
src/fact_extractor/extract/prompts/    label-task.md, label-keys.md, label-used-keys.md, label-mentions.md,
                                       state-task.md, check-task.md, xref-task.md, classify-system.md,
                                       classify-task.md, who-system.md, who-task.md, speakers-system.md,
                                       speakers-task.md
src/fact_extractor/bid/prompts/        relate-system.md, relate-kinds.md, relate-task.md, group-system.md,
                                       pair-differs.md, pair-depends.md
src/fact_extractor/summaries/prompts/  rows-system.md, keep-figures.md, dates-system.md, sections.md,
                                       decisions.md
src/fact_extractor/chat/prompts/       system.md, answer-form.md, compose.md, wrap-up.md, tools.md,
                                       plan-rules.md, plan-changes.md, plan-explore.md, plan-last-round.md,
                                       plan-json.md, plan-revise.md, plan-execute.md, plan-approved.md,
                                       plan-over.md, plan-refused.md, plan-not-listed.md,
                                       plan-in-conflict.md, feedback-setting.md, feedback.md,
                                       feedback-choices.md
src/fact_extractor/eval/prompts/       reference-template.md, reference-writing.md, same-fact.md
src/goldset/roles/                     planner.md, worker.md, solver.md, allocator.md, chunk-planner.md,
                                       adjudicator.md, reconciler.md, gate.md, query-tool.md
```

goldset's folder is not `prompts`: its CLI already uses that word for the task prompts it evaluates.

### 4.2 Loader

Two copies, because goldset imports nothing from `fact_extractor`: `fact_extractor/text/templates.py` (the `text`
layer is below every layer that needs it) and `goldset/templates.py`.

```python
def load(package: str, path: str, *, slots: tuple[str, ...] = ()) -> str
def load_sections(package: str, path: str, *, names: tuple[str, ...],
                  slots: Mapping[str, tuple[str, ...]] | None = None) -> dict[str, str]
def fill(template: str, **values: str) -> str
```

- Read with `importlib.resources` when the module is imported, so a missing or broken file fails at startup.
- A file is the prompt byte for byte, minus exactly one final newline. No front matter, no rewrapping.
- A slot is `{name}` with `name` matching `[a-z_]+`. `load` raises unless the slots in the file equal the declared
  ones. JSON braces such as `{"steps": …}` do not match and are left alone.
- `fill` replaces slots in one regex pass, so braces inside a value (a fact, a playbook body) are never expanded. It
  raises when a value is missing or unused.
- Every `.format` and chained `.replace` on a moved text becomes `fill` (one exception in 4.3). A module constant keeps its name and keeps
  its raw slots, so `SYSTEM_PROMPT` (hashed into the chat cache key) and `DEPENDS` (in a golden fixture) are the
  same strings as today.
- Glue stays in Python: leading or trailing spaces and newlines that join fragments (`" " + CHANGES_RULE`,
  `_SETTING + "\n\n"`, COMPOSE + `" "` + ANSWER_FORM, EXPLORE + `"\n"` + plan rules).
- Sectioned files: each entry starts with a line `## NAME`; one blank line separates entries; the entry is the lines
  in between without that separator. A missing, extra or repeated name raises. Order comes from `names` in Python,
  never from the file, because dict order reaches the model (choices, kinds, flags).

### 4.3 What stays in Python

Conditions, loops, parsing, limits, data layout, and text that is also a contract with code: `STANDARD_KEYS`, summary
row names and section keys, `CLASSIFY_FORMAT`, category codes, flag and relation names, the JSON shape strings the
parser expects.

Two special cases:

- `propose_json_prompt()` keeps its `.replace` of the plain JSON shape with the listed one. `plan-json.md` holds
  today's raw text, plain shape included, so the raw constant does not change. The module raises at import if the
  plain shape is not in the file, so an edit can no longer silently drop `changes`. `plan-json.md` has no slots of
  its own: the `{max_steps}` and `{max_ids}` of the joined constant come from `plan-rules.md`.
- The CLASSIFY system prompt repeats the answer format. `classify-system.md` takes it as a `{format}` slot filled
  with `CLASSIFY_FORMAT`; the bytes are the same.

### 4.4 Left in code on purpose

The texts listed under the inventory table. Each is tied to the branch around it. Move one only if someone needs to
tune it.

### 4.5 One cost

LABEL is joined from fragments by conditions, so no one file shows what is sent. The phase 0 snapshot is the
readable view.

## 5. Phases

Phases run in order, one commit each, except phase 1, which has two. Phases 0 to 5 end with the same gate (6.2).

### Phase 0: snapshot what is sent

New files, no source change:

- `tests/prompt_snapshot/build.py`: `build() -> dict[str, str]`, name to assembled text.
- `tests/prompt_snapshot/update.py`: writes the dict to `tests/fixtures/prompts/<area>/<name>.txt`, exact bytes.
- `tests/test_prompt_snapshot.py`: built equals stored, and the set of names equals the set of files.

Cover every branch that changes text. Where a text is written inline in a call, capture the request with the
scripted client the tests already use.

| Area | Variants |
|---|---|
| Playbooks | `system()` of all 7 |
| LABEL | all 7 playbooks (flags differ), keys on and off, with and without known keys |
| STATE, CHECK, XREF | both nouns for STATE |
| CLASSIFY, WHO, SPEAKERS | full request; WHO first batch and a later batch; SPEAKERS with empty and filled context |
| RELATE | `system()` for each playbook's kinds and for all kinds; task with and without rules and a heading candidate |
| GROUP | system; task for every category code, with and without document labels |
| Pairs | both instructions filled; question keys |
| Summaries | `system_for` each of 8 sections; user message with and without decisions |
| Chat | raw `SYSTEM_PROMPT`, `system_prompt()`, `state_message` with and without keyed values, `cache_key` of a fixed path, every constant of `planprompts` and `chat/prompt.py`, `explore_prompt`, `propose_json_prompt`, filled EXECUTE, NOT_IN_PLAN and IN_CONFLICT, judge choices in order |
| Tools | `PLAN_TOOL_SPECS` as JSON (it contains every spec) |
| Eval | `prompt_text(code, 30)` for each code; `SAME_FACT_CRITERIA` |
| goldset | each role filled; `questions_for` with every optional question on; both `sweep_question` branches; `TOOL_DOC`; JSON schema of each model-facing class |

JSON snapshots keep dict order (no `sort_keys`). Done when the test passes on unchanged code and a deliberate one
character edit in each area makes it fail.

The existing pins (`tests/foundation/prompt_snapshot.json`, `tests/foundation/test_playbooks.py`,
`tests/extract/test_prompt_bytes.py`, `tests/chat/test_chat_bytes.py`, `tests/golden/`) stay as they are; the new
snapshot adds to them and replaces none.

### Phase 1: record which prompt gave each stored answer

Record only. Nothing is re-asked, no key or ID changes, a record without the field reads as unknown.

`domain/ids.py` gets `prompt_hash(*parts: str) -> str`: the first 12 hex of SHA-256 over
`json.dumps(list(parts), ensure_ascii=False, separators=(",", ":"))` in UTF-8. Each module builds the parts by
rendering its own prompt with fixed placeholder inputs, when the answer is recorded and not at import (so a test can
patch a constant). The hash covers wording that code adds, does not depend on the document, and is unchanged by
phases 2 to 5.

| Answer | Hash of | Stored in |
|---|---|---|
| LABEL, STATE, CHECK, XREF | system, and each task that ran (label with keys per config and one dummy known key) | new `Result.prompts`, written to the result's `meta.json` by `Reader._save` |
| Reissue carry-over | per call, the distinct hashes of the previous result's `prompts` and its `carried_prompts` (`unknown` when it has neither) | `reissue.extract` reads `before.paths.meta` and sets `Result.carried_prompts`; `Reader._save` writes `meta.json` field `carried_prompts: dict[str, list[str]]`. Not set when there was nothing to carry |
| RELATE | `system(kinds)` and a one-row dummy task | `relations.json` field `prompts`: the distinct hashes that contributed (stored answers kept by `only` keep theirs, or `unknown`). Omitted when nothing was ever asked; `_nothing_to_ask` keeps a stored value |
| GROUP | system and an empty task for the category | each category entry of `groups.json`, field `prompt` |
| Pair check | INSTRUCTIONS or DEPENDS by reason | each answered entry of `pairs.json`, field `prompt`; none when skipped |
| Summaries | `system_for(section)` and the decisions preamble | the section record, field `prompt`; a failed call leaves the old one; a section with no facts makes no call and stores `""` |
| CLASSIFY, WHO, SPEAKERS | system and dummy task | new `BidDocument.prompts: dict[str, str]`, written to the manifest only when not empty; set by `set_proposal`, `set_voices`, `set_speaker_model` only when they keep the answer |

For classify and speakers the inline task strings become small functions so they can be rendered. `report.json`,
facts and `input_hash` do not change. Chat replies and the add/edit consistency check are not recorded.

`BidDocument.prompts` is an internal record. `DocumentView` passes unknown fields through (`api/wire.py`, `Open`), so
`api/views.py` `document_view` drops the key. The OpenAPI file does not change.

Tests: for each row, a changed constant gives a different stored hash; old fixtures without the field still load; the
document view has no `prompts` key. Add the hashes themselves to the phase 0 snapshot. One existing assertion changes:
`tests/bid/test_pairs.py` expects the keys of a stored pair answer to be `probability`, `at`, `skipped`; answered pairs
now also have `prompt`. `tests/bid/test_relate.py`'s exact no-call dictionary stays valid.

Same phase, separate commit (decision 7.2): add each tool's description to goldset's agent cache key
(`goldset/brain.py`, `CachedBrain.agent`). Effect: a resumed run folder asks its JSON-source worker, solver and
adjudicator calls again.

### Phase 2: loader, playbooks, reading

1. Write `fact_extractor/text/templates.py` with tests: slot mismatch, value containing braces, section errors, final
   newline.
2. Add a test that walks every `prompts/`, `shared/` and `roles/` folder under `src/` (not `examples/`): LF only, exactly one final newline, no
   trailing spaces, and every file is read by some module (no orphan).
3. Move `definitions.py` text to `categories.md` and `flags.md`. Keep `CORE_DEFINITIONS`, `EXTRA_DEFINITIONS`,
   `FLAG_TESTS`, `CORE_FLAG_TESTS`, `PRECEDENCE` and `definition()` with the same names and order.
4. Move the f-string in `Playbook.system()` to `frame.md` with slots `reads`, `body`, `categories`, `precedence`,
   `flag_tests`. The two RFP playbooks keep their own full body.
5. Move the extract texts. `label_task`, `key_rules`, `mention_rules`, `state_task`, `CHECK_TASK`, `xref.TASK` keep
   their signatures.
6. Add a DECISIONS entry: where prompts live, the slot rule, the recorded hashes.

The package check in 6.2 starts here.

### Phase 3: bid and summaries

Move the texts in 4.1. Keep `relate.SYSTEM`, `relate._KIND_LINES`, `GROUP_SYSTEM`, `INSTRUCTIONS`, `DEPENDS`,
`KEEP_FIGURES`, `DATES_SYSTEM` by name (tests read them). `ask(instructions=…)` fills with `fill`. `sections.py`
keeps keys, titles, codes and row names; `about` and the row guides come from `sections.md` (names such as
`buyer.about`, `buyer.Contacts`).

### Phase 4: chat

Move system, answer, planning, judge and tool texts. `tooltext.py` stays as the module of constants, loading
`tools.md`. `chat/history.py` does not change.

### Phase 5: eval and goldset

Eval: template, writing rules, same-fact criteria. `eval/golden.py` still reads two sections of the rfp body by
title. goldset: write `goldset/templates.py` with the same tests, move roles, gate texts and `TOOL_DOC`, delete
`goldset/prompts.py`, extend the orphan test to `roles/`.

### Phase 6: content fixes (separate approval)

Findings 3 to 9, one commit each, each with a before and after (`fact-extractor eval chat`, reference scoring). These
call a model, so each needs a yes first. The snapshot and the recorded hashes change with each, on purpose.

## 6. Rules for execution

### 6.1 A shared checkout

Other sessions edit this folder. Do each phase in a separate git worktree of `main`, run the gate there, then put the
commit on `main` as usual and push. Stage files by name. Before putting a commit on `main`, check that no file it
touches has uncommitted edits in the main checkout; if one has, stop and ask. Do not delete other work's leftovers.
At the time of writing there are uncommitted edits in `bid/process.py`, `bid/relate.py`, `tests/bid/test_relate.py`,
the Ayar `EXPECTED.md` and `TICKETS.md`, and `docs/DECISIONS.md`: phases 1 and 3 edit some of these, and any phase
may need to update the citation files.

If new prompts land first (the compliance matrix plan adds a model call), add them to the snapshot and move them in
the phase for their package. After phase 2, a new prompt starts as markdown.

### 6.2 Gate for every phase

1. `OPENAI_API_KEY= uv run --offline pytest` passes; any failure is looked into.
2. `OPENAI_API_KEY= uv run --offline mypy` is clean.
3. The snapshot and the golden tests pass without editing a stored file, except phase 1 adding hashes and phase 6.
4. File and line citations the phase moved are updated in the same commit: `.claude/skills/ayar/*.md` (tested by
   `tests/test_ayar_citations.py`) and `docs/DECISIONS.md` source lines (not tested, so check each by hand). Cited
   files this plan edits include `bid/process.py`, `bid/manifest.py`, `bid/intake.py`, `bid/pairs.py`,
   `extract/pipeline.py`, `extract/label.py`, `summaries/service.py`, `summaries/sections.py`.
5. The golden tests are not edited. They are the only link to the old-code recording.
6. From phase 2 on: `OPENAI_API_KEY= uv build --wheel --offline` makes a wheel that lists every markdown file the
   phase added, and a fresh non-editable install of it imports the modules that load them.

### 6.3 Rollback

Each phase reverts alone, last first. Phase 1's extra fields are ignored by older code, except that saving a manifest
with older code drops `BidDocument.prompts`.

## 7. Decisions for the owner

1. **Record hashes (phase 1) before the move?** Recommended: yes. Markdown invites edits, and without it nobody can
   tell which stored answers came from which wording. Showing or re-reading stale answers would be a later feature.
2. **goldset cache key.** Recommended: include the tool description, accepting the one-time cost in phase 1.
3. **Eval and goldset in scope?** Recommended: yes. Without phase 5 about a dozen prompts stay in Python.
4. **Tool descriptions:** one `chat/prompts/tools.md` (recommended) or 17 files.

## 8. Limits

- Found by reading source; live requests were not captured.
- Not verified: whether DeepEval's result cache notices a changed criteria string. The reviewer built the wheel
  offline; it holds the playbook markdown.
- `.claude/skills/ayar` is already markdown and was not audited as a prompt.
- Prompts were not judged for quality beyond section 3.
