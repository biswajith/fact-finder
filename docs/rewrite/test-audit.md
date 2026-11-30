# Test audit: old tests vs rewrite

Independent audit (step 09, item 4). Old tests from `main`, new tests on `rewrite`. Goldset excluded. Counts are by behavioural assertion group (parametrized cases once; the server/api and part of the chat tables count one per test function), so totals are approximate. Each part was audited by a separate reviewer reading old and new side by side.

Classes: covered, covered-by-golden (fixture actually exercises the case), dropped-justified (PLAN/DECISIONS), dropped-gap.

## Final pass (gaps closed)

No gap is open. Of the 42 gap entries below (the 84 assertion groups of the first audit), 32 are restored with a new test, 1 is fixed and restored (the issue order now puts a confirmed document that the order does not name last), and 9 are dropped-justified (the approved mocks or the server's rule no longer have the behaviour). The precedence editor, a lost feature, is back in the review step. Each entry ends with a `Resolved:` line. No restored test found a bug in the server code. The summary table below and the ranked list are the first audit's, kept as found.

## Result (first audit)

853 assertion groups: 661 covered, 9 covered-by-golden, 100 dropped-justified, 84 dropped-gap (35 of those are one file, test_normalize, counted per assertion; they are 7 missing tests). No HIGH gaps. No gap is in ledger replay, IDs (one MED: user-fact ID format), conflict resolution (one MED: REPLACES rejection) or chat approval.

Ranked gaps:
1. MED test_bid_e2e:363-373: rejecting a REPLACES relation drops the pair-derived "old value elsewhere" conflicts; undo brings them back. Untested.
2. MED test_web_workspace:166-178: user-fact ID format (`u_` + 10 hex) not pinned.
3. MED test_normalize (7 tests, :4 :12 :18 :26 :39 :52 :64): no test_normalize exists in the new tree. The old file passes unchanged against the new text/normalize.py, so it can be restored as is.
4. MED (frontend) bid.test.ts showPrecedence: the new UI has no precedence-order editor; the API accepts `precedence`.
5. MED (frontend) intake.test.ts: a call with unread speakers used to pass the wizard; now blocked by `speakers_confirmed` in intakeView.callsOpen. Check it is intended.
6. LOW test_cutters (6: form_of, wrapped transcript lines, nested JSON, docx plain_text, xlsx sheet labels, stored-units rebuild of the tagged document), test_units (--refresh message), test_golden (3 old CLI tests), test_bid:375-384 (document_order with mixed doc_no), chat (3: request options with default/empty tools, include_usage and cached count, edit of a record with no plan), test_web_summaries:108 (reading a stored section writes nothing).
7. LOW frontend helpers with no new test or no new UI (chatLog grouping and totals, factsQuery filters, label helpers, agoLabel and suggestions, openConflictCount, unverifiedNote): see the Gaps section.

## Summary
| old file | assertions | covered | golden | justified | gaps |
|---|---|---|---|---|---|
| tests/test_units.py | 54 | 46 | 0 | 6 | 2 |
| tests/test_validate.py | 25 | 14 | 0 | 11 | 0 |
| tests/test_tagging.py | 10 | 6 | 4 | 0 | 0 |
| tests/test_normalize.py | 36 | 1 | 0 | 0 | 35 |
| tests/test_cutters.py | 15 | 3 | 4 | 0 | 8 |
| tests/test_classify.py | 13 | 13 | 0 | 0 | 0 |
| tests/test_speakers.py | 13 | 13 | 0 | 0 | 0 |
| tests/test_xref.py | 41 | 41 | 0 | 0 | 0 |
| tests/test_playbooks.py | 16 | 15 | 0 | 1 | 0 |
| tests/test_golden.py | 26 | 22 | 0 | 1 | 3 |
| tests/test_bid.py | 23 | 21 | 0 | 1 | 1 |
| tests/test_bid_e2e.py | 20 | 17 | 1 | 1 | 1 |
| tests/test_bidgroup.py | 20 | 19 | 0 | 1 | 0 |
| tests/test_ladder.py | 16 | 16 | 0 | 0 | 0 |
| tests/test_reissue.py | 8 | 8 | 0 | 0 | 0 |
| tests/test_relate.py | 18 | 16 | 0 | 2 | 0 |
| tests/test_web_workspace.py | 37 | 35 | 0 | 1 | 1 |
| tests/test_web_consistency.py | 11 | 11 | 0 | 0 | 0 |
| tests/test_web_agent.py | 61 | 60 | 0 | 0 | 1 |
| tests/test_web_planning.py | 57 | 43 | 0 | 13 | 1 |
| tests/test_web_points.py | 13 | 13 | 0 | 0 | 0 |
| tests/test_web_chatlog.py | 10 | 9 | 0 | 0 | 1 |
| tests/test_chateval.py | 11 | 11 | 0 | 0 | 0 |
| tests/test_judge.py | 7 | 0 | 0 | 7 | 0 |
| tests/test_web_bids.py | 24 | 20 | 0 | 4 | 0 |
| tests/test_web_server.py | 25 | 19 | 0 | 6 | 0 |
| tests/test_web_runs.py | 19 | 12 | 0 | 7 | 0 |
| tests/test_web_parity.py | 26 | 12 | 0 | 14 | 0 |
| tests/test_web_summaries.py | 22 | 21 | 0 | 1 | 1 (LOW) |
| tests/test_api.py | 12 | 12 | 0 | 0 | 0 |
| tests/test_cli.py | 1 | 1 | 0 | 0 | 0 |
| tests/conftest.py | 4 | 4 | 0 | 0 | 0 |
| tests/test_bideval.py | 16 | 16 | 0 | 0 | 0 |
| tests/test_evalsuite.py | 22 | 14 | 0 | 8 | 0 |
| tests/test_precision.py | 10 | 0 | 0 | 10 | 0 |
| tests/test_stability.py | 5 | 5 | 0 | 0 | 0 |
| web/src/bid.test.ts | 9 | 2 | 0 | 0 | 7 |
| web/src/bidView.test.ts | 15 | 11 | 0 | 1 | 3 |
| web/src/changesView.test.ts | 4 | 4 | 0 | 0 | 0 |
| web/src/chatBlocks.test.ts | 15 | 15 | 0 | 0 | 0 |
| web/src/chatLog.test.ts | 6 | 0 | 0 | 0 | 6 |
| web/src/chatWidth.test.ts | 3 | 3 | 0 | 0 | 0 |
| web/src/factTokens.test.ts | 9 | 9 | 0 | 0 | 0 |
| web/src/factsQuery.test.ts | 10 | 6 | 0 | 0 | 4 |
| web/src/intake.test.ts | 22 | 16 | 0 | 1 | 5 |
| web/src/overviewView.test.ts | 8 | 1 | 0 | 3 | 4 |
| web/src/sse.test.ts | 5 | 5 | 0 | 0 | 0 |

## Gaps (all parts)
### tests/test_normalize.py:4 [MED]
Dates and times normalise ("5 PM" = "17:00", "2027-03-04" missing from a source saying March 3, `values("3rd of March 2027")`). New owner: src/fact_extractor/text/normalize.py: `values`, `missing_values`. The plan (steps/02-foundation.md:51) says "normalize.py, whole, with test_normalize.py", but no new test file exists (tests/test_normalize.py was deleted and nothing replaced it). Still true in new code? Yes, the old test passes unchanged against the new module (7 passed). The module was refactored (months.py split, number-word run helpers), so it needs its tests back. Suggested test: restore the file as tests/foundation/test_normalize.py (import from fact_extractor.text.normalize).
Resolved: restored (tests/foundation/test_normalize.py:4).

### tests/test_normalize.py:12 [MED]
Money and scale ($1.2 million = $1,200,000; "1200000 USD"; a wrong amount is reported as missing). Owner: text/normalize.py `_num`/`values`. Still true? Yes. Suggested test: port test_money_and_scale.
Resolved: restored (tests/foundation/test_normalize.py:12).

### tests/test_normalize.py:18 [MED]
Number words, section numbers, "24/7", "99.9%" vs "99.90%" all match their source. Owner: text/normalize.py. Still true? Yes. Suggested test: port test_number_words_and_sections.
Resolved: restored (tests/foundation/test_normalize.py:18).

### tests/test_normalize.py:26 [MED]
Glued PDF text from real RFPs ("LastdateforSubmittingQuestions", "May10 2024", "afterMay 24") still supports the figure. This is the measured fix for the Durham/Ulster text. Owner: text/normalize.py `unglue`/`missing_values`. Still true? Yes. Suggested test: port test_glued_pdf_text.
Resolved: restored (tests/foundation/test_normalize.py:26).

### tests/test_normalize.py:39 [MED]
Glued text still catches wrong values (wrong date, wrong time, "45 days" vs "30 days"), the Ulster schedule cell, a form blank "___2.", and "$10,000" vs "$10k". Owner: text/normalize.py. Still true? Yes. Suggested test: port test_glued_text_still_catches_wrong_values. This is the guard against a fact showing a model-written wrong figure.
Resolved: restored (tests/foundation/test_normalize.py:39).

### tests/test_normalize.py:52 [MED]
Spelled-out numbers in sources (ninety-five thousand, two million five hundred thousand, "a million dollar") equal the digit forms, and words that only sit side by side are not one number ("three and two" is not 32). Owner: text/normalize.py `_spelled`/`_run_total`/`_close`. These helpers were rewritten (new `_run_total`, `_close`, `_is_unit_word`, `_step`, `_clashes`), so this is the most refactored code with no test. Still true? Yes (old test passes). Suggested test: port test_spelled_out_numbers_in_sources.
Resolved: restored (tests/foundation/test_normalize.py:52).

### tests/test_normalize.py:64 [MED]
A date written without its year in the source supports the full date, but the month and day must still match, and a full date is not loosened. Owner: text/normalize.py. Only the first assertion (line 65) is covered, by tests/extract/test_state.py:34-40. Still true? Yes. Suggested test: port the rest of test_a_date_written_without_its_year_supports_the_full_date (lines 66-73).
Resolved: restored (tests/foundation/test_normalize.py:64).

### tests/test_cutters.py:23 [LOW]
`form_of` is decided by the file format only (extension, `%PDF` magic for an unknown extension, .docx/.csv/.xlsx/.json/.md/.txt). `read` of a PDF as source units raises ValueError. Owner: src/fact_extractor/read/files.py `form_of`, `source_units`. Only .md is touched, by tests/foundation/test_read.py:91. Still true? Yes: `pdf pdf word sheet json text text`, and `source_units(b"%PDF-1.7","a.pdf")` raises ValueError. Suggested test: parametrised `form_of` table plus `pytest.raises(ValueError)` for a PDF in `source_units`.
Resolved: restored (tests/foundation/test_read.py:163).

### tests/test_cutters.py:33 [LOW]
In a transcript, lines that each say something stay apart and a wrapped line is joined ("Bo Kim: Thanks for\ncoming. Bye." gives two units). Owner: read/notes.py or read/files.py. Real call .txt files are in the golden tagging fixture, but this wrap case is not shown to be there. Still true? Yes, it gives `['Ann Lee: Hello all', 'Bo Kim: Thanks for coming.', 'Bye.']`. Suggested test: `source_units(b"Ann Lee: Hello all\nBo Kim: Thanks for\ncoming. Bye.\n","call.txt")` texts.
Resolved: restored (tests/foundation/test_read.py:172).

### tests/test_cutters.py:38 [LOW]
Any JSON is read as its text whatever the keys (nested dict/list gives "x y, z"), and non-JSON bytes in a .json file fall back to plain text. Owner: read/notes.py `read_json`. Gong export is golden-covered; test_read.py:134 covers one record shape only. Still true? Yes (`['x y, z']`, `['not json at all']`). Suggested test: those two inputs through `read_bytes`.
Resolved: restored (tests/foundation/test_read.py:177).

### tests/test_cutters.py:64 [LOW]
`plain_text` of a .docx contains its sentences (used for classify and speakers). Owner: read/files.py `plain_text`. test_read.py:139 only tests .md and a broken PDF. Still true? Yes. Suggested test: `plain_text(word_bytes, "rfp.docx", words=20)` contains "Proposals are due March 3, 2027."
Resolved: restored (tests/foundation/test_read.py:182).

### tests/test_cutters.py:157 [LOW]
An xlsx with two sheets gives one page per sheet, with the sheet name as the page label. Owner: read/sheet.py `cut_sheet`. test_read.py:100-114 uses one sheet only. Still true? Yes: `('Year: 2027 | Fee: 36000',1,'Pricing')` and `('Clause: Term | Text: Three years',2,'Terms')`. Suggested test: two-sheet workbook, assert page and label per row.
Resolved: restored (tests/foundation/test_read.py:193).

### tests/test_cutters.py:178 [LOW]
Stored units rebuild the tagged document exactly (tagged text, page count, anchors and their order, speaker and side kept); a missing folder gives None. Owner: src/fact_extractor/store/documents.py `unit_rows`/`tagged_from_rows`/`load_tagged`. No direct test. It is exercised indirectly: tests/bid/test_process.py:90 checks the stored side values, and tests/bid/test_reissue.py:84-87 uses `saved.tagged()`. Still true? Not re-run, the code looks equivalent. Suggested test: `tagged_from_rows(unit_rows(doc), id)` equals the original `text`/`anchors`/`pages`, and `load_tagged` of a missing folder is None.
Resolved: restored (tests/foundation/test_store.py:227).

### tests/test_units.py:298 [LOW]
`extract FILE --refresh` extracts again (a second model client is made) and prints the comparison "facts the same". Owner: src/fact_extractor/cli.py `run_extract`. tests/test_cli.py:119-132 covers the first run and the stored-result run, but not `--refresh`. Still true? Yes, cli.py:136-148 handles `--refresh` and prints "facts the same". Suggested test: a third `run("extract", ..., "--refresh")`, assert one more client was made and stderr has "facts the same".
Resolved: restored (tests/test_cli.py:133, the --refresh call inside the extract test).

### tests/test_units.py:178 [LOW]
Units saved with a result are loaded back to an identical tagged document (the ResultStore `load_document` round trip, including a non-PDF source written as source.json). Owner: same as the :178 gap in test_cutters (store/documents.py). foundation/test_store.py:141 round-trips a PDF source and facts, and `source_file_name`. Still true? Yes, indirectly. Suggested test: the same units round-trip test, with the unit rows saved through `ResultStore.save(documents={"units": ...})`.
Resolved: restored (tests/foundation/test_store.py:227, through ResultStore.save and load_tagged).

### tests/test_golden.py:345 [LOW]
`golden` command without the evals extra exits 1 and says "uv sync --extra evals" and names langgraph. Owner: cli.py `run_eval_golden` calling `golden.missing_dependency`. test_cli.py:173 only checks the missing-key path. Still true? Yes (cli.py:454-455). Suggested test: monkeypatch `golden.missing_dependency` to return "langgraph", assert exit 1 and the message.
Resolved: restored (tests/test_cli.py:197).

### tests/test_golden.py:363 [LOW]
`golden` prints the counts, "checked sample", coverage percentages, refused lines and the next score command, and passes `codes`/`cases`/`config`/`doc_id`/`out` through. Owner: cli.py `run_eval_golden` and `_golden_report`. Still true? Yes (cli.py:464-478; the "Next:" text now says `eval score`). Suggested test: fake `golden.build`, assert the output lines and the arguments seen.
Resolved: restored (tests/test_cli.py:206).

### tests/test_golden.py:385 [LOW]
`golden --codes RQ` exits 2 with a message that names Q. Owner: cli.py:458-461. The service-level refusal is covered (eval/test_golden.py:411), the CLI exit code is not. Still true? Yes. Suggested test: `run("eval","golden","f.pdf","--codes","RQ")` returns 2 with "Q" in stderr (with the missing-extra and key checks patched out).
Resolved: restored (tests/test_cli.py:223).

### tests/test_bid_e2e.py:363-373 [MED]
After the user rejects the due-date REPLACES relation, the pair-derived "old value elsewhere" conflicts vanish (nothing changed the date any more), and undo brings both back (2 open).
New owner: bid/build.py `_apply_relations` (reads rejected ids from the live log, so the ladder skips the relation) then `_apply_answers` (`pairs.settle(pairs.pairs(built.facts), ...)`); ledger/service.py `reject_relation` / `undo` rebuild.
Still true in new code? Yes by reading: pairs are derived from the facts after the ladder, so a rejected relation leaves no replaced fact and no pair. No test asserts it. tests/bid/test_relate.py:241 only checks the fact flags, and tests/api/test_api_relations.py:98 only checks facts.
Suggested test: in test_pairs.py, build a bid with stored pair answers (make_bid), reject the REPLACES relation through Ledger, and assert conflicts.json has no "old value elsewhere" entry; undo it and assert both are back.
Resolved: restored (tests/bid/test_pairs.py:210, through process.settle and Ledger.reject_relation/undo; the fixture has one old-value-elsewhere conflict, the old e2e had two).

### tests/test_bid.py:375-384 [LOW]
`document_order` with a mix of records with and without `doc_no` (doc_no 5 and 7 on two records) puts the records with no doc_no first, then the documents in order of appearance.
New owner: ledger/records.py `document_order`. test_listing.py:68 and :78 cover the no-doc_no case and the all-doc_no case separately, not the mix.
Still true? Yes: records with no `doc_no` get document place 0, so they sort first, which is what the old assertion expected.
Suggested test: add to test_listing.py `texts(document_order(recs))` with doc_no set on two of four records, expecting ["c","none","b","a"] as in the old test.
Resolved: restored (tests/ledger/test_listing.py:84).

### tests/test_web_workspace.py:166-178 [MED]
A user-added fact gets an ID of the form `u_` plus 10 hex characters (12 characters); replaying the same log gives the same ID.
New owner: ledger/service.py `Ledger.add` (`entries.new_id("u_", 10)`). test_replay.py:72 uses a fixed ID "u_0123456789", and chat/test_chat_loop.py:277 only checks `startswith("u_")`. The ID golden fixture (ids.json) has no user-fact ID.
Still true? Yes by reading (`new_id("u_", 10)`); replay uses the logged `fact_id`, so it is stable.
Suggested test: in test_ledger_service.py, `f = ws.add({...})`; assert `re.fullmatch(r"u_[0-9a-f]{10}", f["fact_id"])` and that `replay` of the log gives the same ID.
Resolved: restored (tests/ledger/test_ledger_service.py:329).

### tests/test_web_agent.py:447-466 [LOW]
Asserted the OpenAI chat request: with allow_tools=False the tools are kept and tool_choice is "none"; with the default call tools are sent and tool_choice is absent; with an empty tool list neither is sent.
New owner: src/fact_extractor/llm/chat.py:OpenAIChat._open (send_tools / tool_choice). Still true? Yes (chat.py:115-123). Tested only for the allow_tools=False case (tests/foundation/test_llm.py:222-236) and the compose case (:239-246); the default call and the empty-tools call are not asserted.
Suggested test: stream with tools and default args, assert seen["tools"]==tools and seen["tool_choice"] is openai.omit; stream with tools=[] and assert both omitted.
Resolved: restored (tests/foundation/test_llm.py:391).

### tests/test_web_chatlog.py:104 [LOW]
Asserted the chat request sets stream_options {"include_usage": True} and the usage chunk (including cached tokens 400) comes out last as a usage event.
New owner: src/fact_extractor/llm/chat.py:OpenAIChat.stream/_usage_of. Still true? Yes (chat.py:120, usage yielded last at the end of stream). Covered only partly: test_llm.py:222-236 checks the usage is read and yielded last, but with prompt_tokens_details=None, so cached_tokens and the stream_options argument are never asserted.
Suggested test: in test_llm's chat test, give prompt_tokens_details=SimpleNamespace(cached_tokens=400) and assert ChatUsage(...,cached 400) and seen["stream_options"]=={"include_usage": True}.
Resolved: restored (tests/foundation/test_llm.py:391, with stream_options and cached count 400).

### tests/test_web_planning.py:591-595 [LOW]
Asserted that outside a plan (direct mode) the model may edit a fact that records what someone said (a call or our notes); only a running plan restricts records.
New owner: src/fact_extractor/chat/guards.py:check_listed (returns at once when ctx.plan is None); the plain no-plan loop is kept (DECISIONS "A turn with no Planning stays"). Still true? Yes, by the early return. No new test edits a record fact (is_record) in the plain loop.
Suggested test: records_ws, run_chat with plan None, scripted edit_fact on f_call with values_removed, assert the tool step ok is True and the text changed.
Resolved: restored (tests/chat/test_chat_plan.py:436).

### tests/test_web_summaries.py:108 [LOW]
After reading a stored (seeded) section, no files are written (`not ws.dir.exists()`). New owner: summaries/service.py section(). New test_summary_service.py:28 asserts this only for the never-generated case; test_summary_service.py:31 (stored rows) does not. Probably still true, since read paths build no files (ledger test_ledger_service.py:219 asserts the lazy ledger folder). Suggested test: after `seed(...)` and `svc.section(...)`, assert the ledger folder does not exist.
Resolved: restored (tests/summaries/test_summary_service.py:45; the seeded file is the only one in the ledger folder and its bytes are unchanged after the read).

No other gaps found. Items I checked and judged not gaps:
- Relation restore and regroup (test_web_bids:519-524, :605-617): orphaned routes removed, PLAN §3.
- One job at a time returning 409 (test_web_bids:547): replaced by a per-bid queue, DECISIONS item 27 and PLAN line 100. New tests: test_api_jobs.py:377 and :402.
- Symlinked run escaping the root (test_web_server:212): now `safe_join`, tests/foundation/test_store.py:43. Every bid path goes through `Layout.bid` -> `safe_join`.

### web/src/bid.test.ts:53-79 (showPrecedence) [MED]
Showed the precedence-order editor in the review step only when two or more level-1 documents exist. New owner: web/src/intake/ReviewStep.tsx (no precedence UI at all; grep for "precedence" in web/src finds only types/tests). Still true? No in the UI: the user can no longer set the precedence order between level-1 documents, though the API still accepts `precedence` (PATCH /bids, steps/06, DECISIONS §7 item 6 "the user sets the order"). Suggested test: intakeView helper `showPrecedence(bid)` true only with 2+ level-1 docs, plus a Playwright check that the review step offers the order.
Resolved: restored as a feature: web/src/intake/PrecedenceOrder.tsx in ReviewStep; tests web/src/lib/intakeView.test.ts:76 (showPrecedence, precedenceStart, moved) and web/e2e/intake.spec.ts (set, confirm, clear through the API).

### web/src/intake.test.ts:152-161 (wizard waits for speakers) [MED]
A call whose speakers could not be read ("speakers not read yet") must not block Next, only a read-but-unconfirmed call does. New owner: web/src/lib/intakeView.ts:callsOpen (`isCall && !speakers_confirmed`). Still true? No: an unread call (server `voices is None`, bid/intake.py:312) now blocks the speakers step. Suggested test: `canGoNext(input(bid([doc1, call({missing:['speakers not read yet'], speakers:[]})]), {step:'speakers'}))` is true.
Resolved: dropped-justified: a call blocks the speakers step until its speakers are confirmed, because the server will not read a call before that (bid/intake.py voices is None). Intended; intakeView.test.ts:124 covers it..

### web/src/bid.test.ts:35-43 (rowsInOrder) [LOW]
Documents not named in the issue order come last; a document is listed once. New owner: intakeView.ts:inIssueOrder (`at.get(id) ?? 0` sorts unnamed documents first; order itself is covered at intakeView.test.ts:54). Still true? Order yes; unnamed-last no, but the server order lists every document. Suggested test: inIssueOrder puts a confirmed doc missing from `order` last.
Resolved: fixed + restored (a document the order does not name now comes last; web/src/lib/intakeView.test.ts:59).

### web/src/bid.test.ts:8-25 (levelLabel, playbookLabel) [LOW]
Wording of levels and playbooks. New owner: intakeView.ts:levelWords, typeLabel (used in ReviewStep/DocumentsTable). Still true: wording exists, new text differs ("Buyer, binding"); untested. Suggested test: typeLabel for all seven playbooks and unknown; levelWords for 1/4/by speaker.
Resolved: restored (web/src/lib/intakeView.test.ts:64, typeLabel and levelWords).

### web/src/bid.test.ts:45-51 (extractCount) [LOW]
Counted plan documents with nothing missing for the review step. New owner: ReviewStep uses inIssueOrder (confirmed docs) and the server plan. Still true: effectively; no helper. Suggested test: inIssueOrder length equals confirmed docs with no gaps.
Resolved: dropped-justified: the review step counts documents with inIssueOrder and the server's plan gives the calls; no separate extractCount helper exists or is needed.

### web/src/bid.test.ts:56-63 (fileSizeLabel) [LOW]
KB/MB label for an uploaded file. New owner: none (web/src/intake shows no size). Still true? No, feature gone. Suggested test: none unless size is restored.
Resolved: dropped-justified: the approved mock shows no file size in the documents table, so the label went with it.

### web/src/bid.test.ts:81-86 (sideLabel) [LOW]
Side words Buyer / Our side / Other party, unknown empty. New owner: speakersView.ts:SIDE_LABEL ("Our team"), untested. Suggested test: SIDE_LABEL keys and suggestionOf('unknown') handled in PeopleList.
Resolved: restored (web/src/lib/speakersView.test.ts:11, SIDE_LABEL and the unknown side).

### web/src/bidView.test.ts:26-28 (transcript citation label) [LOW]
Transcript citation shows time and speaker. New owner: ui/CitationLine.tsx shows page/section only; chat/SourceSnippet shows speaker. Still true? Partly (not in fact detail). Suggested test: CitationLine renders speaker for a call citation.
Resolved: dropped-justified: the approved mock's fact detail (ui/CitationLine) shows the document, page and section only; the speaker shows in the chat's source snippet.

### web/src/bidView.test.ts:32-37 (internalOnly) [LOW]
A fact is internal-only when every citation is internal and there is at least one. New owner: chat/SourceSnippet.tsx:32 (`every`), FactList.tsx:23 (`some`, differs). Still true in chat only; no helper. Suggested test: extract `internalOnly` to factExtras and test the three cases.
Resolved: restored (web/src/lib/factExtras.test.ts:49, internalOnly now a helper used by SourceSnippet).

### web/src/bidView.test.ts:40-46 (levelChip) [LOW]
Names of the four levels. New owner: ui/Chip.tsx:LevelChip (tooltip text, `L{n}`), untested. Suggested test: render LevelChip for 0/undefined returns null.
Resolved: restored (web/src/lib/factExtras.test.ts:56, levelTitle now a helper used by LevelChip).

### web/src/chatLog.test.ts:9-65 (groupTurns, argsText, fmtUsd, turnTotals, cacheShare) [LOW]
Grouped log events by turn with tool calls under their model call, formatted tool arguments and costs, cache share. New owner: developer/ChatLog.tsx with lib/devView.ts (flat event list; server gives per-session totals). Still true? No: grouping, per-call cost and cache share are not shown. PLAN §4 only says ReportTab folds into the Developer page. Suggested test: if wanted again, restore fmtUsd/cacheShare in devView.ts. (The `route` event part is justified by PLAN §3 router removal.)
Resolved: dropped-justified: the approved Developer mock shows a flat event list and per-session totals from the server; per-turn grouping, call costs and cache share are not drawn (a dollar figure appears only in the estimate).

### web/src/factsQuery.test.ts:13-30 (filters sent to server) [LOW]
Sent statuses, page range, split_only, edited, include_deleted, levels and never the hide switch. New owner: lib/factsView.ts:serverQuery (only q, categories, flags, docs, view, limit). Still true? The server still filters on all of them (tests/api/test_api_facts.py:71-85,104,145) but the UI has no controls. Suggested test: serverQuery omits `replaced`/showReplaced.
Resolved: restored (web/src/lib/factsView.test.ts:19, the hide switch is never sent); the other filters have no controls in the approved Facts mock, the server tests keep them (tests/api/test_api_facts.py:71-85).

### web/src/factsQuery.test.ts:75-80 (pct) [LOW]
Share formatting. New owner: none; no caller. Suggested test: none.
Resolved: dropped-justified: no caller, no UI.

### web/src/intake.test.ts:44-59 (agoLabel/dateLabel, customersOf/peopleOf) [LOW]
"x minutes ago" wording and customer/person autocomplete suggestions. New owner: bidsView.ts:dayLabel (date only, tested); no autocomplete helper. Still true? No. Suggested test: none unless restored.
Resolved: dropped-justified: the approved bids list shows a date (dayLabel, tested) and the details form has no autocomplete.

### web/src/intake.test.ts:71-85 (docLight, suggestedBy) [LOW]
Status light for each document state, "Suggested by model/rules/Changed by you". New owner: intakeView.ts:phaseOf (tested) and suggestedByModel (untested), DocumentsTable.tsx. Still true: partly; failed/extracting states and "changed by you" no longer shown. Suggested test: suggestedByModel true only when proposed.by==='model'.
Resolved: restored (web/src/lib/intakeView.test.ts:71, suggestedByModel); failed and 'changed by you' lights are not in the approved mock (the table shows phases).

### web/src/overviewView.test.ts:19-27 (openConflictCount by view) [LOW]
Counted open conflicts touching the facts of the chosen view, falling back to all. New owner: OverviewPage.tsx uses conflictsView.openCount (all open; "All" case covered). Still true? No for Bid/After award views. Suggested test: tile count in a view equals conflicts touching view facts, or document the change.
Resolved: dropped-justified: the approved Overview mock's Open conflicts tile counts every open conflict; the other tiles follow the view.

### web/src/overviewView.test.ts:30-39 (unverifiedNote) [LOW]
Told the reader a summary row had figures not in its facts. New owner: none in web/src (server still sets `unverified`, tests/summaries/test_summary_service.py:262-284). Still true? Server side yes; the note is gone. Suggested test: restore unverifiedNote wording and test it.


## Covered appendix
tests/test_units.py
- :52-57 (every coded unit is a fact, the due fact's statement, source_text and conflict status, the 900-vs-500 RFP-words fallback) -> tests/extract/test_facts.py:14-26
- :58-71 (continuation citations, mandatory from wording, other flags from votes, X/D second category, agreement 3/3) -> tests/extract/test_facts.py:27-34
- :73-77 (one Q fact citing two units; report pipeline, votes_split, units_continuing) -> tests/extract/test_facts.py:36-40
- :78-83 (cache-hit rate for calls 2..n; labels per unit) -> tests/extract/test_facts.py:41-45
- :84-87 (one round on one cached prefix: 3 LABEL, STATE, CHECK, XREF) -> tests/extract/test_facts.py:46-49; also golden:extract
- :89-91 (per-document GROUP round and group_id "") -> justified: PLAN section 3 "Per-document GROUP removed"
- :92-106 (BRIEF rows, checked flag, empty rows, per-section calls inside extraction) -> justified: PLAN section 3 "BRIEF moves out of extraction"; behaviour now tests/summaries/test_summary_service.py:106-122, :211, tests/summaries/test_summary_parse.py:58-90
- :109-115 (fact IDs independent of code or wording; diff "recoded") -> tests/extract/test_facts.py:66-72
- :118-131 (majority vote, 2/3 agreement, split counter) -> tests/extract/test_label.py:243-256
- :134-160 (grouping removes nothing; list group; "same" with other numbers is a list) -> tests/bid/test_group.py:42-56 (`apply_groups`); `facts_in_groups` and `seconds` report keys -> justified: PLAN section 3 per-document GROUP removed
- :163-172 (parse_brief joins items cited one by one) -> tests/summaries/test_summary_parse.py:58-67
- :175-181 (parse_brief drops "not stated" items) -> tests/summaries/test_summary_parse.py:70-76
- :184-186 (parse_groups keeps a line in one group) -> tests/bid/test_group.py:37-39
- :189-193 (vote with no majority) -> tests/extract/test_label.py:208-212
- :196-202 (parse_labels, parse_statements, leaked label prefix) -> tests/extract/test_label.py:177-182, tests/extract/test_state.py:272-282
- :205-210 (modal flags) -> tests/extract/test_facts.py:123-141, tests/foundation/test_text.py:106-115
- :213-236 (a failed call costs one vote) -> tests/extract/test_facts.py:75-91
- :239-253 (store a result, find by content hash, version, doc, latest) -> tests/foundation/test_store.py:141-174
- :256-271 (find is per playbook) -> tests/foundation/test_store.py:166-173, tests/bid/test_process.py:28 (meta playbook and source_name); the legacy-meta part -> justified: PLAN section 3 "No old-format readers", and the delete list ("the legacy-meta shim test in test_units.py")
- :274-281 (non-PDF source under its own extension) -> tests/foundation/test_store.py:220-223 (`source_file_name`)
- :284-295 (same unit IDs in two documents do not share a conflict) -> tests/extract/test_facts.py:144-155
- :298-319 (CLI shows the stored result with no model call) -> tests/test_cli.py:119-132
- :324-337 (score by source ID) -> tests/eval/test_score.py:7-20
- :365-373 (incomplete answer asked again) -> tests/extract/test_calls.py:43-49
- :376-388 (still incomplete keeps the fuller answer; retry error keeps lines) -> tests/extract/test_calls.py:52-61
- :391-398 (all units answered without END; stated_ids; has_end) -> tests/extract/test_calls.py:64-69, tests/extract/test_state.py:272-276
- :403-411 (markdown emphasis; year-less date passes) -> tests/extract/test_state.py:34-40
- :414-432 (fact of several units) -> tests/extract/test_state.py:50-66
- :435-440 (section takes facts by second category and notes categories) -> tests/summaries/test_summary_parse.py:29-34
- :443-447 (parse_brief ranges and markup; fact_numbers) -> tests/summaries/test_summary_parse.py:79-82
- :450-462 (dropped qualifier or list item keeps source words; `dropped`) -> tests/extract/test_state.py:69-82, :335-337
- :465-468 (list_items) -> tests/extract/test_state.py:84-88
- :471-476 (key and value on a label line, clean_key) -> tests/extract/test_label.py:200-205
- :479-488 (key voted like the label) -> tests/extract/test_label.py:228-240; keys on facts -> tests/extract/test_facts.py:53-63

tests/test_validate.py
- :8-23 (D/Q lines checked: figure not in unit, unknown ID, malformed fields, other codes ignored) -> tests/extract/test_check.py:13-30, :32-35
- :25 (`end_count` returned) -> justified: PLAN section 4 "validate.py ... once CHECK has its own parser"; END handling now tests/extract/test_calls.py:64-69
- :28-29 (missing END still gives the lines) -> tests/extract/test_check.py:38-39
- :32-38 (stray code before END, pipe inside the wording, ids and note) -> tests/extract/test_check.py:42-46
- :41-45 (split_note) -> tests/extract/test_check.py:49-57 (`parse_ids_and_note`), tests/eval/test_score.py:23-31 (flags read)
- :48-53 (flags in the ids field move to the note) -> tests/extract/test_check.py:49-52
- :56-198 (compare matching, merged, combined credit, best pairs, vague fact, category bonus, value check wrong/incomplete/formats) -> justified: PLAN section 3 "compare.py + judge.py removed"
- :121-132 (gold alternate codes count as same code) -> tests/eval/test_score.py:23-31 (`same_code`); `confusion` -> justified (compare removed)
- :200-204 (post-award flag kept) -> tests/extract/test_check.py:55-57

tests/test_tagging.py
- :7-17 (IDs, sections, page label, table row text and kind, tagged lines, ";" cells) -> tests/test_api.py:32-45, tests/foundation/test_read.py:37-45; golden:tagging (849-anchor Ulster PDF and 572-anchor Durham PDF, with `p1.h2` and tables)
- :20-22 (numbering restarts per page; section per page) -> tests/test_api.py:36-40, tests/foundation/test_read.py:61-75
- :25-28 (brackets escaped, anchor keeps original) -> tests/foundation/test_read.py:37-45, tests/test_api.py:48-50
- :31-38 (sentence split keeps abbreviations and numbers) -> golden:tagging (the Ulster/Durham RFPs contain "e.g." and "p.m."; the exact Mr./St./Jan. string is not in the fixtures)
- :41-46 (long sentence split at semicolons) -> tests/foundation/test_read.py:54-58 (only `> 3` units), golden:tagging
- :49-66 (read_pdf: heading, text, section, page label, bbox, footer number removed) -> golden:tagging (bbox on all 849 and 572 PDF anchors; running header and footer stripping)
- :69-79 (list items and hyphen joins) -> golden:tagging (113 and 99 list_item anchors)

tests/test_normalize.py
- :65 (year-less date supported by "RFP out 5/10") -> tests/extract/test_state.py:34-40

tests/test_cutters.py
- :64-75 (Word file units in order) -> tests/foundation/test_read.py:117-131
- :147-154 (csv rows, single-cell row is a sentence) -> tests/foundation/test_read.py:100-105
- :191-196 (citation carries doc, speaker, side) -> tests/test_api.py:180-187, tests/bid/test_process.py:104
- :38-41 (Gong JSON read as text) -> golden:tagging (ulster-call and durham-call .gong.json)
- :79-87 (pdf has bbox, text has none) -> golden:tagging (PDF anchors have bbox, txt/md anchors have none)
- :116-134 (notes cut) -> golden:tagging (ulster and durham deal notes: headings, list items, table rows; the empty-cell row is not in the fixtures)
- :137-141 (example notes start a page per section) -> golden:tagging (ulster-deal-notes, page labels 0,1,2,3, 8 pages)

tests/test_classify.py (each test has a same-named test in tests/extract/test_classify.py, identical bodies; only the import changed)
- :20-22 -> test_classify.py:20-22
- :25-34 -> :25-34
- :37-38 -> :37-38
- :41-47 -> :41-47
- :50-54 -> :50-54
- :67-73 -> :67-73
- :76-83 -> :76-83
- :86-96 -> :86-96
- :99-102 -> :99-102

tests/test_speakers.py
- :44-50 (who speaks each line) -> tests/extract/test_speakers.py:45-51
- :53-58 -> :54-59
- :61-72 (batches, lines before, fails as a whole) -> :62-72
- :85-97 (by_model keeps good lines) -> :86-97
- :100-103 -> :100-104
- :106-109 -> :107-110
- :123-132 (proposal order) -> tests/bid/test_call_speakers.py:37-47
- :135-144 (ready, level_of) -> tests/bid/test_call_speakers.py:50-59
- :147-168 (stored answer re-proposes; confirmed call never changed) -> tests/bid/test_call_speakers.py:62-80

tests/test_xref.py
- :53-538, all 41 tests -> the same-named tests in tests/extract/test_xref.py:55-541 (a diff shows only imports, `origin` for `source_call`, `run(...)` for `units.extract(...)`, and `facts.q_records` for `units._q_records`; no assertion removed)

tests/test_playbooks.py
- :15-27, :29-31 (RFP prompt bytes, label/state/CHECK/GROUP/XREF tasks, BRIEF prompts) -> tests/foundation/test_playbooks.py:21-33
- :17 (`units.SYSTEM` hash pin) -> justified: PLAN section 4 "prompts.SYSTEM (legacy) and its hash-pin test"; the playbook's `system()` pin remains at :26-27
- :35-47, :49-66, :68-93, :95-100, :102-115 (every playbook loads; non-RFP task wording; header parser; bad headers; missing header; parse_labels per playbook; transcript run makes no CHECK or XREF) -> the same-named tests in tests/foundation/test_playbooks.py:35-123

tests/test_golden.py
- :34-84 (source text, verbatim quotes, chunker, block limit) -> tests/eval/test_golden.py:75-128
- :90-96 (prompt byte pins) -> tests/eval/test_golden.py:131-136 (`prompts.SYSTEM` pin -> justified: PLAN section 4 hash-pin removal)
- :99-126 (front matter, flag tests, no modal flags) -> tests/eval/test_golden.py:139-185
- :136-235 (to_gold: drops, rejects, flags, modal from the main unit, merge, order, round trip) -> tests/eval/test_golden.py:186-290
- :301-339 (scripted build, budgets, unknown codes) -> tests/eval/test_golden.py:351-392
- :355-360 (needs a key) -> tests/test_cli.py:173-177
- :393-397 (importing golden does not import goldset) -> tests/eval/test_golden.py:421-425
tests/test_bid.py:44 -> tests/bid/test_manifest.py:7
tests/test_bid.py:55 -> tests/bid/test_manifest.py:19
tests/test_bid.py:71 -> tests/bid/test_intake.py:20
tests/test_bid.py:81 -> tests/bid/test_intake.py:30
tests/test_bid.py:91 -> tests/bid/test_intake.py:40
tests/test_bid.py:104 -> tests/bid/test_intake.py:53
tests/test_bid.py:125-143 -> tests/bid/test_order_levels.py:17,22,31
tests/test_bid.py:147 -> tests/bid/test_intake.py:74
tests/test_bid.py:157 -> tests/bid/test_intake.py:84
tests/test_bid.py:204-250 -> tests/bid/test_process.py:19,36,45,53
tests/test_bid.py:252,280 -> tests/bid/test_process.py:64,93
tests/test_bid.py:296,387 -> tests/bid/test_order_levels.py:36,45
tests/test_bid.py:323 -> tests/bid/test_build.py:27
tests/test_bid.py:346 -> tests/bid/test_build.py:50 (list_bids; the `find_runs` kinds part is justified, below)
tests/test_bid.py:363-373 (load_run: pdf/source None, run_id) -> justified:PLAN section 2 "One concept: everything is a bid" and section 3 "Single runs fold into bids" and section 4 "the run picker"; the issue-order sorting part -> tests/ledger/test_listing.py:78
tests/test_bid.py:375 (no doc_no case) -> tests/ledger/test_listing.py:68 (mixed case is the gap above)
tests/test_bid_e2e.py:280 (upload numbers, issue order) -> tests/bid/test_order_levels.py:17,22 and tests/bid/test_intake.py:30
tests/test_bid_e2e.py:283-284 (model proposes type, number and date) -> tests/api/test_api_documents.py:35,121 and tests/extract/test_classify.py:67
tests/test_bid_e2e.py:285 (all extracted, result set) -> tests/bid/test_process.py:19
tests/test_bid_e2e.py:286 (speaker sides from the call's affiliation) -> tests/api/test_api_documents.py:265
tests/test_bid_e2e.py:290 (facts in issue order) -> tests/bid/test_build.py:27
tests/test_bid_e2e.py:305-314 (levels, citation doc/visibility, call citation levels and sides, both-sides, text_from rfp, "Yes." joined to its question) -> tests/bid/test_build.py:27, tests/bid/test_process.py:64, tests/extract/test_facts.py:104 (continuation)
tests/test_bid_e2e.py:314 (tentative flag) -> golden:bid_build (9 tentative facts) plus tests/extract/test_label.py:18
tests/test_bid_e2e.py:317-321 (REPLACES recorded on both ends, CONFIRMS leaves replaced_by empty) -> tests/bid/test_ladder.py:61,109 and tests/bid/test_documents_e2e.py:83
tests/test_bid_e2e.py:324-327 (section replaced by its heading) -> tests/bid/test_ladder.py:77,92
tests/test_bid_e2e.py:331-335 (site visit answered low is untouched; every pair stored with skipped "") -> tests/bid/test_pairs.py:233,332
tests/test_bid_e2e.py:338-344 (old value elsewhere conflicts, edit option first) -> tests/bid/test_pairs.py:233, tests/bid/test_conflicts.py:45
tests/test_bid_e2e.py:347-351 (hedged call disagrees, levels disagree conflict, nothing replaced) -> tests/bid/test_ladder.py:140, tests/bid/test_pairs.py:296, tests/bid/test_documents_e2e.py:128; golden:bid_build (10 levels-disagree conflicts)
tests/test_bid_e2e.py:354-360 (resolve the edit option, reopen takes it back) -> tests/ledger/test_ledger_service.py:176,257 and tests/ledger/test_replay.py:85
tests/test_bid_e2e.py:363-366 (reject makes the old fact current; undo restores) -> tests/bid/test_relate.py:241, tests/api/test_api_relations.py:98
tests/test_bid_e2e.py:376-380 (restated rule is one "same" group under the addendum's fact) -> tests/bid/test_group.py:80
tests/test_bid_e2e.py:383-391 (buyer CSV has no internal citations or facts) -> tests/ledger/test_listing.py:328,348, tests/api/test_api_facts.py:340-372
tests/test_bid_e2e.py:394-397 (second settle asks nothing and changes nothing) -> tests/bid/test_pairs.py:332 and tests/bid/test_group.py:114
tests/test_bid_e2e.py:400-402 (every call kind was used; RELATE system per playbook) -> justified:PLAN section 4 ("The behaviour that test_bid_e2e.py covers is rewritten as one end-to-end test per document type"); the RELATE system per playbook part is covered at tests/bid/test_relate.py:100,124
tests/test_bidgroup.py:45 -> tests/bid/test_group.py:21
tests/test_bidgroup.py:54 -> tests/bid/test_group.py:30
tests/test_bidgroup.py:83,100,107 -> tests/bid/test_group.py:80,97,104
tests/test_bidgroup.py:117,129,138 -> tests/bid/test_group.py:114,126,135
tests/test_bidgroup.py:148,161 -> tests/bid/test_group.py:145,158
tests/test_bidgroup.py:187,197,223,234,245,260 -> tests/bid/test_pairs.py:223,233,259,270,281,296
tests/test_bidgroup.py:299,319,331 -> tests/bid/test_pairs.py:332,353,364
tests/test_bidgroup.py:328 (`B.FACT_STEPS[-2:]` is the two apply steps) -> justified:PLAN section 2 (`build.py` rewritten; internal list, replaced by `_apply_answers`; the behaviour is covered by tests/bid/test_pairs.py:332)
tests/test_ladder.py:41,51,67,82,94,101,109,117 -> tests/bid/test_ladder.py:51,61,77,92,104,111,119,127
tests/test_ladder.py:132,154,168,175,186,197,206,215 -> tests/bid/test_ladder.py:140,162,176,183,194,205,214,223
tests/test_reissue.py:47,61 -> tests/bid/test_reissue.py:42,56
tests/test_reissue.py:88,105,113,127,144,151 -> tests/bid/test_reissue.py:80,97,105,119,136,143
tests/test_relate.py:40,57,69 -> tests/bid/test_relate.py:42,59,71
tests/test_relate.py:97,124 -> tests/bid/test_relate.py:100,127
tests/test_relate.py:190,208,220,231 -> tests/bid/test_relate.py:183,201,213,223
tests/test_relate.py:249 (reject, undo, rebuild keeps rejection) -> tests/bid/test_relate.py:241
tests/test_relate.py:255 (`ws.is_bid()`, `ws.document() is None`), 266-269 (`restore_relation` and its NotFound) -> justified:PLAN section 3 "Orphaned routes removed: ... relation restore" and steps/01-prune.md:16 ("Undo on the Changes page covers restore"); undo is asserted at tests/bid/test_relate.py:258
tests/test_relate.py:276,371,382 -> tests/bid/test_relate.py:266,343,354
tests/test_relate.py:289,324 -> tests/bid/test_relate.py:279,314
tests/test_relate.py:340 (re-ask unanswered units, then build, then nothing waiting) -> tests/bid/test_relate.py:330
tests/test_relate.py:358-368 (CLI exit codes, "OPENAI_API_KEY is not set", `--no 99`) -> justified:docs/rewrite/steps/04-bid-ledger.md:47 and steps/06-api-cli-eval.md:57 (`bid relate` removed; `bid run` re-asks RELATE); tests/test_cli.py:50 asserts the command is gone
tests/test_web_workspace.py:43,56,86,324 -> tests/ledger/test_replay.py:34,47,66 and tests/ledger/test_ledger_service.py:219 (summaries and chat files are now tested at tests/foundation/test_store.py:104, tests/chat/test_chat_sessions.py:26)
tests/test_web_workspace.py:75,92,109,119,131,137 -> tests/ledger/test_ledger_service.py:17,28,45,55,67,73
tests/test_web_workspace.py:151,159,181,189,198,205 -> tests/ledger/test_ledger_service.py:87,95,102,113,125,132
tests/test_web_workspace.py:166 -> tests/ledger/test_replay.py:72 (ID format is the gap above)
tests/test_web_workspace.py:212,226,232,319 -> tests/ledger/test_replay.py:85,99,105,112
tests/test_web_workspace.py:239,261,276,292,300,307 -> tests/ledger/test_ledger_service.py:139,161,176,192,200,207
tests/test_web_workspace.py:343 -> tests/ledger/test_ledger_service.py:233
tests/test_web_workspace.py:374 -> tests/ledger/test_replay.py:117
tests/test_web_workspace.py:381 -> tests/ledger/test_ledger_service.py:257
tests/test_web_workspace.py:401,411,422 -> tests/ledger/test_replay.py:125,135,145
tests/test_web_workspace.py:440-456 (ungroup, undo, NotFound) -> tests/ledger/test_ledger_service.py:283
tests/test_web_workspace.py:450,457 (`regroup` and its NotFound) -> justified:PLAN section 3 "Orphaned routes removed: ... regroup" and section 4 "the restore/regroup tests"; the generic undo of an ungroup is asserted at test_ledger_service.py:297
tests/test_web_workspace.py:469 -> tests/ledger/test_replay.py:155
tests/test_web_workspace.py:490 -> tests/ledger/test_ledger_service.py:307
tests/test_web_consistency.py:36,55,63,74,82,89 -> tests/ledger/test_consistency.py:57,76,83,93,100,107
tests/test_web_consistency.py:97,111,117,129,136 -> tests/ledger/test_consistency.py:115,129,135,147,154
Resolved: dropped-justified: the approved mock marks a row Unchecked (SectionCard) without listing figures; the server still sends `unverified` (tests/summaries/test_summary_service.py:262-284).
### tests/test_web_agent.py (loop = tests/chat/test_chat_loop.py; llm = tests/foundation/test_llm.py)
test_web_agent.py:54-62 -> test_chat_loop.py:33
:65-78 -> test_chat_loop.py:44
:86-92 -> test_chat_loop.py:66
:94-109 (history_start stable, skips to user) -> test_chat_loop.py:74, :86
:111-120 -> test_chat_loop.py:91
:122-128 -> test_chat_loop.py:102
:130-141 (cache key on every call) -> test_chat_loop.py:659 (new: one key per bid, sent on every call)
:144-160 (prompt_cache_key) -> test_llm.py:190, :235
:162-173 -> test_chat_loop.py:110
:175-182 -> test_chat_loop.py:123
:184-194 (token variants, no over-match) -> test_chat_loop.py:136, :140
:196-204 -> test_chat_loop.py:145
:206-224 -> test_chat_loop.py:155
:226-239 -> test_chat_loop.py:175
:241-248 -> test_chat_loop.py:190
:251-260 -> test_chat_loop.py:200
:263-270 -> test_chat_loop.py:212
:272-278 (missing key) -> test_chat_loop.py:653 + test_llm.py:249
:280-285 -> test_chat_loop.py:221
:287-299 -> test_chat_loop.py:228
:302-309 -> test_chat_loop.py:243
:312-330 -> test_chat_loop.py:253
:333-340 -> test_chat_loop.py:274
:343-348 -> test_chat_loop.py:284 (+ tests/chat/test_turn.py:236 vs golden chat_turn tool_specs)
:351-378 (stream tool-call delta assembly) -> test_llm.py:222
:381-382 -> test_chat_loop.py:292
:385-397, :434-444 (last round no tools; tool list unchanged, refused) -> test_chat_loop.py:666
:400-413 -> test_chat_loop.py:296
:416-431 -> test_chat_loop.py:312
:469-474 -> test_chat_loop.py:330
:477-492 -> test_chat_loop.py:338
:495-501 -> test_chat_loop.py:356
:504-514 -> test_chat_loop.py:365
:517-522 -> test_chat_loop.py:378
:525-537 -> test_chat_loop.py:386
:540-550 -> test_chat_loop.py:401
:553-571 -> test_chat_loop.py:414
:574-577 -> test_chat_loop.py:435
:580-582 -> test_chat_loop.py:441
:585-591 -> test_chat_loop.py:446
:594-600 -> test_chat_loop.py:455
:634-648 -> test_chat_loop.py:491
:651-663 -> test_chat_loop.py:508
:666-672 -> test_chat_loop.py:523
:675-687 -> test_chat_loop.py:532
:690-698 -> test_chat_loop.py:547
:701-703 -> test_chat_loop.py:558
:706-710 -> test_chat_loop.py:563
:730-744 -> test_chat_loop.py:587
:747-754 -> test_chat_loop.py:603
:757-760 -> test_chat_loop.py:612
:763-769 -> test_chat_loop.py:618
:772-776 -> test_chat_loop.py:625
:779-783 -> test_chat_loop.py:631
:786-806 (compose call no tools, own effort/budget) -> test_llm.py:239
:809-810 -> test_chat_loop.py:637
:813-822 -> test_chat_loop.py:641

### tests/test_web_planning.py (plan = tests/chat/test_chat_plan.py; log = tests/chat/test_chat_log.py)
:71-88 router asks one choice, unsure -> light, failure -> direct -> justified: PLAN.md "Changed on purpose" row 2 (router deleted), s4 delete list
:90-96 router/judge without a key -> judge half test_chat_plan.py:45; router half justified (PLAN s4)
:98-108 -> test_chat_plan.py:51
:111-128 planning_from_env -> test_chat_plan.py:64 (modes/legacy values: justified DECISIONS "Changed on purpose" 4, PLAN s3 "legacy env values")
:134-138 -> test_chat_plan.py:83
:141-149 -> test_chat_plan.py:90
:154-156 -> test_chat_plan.py:103
:159-166 direct mode -> justified: PLAN s3 row 2
:168-175 light without approval -> justified: PLAN s3 row 2
:178-202 -> test_chat_plan.py:108
:205-220 -> test_chat_plan.py:135
:223-226 -> test_chat_plan.py:153
:229-235 heavy -> light fallback -> justified: DECISIONS "Changed on purpose" 3 (replacement test_chat_plan.py:158 runs plain loop with "ran without a plan")
:238-243 -> test_chat_plan.py:167
:246-250 -> test_chat_plan.py:174
:256-278 light plan shown / JSON steps with topics / parse_light_plan -> justified: PLAN s3 row 2 (light deleted)
:287-300 approved light plan -> justified: PLAN s3 row 2
:303-313 -> test_chat_plan.py:183
:316-326 -> test_chat_plan.py:196
:329-337 -> test_chat_plan.py:209
:340-347 -> test_chat_plan.py:220
:350-355 -> test_chat_plan.py:229
:358-362 approval only for listed modes -> justified: PLAN s3 row 2 ("per-mode approval")
:368-375 router sees conversation and state -> justified (router); judge analog test_chat_plan.py:240
:378-385 router that raises -> justified (router)
:388-399 -> test_chat_plan.py:251
:411-431 -> test_chat_plan.py:269
:434-443 -> test_chat_plan.py:292
:446-454 -> test_chat_plan.py:304
:457-466 -> test_chat_plan.py:315
:469-475 -> test_chat_plan.py:327 (rule changed: propose again allowed, error after repeated proposals)
:478-493 router near cut-off -> justified (router)
:496-503 -> test_chat_plan.py:338 (judge half; router half justified)
:506-518, :521-524, :527-531 -> test_chat_plan.py:345, :360, :366
:534-541 -> test_chat_plan.py:373
:544-551 -> test_chat_plan.py:383
:571-573 -> test_chat_plan.py:409
:576-588 -> test_chat_plan.py:463 (third edit f_call refused as not in the listed changes; the old step-based "records what someone said" message is gone with the step-based rule)
:609-618 -> test_chat_plan.py:425
:620-631 -> test_chat_plan.py:436
:634-644 -> test_chat_plan.py:450
:647-666 -> test_chat_plan.py:463
:669-678 -> test_chat_plan.py:485
:681-685 -> test_chat_plan.py:497
:688-697 -> test_chat_plan.py:504
:700-710 -> test_chat_plan.py:516
:713-732 -> test_chat_plan.py:64 (default risky, never/always; auto and old values justified)
:735-749 -> test_chat_plan.py:529
:752-754 -> test_chat_plan.py:546
:757-770 -> test_chat_plan.py:551
:773-780 -> test_chat_plan.py:567
(Also see tests/chat/test_turn.py for one test per turn-stage transition, new.)

### tests/test_web_points.py -> tests/chat/test_chat_points.py (line-for-line port, only the DOCS type and a documents= keyword changed)
:43-52 -> :44; :55-65 -> :56; :68-70 -> :69; :73-78 -> :74; :90-96 -> :91; :99-108 -> :100; :111-119 -> :112; :122-131 -> :123; :134-138 -> :135; :140-145 -> :141; :148-153 -> :149; :156-163 -> :157; :166-171 -> :167

### tests/test_web_chatlog.py -> tests/chat/test_chat_log.py, test_chat_sessions.py
:24-38 -> test_chat_sessions.py:153
:41-64 -> test_chat_log.py:26
:67-86 -> test_chat_log.py:49 (route/router calls dropped: justified PLAN s3; feedback and decisions call count kept)
:89-95 -> test_chat_log.py:71
:98-101 -> test_chat_sessions.py:192
:128-137 -> test_chat_log.py:80
:140-159 -> test_chat_log.py:90
:162-181 -> test_chat_log.py:110
:184-204 -> test_chat_sessions.py:199
(:104-125 openai usage last: see Gaps)

### tests/test_chateval.py -> tests/eval/test_chat_eval.py
:63-73 -> :78; :76-83 -> :91; :86-89 -> :101 (routed now "none/-"); :92-97 -> :107; :100-104 -> :115; :107-110 -> :122; :113-120 -> :128; :123-126 -> :138
:129-158 run every case on a copy -> :144 (per-mode loop dropped: justified PLAN s4 "non-default planning-mode tests"); new :202 covers only/repeat/on_result and the up-front CaseError
:161-167 -> :176; :170-177 -> :185; new :194 test_check

### tests/test_judge.py (compare + judge fuzzy matcher) -> justified: PLAN.md "Changed on purpose" row "compare.py + judge.py removed; score by source ID stays", s4 delete list; DECISIONS s11 item 5
:32-35 parse; :37-42 close_calls; :44-58 rescue and cache; :61-66 reject wording match; :69-73 unanswered fall back; :75-82 partial; :85-88 cache old format -> all justified (the score-by-source-ID tests in tests/eval/test_score.py are the replacement; the chat approval Judge in chat/judge.py is a different, kept component covered at test_chat_plan.py:51)
### tests/test_web_bids.py
- :172-185 create/list/get/patch -> tests/api/test_api_bids.py:63
- :187-207 customer, due, team -> test_api_bids.py:96
- :209-221 old manifest loads -> test_api_bids.py:122
- :223-240 call lines -> tests/api/test_api_documents.py:200, :216 (limit checks and a call without voices also covered, :229)
- :242-249 bad bid IDs 404 -> test_api_bids.py:197-245 (BAD_IDS, SLASHED, longest ID)
- :251-277 uploads checked, dup, path cut, delete, patch refusals -> test_api_documents.py:35-87, :152-196 (cap 413 :94)
- :279-296 classifier at upload and failure -> test_api_documents.py:121
- :299-312 team list proposes speakers -> test_api_documents.py:239
- :314-338 model places speakers, suggest, confirmed refusal -> test_api_documents.py:265
- :341-353 failed speaker call, no key -> test_api_documents.py:296
- :356-364 note to call places speakers once -> test_api_documents.py:312
- :370-383 plan lists calls -> tests/api/test_api_jobs.py:45
- :386-406 process refused until it may run -> test_api_jobs.py:139, :149
- :409-472 whole bid through routes: steps, order, facts, levels, docs filter, CSV and audience -> test_api_jobs.py:208-255
- :424-426 `/api/runs` rows kind=bid -> justified: PLAN §3 "Single runs fold into bids"; replaced by GET /api/bids at test_api_jobs.py:224
- :450-465 page of a bid document -> tests/api/test_api_pages.py:20-68, :131, :144; fact on a doc with no PDF is 404 :113
- :475-490 incomplete relations asked again -> test_api_jobs.py:264
- :493-511 earlier doc added later relates again, replaced flag -> test_api_jobs.py:282
- :512-522 relation reject, 404 after -> tests/api/test_api_relations.py:98, :124, :133, :142
- :519-521 relation restore -> justified: PLAN §3 "relation restore" removed, undo via Changes page (test_api_changes.py:61)
- :523 ungroup unknown group 404 -> test_api_relations.py:62
- :524, :616-617 regroup -> justified: PLAN §3 "regroup" removed
- :527-529 precedence -> test_api_bids.py:136, test_api_jobs.py:303
- :532-544 failing document marked failed -> test_api_jobs.py:329
- :547-563 one job at a time -> justified: DECISIONS item 27; queueing at test_api_jobs.py:377; unknown job 404 :181
- :569-585 external_view -> tests/ledger/test_listing.py:328; API-level at tests/api/test_api_facts.py:356
- :588-602 workspace re-read on file change, `slug` -> tests/ledger/test_replay.py:47, :145; `slug` at test_api_bids.py:89
- :605-615 ungroup returns group facts, twice is 409 -> test_api_relations.py:42, :62

### tests/test_web_server.py
- :53 status -> tests/api/test_api_bids.py:35, :49
- :61 runs listing -> justified: PLAN §3 single runs fold into bids, run picker deleted. Corrections/has_pdf data is in GET /api/bids (test_api_bids.py:71)
- :74 facts and include_deleted -> test_api_facts.py:140, :42
- :84 fact writes -> test_api_facts.py:181
- :97 write errors -> test_api_facts.py:219. `GET /api/facts` without `run` is justified: `run` param gone, test_api_facts.py:415
- :114 corrections and undo -> tests/api/test_api_changes.py:27, :41, :74
- :125 conflicts -> tests/api/test_api_conflicts.py:19-100
- :145 summaries generate and background rebuild -> tests/api/test_api_summaries.py:41; pin 404 at :88
- :174 page image, bbox, cache, 404 -> test_api_pages.py:20-79, :101, :113
- :192 page without PDF -> test_api_pages.py:144, :156
- :199 run parameter cannot escape -> test_api_bids.py:197-245
- :212 symlink escape -> tests/foundation/test_store.py:43
- :232 chat stream and history -> tests/api/test_api_chat.py:25
- :257 chat without key -> test_api_chat.py:100
- :267, :276 frontend placeholder and files -> tests/api/test_api_static.py:42, :72, :92, :103, :127
- :296 cli web missing extra -> tests/test_cli.py:192
- :307, :320 chat sessions -> test_api_chat.py:134, :164
- :333, :350 UI add and edit checked -> test_api_facts.py:269, :294 (check key present with None instead of absent: an intended change, noted at :281)
- :364 timeline -> test_api_summaries.py:128, :147

### tests/test_web_runs.py
- :41, :47 normalize -> tests/ledger/test_listing.py:52, :58. The `cite_key` assertion is justified: dead helper `runs.cite_key` on the PLAN §4 delete list
- :63, :74 filters -> test_listing.py:87-123
- :80 document_order -> test_listing.py:68
- :90 CSV -> test_listing.py:296; `csv_name` -> test_api_facts.py:381
- :108 find_runs skips non-fact JSON, :229 runs_table timings, :305-331 load_run pdf one folder up / legacy source and no-units.json shim -> justified: PLAN §3 "No old-format readers" and run picker removed
- :127 code_differences -> justified: PLAN §3 compare.py removed
- :149 render_page -> test_api_pages.py:216
- :160 safe_name -> tests/foundation/test_store.py:52
- :176, :204 run_extraction -> justified: PLAN §4 `run_extraction` deleted. Equivalent store-and-reuse is test_api_jobs.py:124
- :212 bid and after-award views -> test_listing.py:142, :160
- :242 items collapse groups -> test_listing.py:178-212
- :260 overview sections -> test_listing.py:218. `buyer_rows` is justified: BRIEF moved to summaries, PLAN §3. Unchecked-row-shows-cited-fact is at test_summary_service.py:106
- :332 timeline -> test_listing.py:263

### tests/test_web_parity.py (orphaned routes confirmed: `/pdfs`, `/uploads`, `/extract/plan`, `POST /extract`, `compare`, `runs/table` are all in PLAN §3/§4)
- :94-103 overview -> test_api_summaries.py:176, :190
- :106-118 overview uses corrections -> test_api_summaries.py:195. Stored `source == "extraction"` is justified: BRIEF moved out of extraction, PLAN §3
- :126, :149 facts list filters, edited, deleted, groups -> test_api_facts.py:62, :98, :109, :124, :140
- :166 computed booleans -> test_listing.py:160, test_api_facts.py:49
- :173 CSV -> test_api_facts.py:309
- :192 report as is -> tests/api/test_api_dev.py:43. Report 404 for a bare run is justified: run-level report folded into the developer page, PLAN §4
- :199 runs table -> justified: run picker deleted
- :209, :230 compare -> justified: PLAN §3 compare.py/judge.py removed
- :240-293 pdfs listing, uploads, upload cap, plan, plan stored, plan errors -> justified: orphaned routes `/pdfs`, `/uploads`, `/extract/plan`. Upload cap and plan are at test_api_documents.py:94 and test_api_jobs.py:45-124
- :299-362 extract done, with upload, failed, refusals, needs key, one at a time -> justified: `POST /extract` removed, `extractor=` injection deleted. Equivalents at test_api_jobs.py:139-175, :329-401
- :365 overview and list agree per view -> test_api_summaries.py:210

### tests/test_web_summaries.py
- :64-86 sections, section_facts, user_message -> tests/summaries/test_summary_parse.py:11-44
- :89 never generated -> tests/summaries/test_summary_service.py:22
- :98-147 seeded rows, stale, auto rebuild -> test_summary_service.py:31-83. Source "extraction" becomes "app" (justified, BRIEF moved). Gap: :108 (see Gaps)
- :150-206 generate only, parse to rows, uncovered, decisions -> test_summary_service.py:86-142
- :209-265 failures, gated rebuild, empty section, no key -> test_summary_service.py:145-228
- :288 raised conflict choice -> test_summary_service.py:231
- :308 prompt keeps figures -> test_summary_parse.py:46
- :314 figure check says why -> test_summary_service.py:252
- :338, :356 parse_dates and key dates -> test_summary_parse.py:93, test_summary_service.py:268

### tests/test_api.py (diffed against main: only imports and the monkeypatch target changed; every assertion is unchanged)
- :32-84 anchors, tagging, chunks -> same file, same lines (`chunks` now from `fact_extractor.extract`)
- :107-138 label_units end to end, no units, failed calls -> same file
- :149 unknown IDs dropped -> same file, patching `facade.extract`
- :168, :180 no heavy imports, speaker/side copied -> same file

### tests/test_cli.py
- :19 load_env -> same test kept at tests/test_cli.py:19; 180 lines of new subcommand tests added

### tests/conftest.py
- ScriptedClient -> subclass of `llm.Scripted`. Streams in `chunk`-sized pieces, records `requests`, raises handler exceptions, reports cached-prefix usage (src/fact_extractor/llm/scripted.py:71-84). Tested at tests/foundation/test_llm.py:351, :363
- `truncate_at` was accepted but ignored in the old fake; now it is handled by `Scripted` but not passed through by `ScriptedClient`, so behaviour is unchanged
- `task_name` -> `purpose_of`; `who_answer` and `doc` / `sample_pages` retargeted to `read.tag/cut_pages`
tests/test_bideval.py:88-101 -> tests/eval/test_bid_eval.py:91-104 (relations, applied, groups, sides, report)
tests/test_bideval.py:104-108 -> tests/eval/test_bid_eval.py:107-112
tests/test_bideval.py:111-116 -> tests/eval/test_bid_eval.py:114-119
tests/test_bideval.py:119-127 -> tests/test_cli.py:148-157 (eval bid; bad key and unknown bid return 1; counts via test_bid_eval report)
tests/test_bideval.py:130-145 -> tests/test_cli.py:68-99 (suggested by rules / the model)
tests/test_evalsuite.py:72-82 -> tests/eval/test_deepeval_suite.py:71-82
tests/test_evalsuite.py:85-116 -> tests/eval/test_deepeval_suite.py:84-116
tests/test_evalsuite.py:143-147 (same_fact) -> tests/eval/test_deepeval_suite.py:118-122
tests/test_evalsuite.py:162-189 -> tests/eval/test_deepeval_suite.py:125-149
tests/test_evalsuite.py:119-141,148-159 (fact_cases, useful, supported, USEFUL_CRITERIA) -> justified: docs/rewrite/steps/01-prune.md:18,35 ("precision parts of evalsuite.py"), PLAN §3 and §7 decision 3, DECISIONS "precision rubric"
tests/test_precision.py:1-62 (all) -> justified: PLAN §3 "precision.py removed", §7 decision 3, steps/01-prune.md:18
tests/test_stability.py:8-16 -> tests/eval/test_stability.py:8-16
web/src/bid.test.ts:27-33 (missingWords) -> web/src/lib/intakeView.test.ts:30
web/src/bid.test.ts:35-38 (issue order) -> web/src/lib/intakeView.test.ts:54
web/src/bidView.test.ts:12-18 (bidDocs inBid) -> justified: PLAN §2 "everything is a bid"
web/src/bidView.test.ts:20-25,29-31 (doc label, doc by id) -> web/src/lib/factsView.test.ts:46-59 (labelOf, pageText)
web/src/bidView.test.ts:48-56 -> web/src/lib/factExtras.test.ts:11-20
web/src/bidView.test.ts:58-73 -> web/src/lib/factExtras.test.ts:23-37
web/src/bidView.test.ts:75-91 (reasonWords, describeEffect, optionEffects) -> tests/foundation/test_words.py:7-18 (server words) + web/src/lib/conflictsView.test.ts leadOf/originLabel
web/src/changesView.test.ts:4-35 -> web/src/lib/changesView.test.ts:4-34
web/src/chatBlocks.test.ts:8-110 -> web/src/lib/chatBlocks.test.ts (identical)
web/src/chatLog.test.ts route event -> justified: PLAN §3 (router deleted)
web/src/chatWidth.test.ts:4-17 -> web/src/lib/chatWidth.test.ts:4-17
web/src/factTokens.test.ts:4-65 -> web/src/lib/factTokens.test.ts (identical)
web/src/factsQuery.test.ts:10-12 -> web/src/lib/factsView.test.ts:15-19; :25-26 docs -> :20-22
web/src/factsQuery.test.ts:33-53 (grouping, pages, paginate) -> tests/api/test_api_facts.py:44-57,128-134 (server items); web/src/lib/factsView.test.ts:46-69 (pagesOf, countText)
web/src/factsQuery.test.ts:56-73 -> web/src/lib/factsView.test.ts:37-44
web/src/intake.test.ts:27-35 -> web/src/lib/intakeView.test.ts:23-28
web/src/intake.test.ts:37-43 (stageOf) -> web/src/lib/bidsView.test.ts:9-12
web/src/intake.test.ts:63-70 -> web/src/lib/intakeView.test.ts:30-33
web/src/intake.test.ts:86-102 -> web/src/lib/intakeView.test.ts:39-52
web/src/intake.test.ts:103-106 (waitsForSpeakers) -> justified: PLAN §5 delete list
web/src/intake.test.ts:109-127 -> web/src/lib/speakersView.test.ts:10-26
web/src/intake.test.ts:134-151,162-172 -> web/src/lib/intakeView.test.ts:63-112, wizard.test.ts:4-14
web/src/intake.test.ts:175-196 -> web/src/lib/runView.test.ts:9-47
web/src/overviewView.test.ts:8-17 (groupByCategory), :41-47 (sourceChip) -> justified: steps/07-frontend.md §4 (Overview cut to server summaries; labelOf)
web/src/overviewView.test.ts:19-21 (All) -> web/src/lib/conflictsView.test.ts:17-21
web/src/sse.test.ts:8-56 -> web/src/lib/sse.test.ts (identical)
