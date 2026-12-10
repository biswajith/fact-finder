# Where the evidence is, and the line that reads it

Everything is under the runs folder (`runs/` by default). Run these from the repository root. All of them only read.

- Every `bash` block below is checked by `tickets/check-evidence.sh`, which runs them in order against a scratch copy of
  the Durham bid. The IDs in the examples are Durham's; put in your own.
- A block marked `bash server` needs a server that is already running: set `API`, e.g. `API=http://127.0.0.1:8765`.
  Do not start a server on the real runs folder to get one (SKILL.md, safety rule 2).
- Times in every file are UTC.

## Setup

```bash
: "${RUNS:=runs}" "${BID:=durham}"
source .claude/skills/ayar/env.sh "$RUNS" "$BID"   # sets B=$RUNS/_bids/$BID and defines: doc <no> -> the result folder of that document
state() { OPENAI_API_KEY= uv run --quiet python .claude/skills/ayar/state.py "$RUNS" "$BID" "$@"; }   # the bid with the ledger replayed
```

If your shell does not keep variables between commands, start each command with these three lines.

`doc 3` prints `runs/_docs/<doc>/<result>` for document 3, from `result` in `bid.json`. It prints nothing for a
document that was never extracted. `state` reads through the app's own code, with no server and no model call.

## The bid and its documents: `_bids/<bid>/bid.json`, `files/`

```bash
OPENAI_API_KEY= uv run --quiet fact-extractor bid show "$BID" --store "$RUNS"
jq -c '.documents[] | {no, doc_id, file, playbook, issue_number, issue_date, confirmed, status, error, result, speakers_confirmed}' "$B/bid.json"
jq -c '.documents[] | select(.no == 1) | {speakers_confirmed, voices: (.voices != null), speakers: [.speakers[] | {name, side, proposed, acts_for, organisation}]}' "$B/bid.json"
ls -l "$B/files"
jq -r '.documents[] | "\(.sha256)  \(.file)"' "$B/bid.json"       # compare with: (cd "$B/files" && sha256sum *)
jq -c '.results[] | {doc_id, sha256: .sha256[:12], version, result_id, created}' "$RUNS/_docs/index.json"
```

- `status` is one of uploaded, confirmed, extracting, extracted, failed. `error` is the message of a failed read.
- A file listed in `bid.json` and absent from `files/` means no page images for that document (T11).
- Two rows for one `doc_id` in `index.json` mean it was read twice: a different `sha256` (new bytes) or `version`.

## One document's result: `_docs/<doc>/<result>/`

```bash
D=$(doc 3)
jq '{doc_id, pages, facts, playbook, version, created, sha256}' "$D/meta.json"
jq -c '.[] | select(.text | test("proposals due"; "i")) | {id, page, kind, section, text}' "$D/units.json"     # is the text there, as code cut it?
jq -c '[.[].page] | unique' "$D/units.json"                                                                    # pages that have units
UNIT=p8.t3r2
jq -c --arg u "$UNIT" '.[] | select(.id == $u) | {id, label, also, votes, flags, key, value, key_votes}' "$D/labels.json"    # the votes
jq -c --arg u "$UNIT" '.[] | select(any(.citations[]; .id == $u)) | {fact_id, category, agreement, votes, text_from, origin, status, text, source_text}' "$D/facts.json"
```

The file the model read, as text with unit IDs. No model call:

```bash
OPENAI_API_KEY= uv run --quiet fact-extractor tag "$B/files/2_durham-deal-notes.md" | head -20
OPENAI_API_KEY= uv run --quiet fact-extractor anchors "$B/files/2_durham-deal-notes.md" | head -3
```

For a PDF, an empty `tag` output means the pages have no text layer (a scan).

## The read's report: `report.json`

```bash
D=$(doc 2)
jq '{pipeline, playbook, votes, facts, output_tokens, seconds, cache_hit_calls_2_to_n, failed_calls, cut_calls, incomplete_calls, retried_calls, units_unanswered_votes}' "$D/report.json"
jq -r '.calls[] | "\(.name) \(.kind) \(.status) retries=\(.retries) in=\(.usage.input_tokens) cached=\(.usage.cached_tokens) out=\(.usage.output_tokens) \(.log | join(" / "))"' "$D/report.json"
jq -c '[.calls[] | {kind, out: .usage.output_tokens, inp: .usage.input_tokens}] | group_by(.kind) | map({kind: .[0].kind, calls: length, output_tokens: (map(.out) | add), input_tokens: (map(.inp) | add)})' "$D/report.json"
UNIT=p9.3
jq -r --arg u "$UNIT" '.calls[] | select(.kind == "state") | .name as $n | .output | split("\n")[] | select(startswith($u + "|")) | "\($n): \(.)"' "$D/report.json"    # the model's raw STATE line for a unit
jq -c '.xref' "$D/report.json"
```

