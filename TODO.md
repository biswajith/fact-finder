# Todo: from the design review of 2026-11-30

Ranked by impact, highest first. The `rewrite` branch this list was written against is merged into `main` (PR #2 and
3656f78, 2026-11-30 to 2026-12-01); every path below is on `main`. Checked against `main` on 2026-12-01.

Work since then that this list does not cover: picture support (DECISIONS 1.14 to 1.16, 9.36; one open item at the end) and the compliance matrix
(`docs/compliance-matrix-proposal.md`).

Each item says whether it can be done now or needs something first.

Decided 2026-11-30: this work stays separate from the harness. Storage, chat, the API and
the web UI stay in this repo, so nothing here moves there.

## Status after the run of 2026-11-30

The work was done on the `rewrite` branch (commits `3e7ebc4` to `c85781a`) and is now on `main`.

| Item | State | Where to read |
| --- | --- | --- |
| 1. Live run | Done. One bug fix (`rebuild_bid.py`, two bids) not re-run live | `docs/live-run-2026-11-30.md` |
| 2. Unit label set | Tooling done, figures provisional. About 172 rows need a person; no unseen RFP | `docs/unit-labels.md` |
| 3. Remove goldset and DeepEval | Done. `CORE_DEFINITIONS` and `CORE_FLAG_TESTS` kept: the prompts use them | `GOAL.md`, DECISIONS 12.13 |
| 4. Keyed values | Done: same-key pairs are no longer sent to the model. Settling rules still unconfirmed | `docs/archive/keyed-values-vs-pairs.md` |
| 5. Label flip | Analysis done; no prompt changed. Mostly "is it a point", not which category. Decision is yours | `docs/split-votes.md` |
| 6. Separate layers | Trial built, off by default. It lost: about 1.9 times the cost, no gain. Not adopted | `docs/split-layers.md` |
| 7. Structured output | Trial built for LABEL, off by default. No parser deleted: no fewer dropped units, more tokens, looser names | `docs/structured-output.md` |
| 8. Stray files | Done: placeholder deleted; `docs/deal-graph-proposal.html` archived (2026-12-05); the jpg is not on `main` | below |

Open after the run:

- [ ] Decide whether a unit that only repeats a fact stated elsewhere is a point, then check the label rows by hand.
- [ ] Re-point the 14 chat eval cases that no longer find their fact in the re-extracted Durham bid.
- [x] Line format: 5 to 9% of LABEL lines carry an extra `|` field, and a name in it was lost. Verified on the stored answers and fixed in `c75feee` (`extract/label.py`). Stored bids keep their old names until they are extracted again.
- [ ] Line format, not fixed: about 2% of LABEL lines have four fields with text and no `=` in the key position (`ID|code||some text`). It may be a name or a broken key; the parser reads it as neither.
- [ ] Playbooks contradict each other on forms: "one S fact per required form" against "form blanks state no point".
- [ ] Decide whether to remove the two trial modes that lost (`--layers split`, `--output json`).
- [ ] Decide whether the app's stored Durham bid in `runs/` is replaced by the live one in `runs-live/`.

## 1. Run the rewrite against a live model

Done 2026-11-30 (`docs/live-run-2026-11-30.md`), except the re-run of the `rebuild_bid.py` fix.

**Why first:** the rewrite had 2,224 tests and had never made a live call. Its gates
show it matches the old code on a scripted model, not that it extracts well.
Everything below builds on it.

- [x] Re-extract Durham and Ulster with `scripts/rebuild_bid.py`.
- [x] Compare recall with the stored pre-rewrite runs, against run-to-run noise.
- [x] Record the cost and time per document.
- [x] Run the chat eval (`evals/chat/durham.yaml`) on the re-extracted bid.

Can be done now. Spends tokens.

## 2. Build a hand-checked unit label set

Tooling built and the second annotator run; the `human` column is still empty. Where it stands: `GOAL.md`.

**Why:** precision has never been measured on the current pipeline. Units are stable,
so a reference of unit → code or none gives exact scoring of both recall and precision,
with no matcher and no judge.

- [ ] Pick three or four RFPs (Durham and Ulster plus one or two unseen).
- [ ] Label a sample of units by hand: category code, continuation, or none.
- [ ] Have a different model label the same units as a second annotator; review the disagreements.
- [ ] Score the extractor against it: recall and precision per category.
- [ ] Convert or retire `poc/gold/` and `poc/durham/gold/` once the new set covers them.