- Call `status`: ok, retried, incomplete, partial, failed. A failed or incomplete LABEL call costs its units a vote; it
  does not fail the document.
- `log` holds why a call was asked again or failed, e.g. "call failed: rate limited too many times".

## What a later document does to earlier ones: `relations.json`, `relate_calls`

```bash
D=$(doc 2)
jq -c '{playbook, against, incomplete, held_refs}' "$D/relations.json"
UNIT=p1.t1r6
jq -c --arg u "$UNIT" '.units[] | select(.unit == $u) | {unit, kind, targets, votes, candidates: (.candidates | length)}' "$D/relations.json"
jq -c '.units[] | select(.kind == "DISAGREES" or .kind == "REPLACES") | {unit, kind, targets: [.targets[].unit]}' "$D/relations.json"
jq -r --arg u "$UNIT" '.relate_calls[] | .name as $n | .output | split("\n")[] | select(test(":" + $u + "\\|")) | "\($n): \(.)"' "$D/report.json"    # the model's raw RELATE line
jq -r '.relate_calls[] | "\(.name) \(.status) \(.log | join(" / "))"' "$D/report.json"
```

A raw RELATE line reads `d<no>:<unit>|KIND|d<no>:<target unit>`. RELATE has one vote per unit and answers for every
unit, also the ones labelled `-`.

## The bid as extracted: `build/`, `answers/`

```bash
FACT=f_816716ee8a
jq --arg f "$FACT" '.[] | select(.fact_id == $f) | del(.citations) + {citations: [.citations[] | {doc_no, id, page, level, visibility}]}' "$B/build/facts.json"
jq -c '.[] | select(.text | test("termination"; "i")) | {fact_id, doc_no, level, category, agreement, key, value, text: .text[:90]}' "$B/build/facts.json"    # find a fact by its words
KEY=proposal.due
jq -c --arg k "$KEY" '.[] | select(.key == $k) | {fact_id, doc_no, level, value, unit: .citations[0].id, text: .text[:90]}' "$B/build/facts.json"         # every fact that states one value
jq -c '.[] | {id, origin, reason, status, doc_id, fact_ids, title}' "$B/build/conflicts.json"
CONFLICT=d:fa67b424c6
jq --arg c "$CONFLICT" '.[] | select(.id == $c) | {id, origin, reason, status, title, description, fact_ids, doc_id, closed_by, options: [.options[].label]}' "$B/build/conflicts.json"
jq -c '[.[] | .agreement] | group_by(.) | map({agreement: .[0], facts: length})' "$B/build/facts.json"
jq '.' "$B/build/report.json"
jq -c 'to_entries[] | {pair: .key, probability: .value.probability, skipped: .value.skipped}' "$B/answers/pairs.json"
jq -c '{asked, categories: (.categories | keys)}' "$B/answers/groups.json"
```

- `build/` is never edited. `level` is 1 a buyer document, 2 the buyer on a call, 3 our side on a call, 4 deal notes.
- `conflicts.json` holds the conflicts between documents (`d:...`) and the `key` conflicts. The contradictions inside one
  document (`q:...`, origin `check` or `xref`) are derived from the Q facts: `state conflicts` lists them all.
- Search facts by the user's words (a fact's `text` is often the model's one-line statement). Search units by ID
  (`citations[].id` of the fact): a unit holds the document's own words, which may differ.
- `state values KEY` prints nothing for a key that does not exist: read the key from the fact first.
- A conflict's `description` quotes the words of the later unit. Search for those words in that document's `units.json`
  to get the unit ID.

## The bid as the user sees it: the ledger replayed

```bash
state conflicts | jq -c '{id, origin, status, title: .title[:70]}'
state values proposal.due | jq '{key, value, status, reason, fact_ids}'
state fact f_816716ee8a | jq '{fact_id, text, category, flags, status, deleted, replaced_by, stale}'
state cards | jq -c '{card, state, why, finished_at, error, cited}'
```

The same from a running server, which also knows what is in its memory (`queued` and `running` cards, jobs):

```bash server
curl -s "$API/api/status"                                  # model, has_key, runs_folder
curl -s "$API/api/bids" | jq -c '.[] | {bid_id, name, documents, facts}'
curl -s "$API/api/bids/$BID/cards" | jq -c '.cards[] | {id, state, why_stale, error}'
curl -s "$API/api/bids/$BID/values" | jq -c '.values[] | {key, value, status}'
curl -s "$API/api/bids/$BID/conflicts" | jq -c '.[] | {id, origin, status}'
curl -s "$API/api/bids/$BID/facts/f_816716ee8a" | jq '{fact_id, text, status}'
curl -s "$API/api/bids/$BID/report" | jq 'keys'           # what the Developer page shows: /bids/<bid>/developer?tab=report|costs|chat
curl -s -o /dev/null -w '%{http_code}\n' "$API/api/bids/$BID/documents/3/pages/8.png"     # 404: no page image
curl -s "$API/api/jobs/JOB_ID"                             # a reading's steps; "no such job" after a restart
```

## Changes: `ledger/corrections.jsonl`

One line per change, never edited: `id`, `at`, `source` (ui, chat; document for a choice a document made itself on a
team correction, D 7.5), `op` (add, edit, delete, undo, raise, resolve, set_value, retire, reject_relation, ungroup,
matrix), `fact_id`, `fields`, `reason`, `conflict_id`, `target`. A `retire` names the team's `set_value` it retired in
`target`. The file does not exist until the first change. A damaged line in it is skipped by the replay (the change or
undo on it is not in force); the Developer page and `problems` in `GET /api/bids/<bid>/report` name each one.

```bash
L=$B/ledger/corrections.jsonl
test -f "$L" && jq -c '{id, at, source, op, fact_id, conflict_id, target, fields}' "$L"
test -f "$L" && jq -c 'select(.source == "chat")' "$L"
FACT=f_a07201ed5b
test -f "$L" && jq -c --arg f "$FACT" 'select(.fact_id == $f)' "$L"
test -f "$L" && jq -c 'select(.at >= "2026-11-25T10:00:00Z" and .at <= "2026-11-25T11:00:00Z")' "$L"
```

## Cards: `widgets.json`

A bid that was read but whose cards were never written has no `widgets.json`: the commands print nothing.

```bash
W="$B/widgets.json"
[ -f "$W" ] && jq -c '.written | to_entries[] | {card: .key, finished_at: .value.finished_at, reason: .value.reason, error: .value.error, cost: .value.cost, cited: (.value.cited | length), unchecked: (.value.unchecked | length)}' "$W"
[ -f "$W" ] && jq -c '.written.dates | {finished_at, cited, unchecked, answer: .answer[:200]}' "$W"
FACT=f_816716ee8a
[ -f "$W" ] && jq -c --arg f "$FACT" '.written | to_entries[] | select(.value.cited | index($f)) | {card: .key, finished_at: .value.finished_at}' "$W"    # cards that cite a fact
true
```

`state` is not in the file: `state cards` computes it (`not written`, `failed`, `done` or `stale`, and why); only a running
server knows `queued` and `running`. `error` set means the last write failed and the answer is the old one, if any.
The card's own turn is in `cards/<card>.jsonl` (the chat's log format).
Facts the team added are asked about, once the bid is quiet, in `cards/_new_facts.jsonl`: one line per request, `{at, facts: [fact IDs asked about], cards: {card: probability}, queued: [cards written again for `facts_added`], threshold, call: {model, seconds, input_tokens, output_tokens}, error}`. A card missing from `cards` was not answered; a line with `error` answered nothing and the facts are asked again at the next change. "A new fact did not change a card" starts here:
```bash
[ -f "$B/cards/_new_facts.jsonl" ] && jq -c '{at, facts, cards, queued, error}' "$B/cards/_new_facts.jsonl"
```

## The outline: `chat/outlines/<id>.json`

An outline is made by the chat's `outline` tool (a bid manager's "make the outline of the response") and kept as one record per
outline, `o_<ten hex digits>.json`, beside the chat's tables, charts and calendars. The ID comes from the record's own
content (`src/fact_extractor/outline/stored.py:61` `def latest_outline` picks the bid's latest: the latest `created`, then the longer
`answered_from` chain). A change in words, an answer to a question or a withdrawal stores a new outline and leaves the old one;
`o_<id>.closed.json` holds the questions answered with no change (no new outline is stored for those). A bid that was never given an
outline has no `chat/outlines/` folder, and the commands print nothing. What each field means is in `docs/outline-how-it-works.md`
section 8.1.