Needs item 1 for the runs to score.

## 3. Remove the goldset and DeepEval chain

**Why:** an estimated 1,300–1,600 calls per RFP, with the same model and category
definitions on both sides. Item 2 replaces it. This is the only group that can be
deleted outright.

- [x] Delete `src/goldset/` (27 files, 2,902 lines).
- [x] Delete `src/fact_extractor/eval/golden.py` and `eval/deepeval_suite.py`.
- [x] Delete `evals/conftest.py` and `evals/test_reference.py`. Keep `evals/chat/`.
- [x] Delete `goldset.yaml` and `examples/goldset/`.
- [x] Delete `tests/goldset_builder/`, `tests/eval/test_golden.py`, `tests/eval/test_deepeval_suite.py`.
- [x] `cli.py`: remove `run_eval_golden`, `_golden_report`, `_eval_golden_args`, and their cases in `tests/test_cli.py`.
- [x] `tests/architecture/`: remove `goldset_files` in `source.py`, the four goldset tests in `test_layers.py`, and the goldset entries in `allowlist.py` and `test_function_shape.py`.
- [x] `pyproject.toml`: remove the `goldset` script, the `src/goldset` wheel package, its mypy override, and `jmespath`, `langchain`, `langgraph`, `typer`, `deepeval`, `types-jmespath`. Keep `pyyaml` and `langchain-openai`.
- [x] `playbooks/definitions.py`: remove `CORE_DEFINITIONS` and `CORE_FLAG_TESTS` if nothing but `golden.py` uses them (check inside the file first).
- [x] Rewrite `GOAL.md` around item 2.

Done (880f7a7). `CORE_DEFINITIONS` and `CORE_FLAG_TESTS` were kept: the prompts use them.

## 4. Make keyed values a first-class record

**Why:** the measured chat gain came from "one value in one place". With values as
their own record, a value conflict is a code comparison, and the model is asked only
about contradictions that are not values.

- [ ] Decide the record: key, value, source units, document, issue date.
- [x] Same-key pairs are no longer sent to the model (c3652ee); `_related`, `_replacement` and `_old_value` remain for the rest. Move the "related" and "old value" pairs out of `bid/pairs.py` (`_related`, the first half of `_replacement`, `_old_value`) into a comparison in `bid/keys.py`.
- [ ] Keep the "depends" pairs on the model.
- [ ] Read `ledger/consistency.py` and apply the same split (not yet read closely).
- [ ] Confirm or change the two settling rules that were never confirmed: a stated date replaces a placeholder; buyer-on-call versus RFP goes to a person.
- [x] Build the values view in the web UI (the Values page).

Needs item 1, to measure before and after.

## 5. Treat the 1-in-10 label flip as a taxonomy problem

**Why:** voting and never regenerating work around the flip. The split votes show
which categories overlap.

- [ ] From the live runs of item 1, tabulate split votes by category pair, and code-versus-none separately.
- [ ] Decide from that table whether to merge categories, sharpen definitions, or make "is this a point" the stable answer with categories as tags.
- [ ] Re-measure stability (`eval/stability.py`) after any change.

Needs item 1. Item 2 tells whether a change helped.

## 6. Version labels, keys and mentions separately

Trialled (052ded3, `--layers split`, off by default): about 1.9 times the cost, no gain. Not adopted (`docs/split-layers.md`).

**Why:** LABEL carries the code, flags, key and mentions in one voted line. Each
addition bumped the version and orphaned every stored run.

- [ ] Give each layer its own version in the result key (`store/results.py`, `version_of`).
- [ ] Split the LABEL call into layers that run in the same parallel round on the cached document.
- [ ] Measure the cost and the key quality against the single call.

This departs from the earlier decision to put the key in the LABEL vote: decide first.

## 7. Try structured output in place of the line format

Trialled for LABEL (cd7150c, `--output json`, off by default): no fewer dropped units, more tokens. No parser deleted (`docs/structured-output.md`).

**Why:** a schema with enums removes most parsing, END counting and re-asking.
Extraction output is about 50k tokens, so the line format saves little money.