```bash
OL=$B/chat/outlines
ls "$OL" 2>/dev/null || echo "no outline was made"
ls "$OL"/o_??????????.json >/dev/null 2>&1 && jq -c '{id, created, version, about, answered_from, parts: (.parts | length), questions: (.questions | length), instructions: (.instructions | length)}' "$OL"/o_??????????.json
O=$(ls "$OL"/o_??????????.json 2>/dev/null | head -1 || true)     # put the outline's own file here: the latest is the one with the latest `created`
[ -n "$O" ] && jq -r -s 'max_by(.created) | .id' "$OL"/o_??????????.json                                                       # the bid's latest outline
[ -n "$O" ] && jq '{id, version, created, model, about, built_from, answered_from, due, prescribed: {answer: .prescribed.answer, parts: .prescribed.parts, problems: .prescribed.problems}, totals}' "$O"
[ -n "$O" ] && jq -c '.parts[] | {key, title, buyer_title, kind, proposed, from, group, items: (.items | length), also: (.also | length), returned_as, guidance, split: .plan.split.decision, subsections: (.plan.split.subsections | length), plan_faults}' "$O"
LABEL=R12
[ -n "$O" ] && jq -c --arg l "$LABEL" '.items[] | select(.label == $l) | {label, list, text: .text[:100], heading, main, places, where, status, reason, same_as, fact_ids}' "$O"
[ -n "$O" ] && jq -c --arg l "$LABEL" '{before: .repair.before.placements[$l], after: .repair.after.placements[$l]}' "$O"      # where the first draft put it, and where the check left it
[ -n "$O" ] && jq -c '.items[] | select(.where | IN("left_out", "no_response", "sending", "not_criteria", "not_placed")) | {label, where, status, reason, text: .text[:80]}' "$O"
[ -n "$O" ] && jq -c '.repair | {turns, parts_before, parts_after, places_added, places_removed, items_moved}' "$O"
[ -n "$O" ] && jq -c '.repair.findings[] | {id, check, state, parts, labels, what: .what[:110]}' "$O"
[ -n "$O" ] && jq -c '.repair.changes[] | {turn, tool, finding, did: .did[:110], reason: .reason[:90]}' "$O"
[ -n "$O" ] && jq -c '.repair.refusals[] | {turn, tool: .call.tool, finding: .call.finding, message: .message[:140]}' "$O"
[ -n "$O" ] && jq -c '.repair.review_dropped[]? | {part, why: .why[:120]}' "$O"
[ -n "$O" ] && jq -c '.instructions[] | {id, source, words, at, state, reason, did, guidance, withdrawn_at}' "$O"
[ -n "$O" ] && jq -c '.questions[] | {finding, question, options: [.options[] | {key, text, change}]}' "$O"
[ -n "$O" ] && jq -c '.answers[] | {finding, option, answer, state, changed}' "$O"
CLOSED=${O%.json}.closed.json
[ -n "$O" ] && { [ -f "$CLOSED" ] && jq . "$CLOSED" || echo "no question was closed with no change"; }
[ -n "$O" ] && jq -c '{faults: [.faults[] | {step, fault: .fault[:120]}], calls}' "$O"
[ -n "$O" ] && jq -r '.markdown' "$O" | head -40
true
```

- `where` says what became of an item: `in_parts` (a part answers it), `group`, `whole`, `left_out` (conduct rules), `sending`
  (packaging and sending), `no_response` (it asks nothing), `not_criteria` (an evaluation statement that scores nothing),
  `not_placed`. `main` is the one part that answers an item in full; `places` holds it and the parts that only mention it.
- `repair.findings[].check` is K1 to K6 (code), M1 to M4 (model) or I (the customer's instruction); `state` is open, fixed,
  asked, left or not settled. Each change has the `finding` it was made for, so the whole story of an item is: its
  `repair.before` placement, the `changes` and `refusals` that name it, then its `repair.after` placement.
- `markdown` is the text the customer downloads as `outline.md` (the open conflicts are added to it when it is served).
  An instruction's `guidance` names the part, group or "whole" its words guide; the part's `guidance` lists the instruction IDs.
- A part's `plan` may be null or hold `plan_faults`: the plan step asked twice and what is still wrong stays there. The
  record also keeps the faults of every other step in `faults` (`step`, `fault`; "first pass: ..." is what was wrong the first
  time and was then put right) and the number of calls by step in `calls`.
- `built_from` is a fingerprint of the bid's items, their places, the buyer's parts and the due date. **Whether the outline is out of
  date is not on disk**: it is worked out when it is read (`src/fact_extractor/outline/gather.py:259` `def changed_since`). Ask a
  running server, below.

The same from a running server, which also tells whether the outline is out of date and whether it can be changed in words:

```bash server
curl -s "$API/api/bids/$BID/outline" | jq '{id, created, stale, editable, answerable}'     # 404: no outline was made
curl -s "$API/api/bids/$BID/chat/outlines/OUTLINE_ID" | jq '{id, latest, answerable, parts: (.parts | length)}'
curl -s "$API/api/bids/$BID/chat/outlines/OUTLINE_ID/outline.md" | head -20
```

An outline is made and changed only as a step of a chat turn, so what the customer said and what the tool answered are in the
chat's log (`outline`, `get_outline`, `answer_outline`, `edit_outline`), with the faults code flagged for the turn:

```bash
SESSION=$(jq -r '.session_id' "$B/chat/current.json" 2>/dev/null || true)
C=$B/chat/$SESSION.jsonl
[ -f "$C" ] && jq -c 'select(.event == "tool" and (.name | IN("outline", "get_outline", "answer_outline", "edit_outline"))) | {at, turn_id, name, ok, args, summary: (.summary | tostring | .[:200])}' "$C"
[ -f "$C" ] && jq -c 'select(.event == "fault" and .kind == "unbacked_refusal")' "$C"
true
```

## The chat: `chat/<session>.jsonl`, `chat/current.json`

One file per conversation. Lines with `"event": "message"` are the conversation; the others are the turn log.

```bash
ls "$B/chat" 2>/dev/null || echo "no chat was used"
SESSION=$(jq -r '.session_id' "$B/chat/current.json")
C=$B/chat/$SESSION.jsonl
jq -r 'select(.turn_id and .event == "user_message") | "\(.at) \(.turn_id) \(.text)"' "$C"                       # the turns
TURN=t_91be20c4a7
jq -c --arg t "$TURN" 'select(.turn_id == $t and (.event | IN("user_message", "route", "feedback", "plan", "tool", "assistant_message", "turn_end"))) | del(.session_id, .planning)' "$C"
jq -c 'select(.event == "plan") | {at, turn_id, kind, status, ask_reason, assumed, changes, steps: [.steps[]?.step]}' "$C"         # what each plan listed, and whether it waited
jq -c 'select(.event == "feedback") | {at, turn_id, verdict, source, confidence, plan}' "$C"                                 # the judge's reading of the user's reply
jq -c 'select(.event == "tool" and (.name | IN("edit_fact", "delete_fact", "restore_fact", "resolve_conflict", "add_fact", "set_value", "raise_conflict"))) | {at, turn_id, name, ok, args, summary}' "$C"
jq -c 'select(.event == "turn_end") | {at, turn_id, totals, error}' "$C"
jq -c 'select(.event == "fault") | {at, turn_id, kind, detail}' "$C"                                                        # what code flagged in a turn, with no model call
```

A `fault` event is a flag, not a verdict (written by code at the end of a turn; `chat/faults.py`, D 9.55; turns logged before it have none):

- `unbacked_refusal`: an outline edit ended "not applied" and no tool refused anything for it (`instruction`, `reason`).
- `raw_code`: the reply the user reads shows an internal ID as plain text (`code`).
- `user_repeats`: the user's message says the turn before failed ("still", "again", "didn't", "I meant"...) or nearly repeats an
  earlier message; `previous_turn_id` is the turn it points at.
- `change_not_made`: the plan listed changes, or a change tool worked, and nothing was written (`ids`, `tools`).
- `empty_reply`: a model call that writes the reply gave nothing back and no later call wrote it (`seqs`); a cut loop draft that compose replaced is not one.

To tie a ledger entry to its turn: same second in `at`, and the entry's `fact_id` in the `args` of a `tool` event of
that turn. Nothing stronger is recorded (gap G1).

## Two readings of one document

```bash
A=$(doc 3)/facts.json
OPENAI_API_KEY= uv run --quiet fact-extractor eval stability "$A" "$A" | head -4
jq -n --slurpfile a "$A" --slurpfile b "$A" '($b[0] | map({key: .fact_id, value: .category}) | from_entries) as $second | [$a[0][] | select($second[.fact_id] != null and $second[.fact_id] != .category) | {fact_id, first: .category, second: $second[.fact_id], votes_first: .votes, agreement_first: .agreement}]'
```

Put the two facts files in place of `$A`. The first line gives the agreement numbers; the second lists the facts whose
code changed, with the first reading's votes: split votes (`2/3`, `1/3`) are expected to move, `3/3` are not.

## The code and the decisions

```bash
git rev-parse --short HEAD
grep -n '^## ' docs/DECISIONS.md | head -30          # the sections; an entry "D 7.3" is item 3 under "## 7."
```