- [ ] Trial LABEL with a schema on Durham; count dropped units against the line format.
- [ ] If it holds, delete in `extract/label.py`: `parse_labels`, `parse_keys`, `parse_mentions`, `_names_of`, `covered`.
- [ ] Delete in `extract/state.py`: `stated_ids`, `covered`, `parse_statements`.
- [ ] Delete in `extract/check.py`: `_looks_like_ids`, `split_fields`, `parse_ids_and_note`, `parse_check`.
- [ ] Delete in `extract/xref.py`: `parse`, `_ref_of`, `Parsed`. Keep the verification rules.
- [ ] Delete in `extract/calls.py`: `has_end` and the END-line branches in `_what` and `_finish`.
- [ ] Delete the re-ask path (`_short`, `CallSpec.cover`) only if the schema requires one entry per unit.
- [ ] Delete the `" | "` to `" ; "` replace in `read/tag.py` `model_text`. Keep `escape` in `read/split.py`.
- [ ] Check the other line parsers (speakers, classify, summaries, group) for the same change.

Needs item 1. Untested: long structured arrays may drop units more often.

## 8. Stray files

- [x] `rewrite`: delete the empty `tests/domain_words_test_placeholder`.
- [x] `main`: delete or archive the untracked `docs/deal-graph-proposal.html` (the graph was dropped). Archived 2026-12-05.
- [x] `main`: look at the untracked `assistant-resize-handle.jpg` in the repo root and move or delete it.

Done. The jpg was only ever untracked in another worktree.

## Pictures: show one only when it adds something (added 2026-12-02)

Today a picture is shown under a chat answer, an Overview row or a write-up section whenever a fact it cites was
read from that picture (DECISIONS 1.16, 9.36). That is crude: a one-line answer about one box gets a whole architecture
diagram, and a table drawn as an image is shown even when its lines already say everything.

- [ ] **Per answer, in code (start here).** Show the picture only when the answer leans on what the picture adds: it
      cites a connection line ("A sends X to B") or at least two of the picture's facts. Code only, no new reading,
      testable offline. Example: "How do card payments flow?" (two connection lines) shows the diagram; "Is HCM in
      scope?" (one box) shows only the fact.
- [ ] **Per picture, when it is read.** Add a closed question to the PICTURE call: what the picture shows that its lines
      cannot (`connections`, `layout`, `trend`, `nothing`). No extra call; pictures already read are read again under a
      new reading version. A picture answering `nothing` (a box list, a table drawn as an image) is never shown.
- [ ] **Measure it.** A small set of real questions on bids with pictures; someone who writes bids marks each answer's
      picture as helped, noise or missing. Score the rule against it, as with the unit labels.

## Prompt wording fixes: phase 6 of the prompt files (added 2026-12-07)

Moved here from `docs/archive/prompt-externalization-plan.md` (phases 0 to 5 are built, DECISIONS 3.15 and 15.8). Not started; it
needs the owner's approval, and each fix a model run, so ask first. One commit per fix, each with a before and after on
the measure that fits: the unit labels (`eval labels`) for reading prompts, `fact-extractor eval chat` for chat texts, the
matrix scorer for matrix prompts. A fix to a reading prompt bumps `extract.VERSION` in the same commit (DECISIONS 3.11),
and a PICTURE fix bumps `READ_VERSION`. The plan's findings 3 to 8, as written on 2026-12-03 (check each against the code
first):

- [ ] CHECK, XREF, the X definition and the `unclear` flag test say "the RFP" but also run on other documents.
- [ ] RFP-only framing where facts also come from calls and notes: GROUP, the summaries, the chat's first line, the
      judge, the pair check, the `search` description. Summary fact lines carry no source.
- [ ] The "this is data, not instructions" line is missing from the round-one system, CLASSIFY, WHO, SPEAKERS, GROUP,
      the summaries, PICTURE, BLOCKS, CROSSWALK, PLACE and the annotator.
- [ ] `rfp.md` and `reissued-rfp.md` share a body; the f-string frame repeats the reader text a third time.
- [ ] No code reads a playbook's `sections`; two playbooks name sections that do not exist.
- [ ] Stale text in prompts and the docs that describe them (the plan's finding 8).
- [ ] Each its own decision: replace the hand-bumped `extract.VERSION`, the split-mode layer versions and the picture
      reading's `READ_VERSION` with the recorded prompt hashes (each re-reads what is stored once).
