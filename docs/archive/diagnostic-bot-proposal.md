> Archived (2026-12-05): built, or superseded. The code as built is described in the ayar skill (.claude/skills/ayar/) and docs/AGENTS.md.

# Ayar: a diagnostic bot for fact-extractor (proposal)

Status: built. Ayar is the skill in `.claude/skills/ayar/` (`SKILL.md`, `TICKETS.md`, `EXPECTED.md`, `EVIDENCE.md`,
`HANDOFF.md`, test tickets K01 to K12), and `tests/test_ayar_citations.py` checks its `file:line` and `D x.y` pointers.
This is the design it was built from, written 2026-11-26 against the `rewrite` branch before it merged into `main`; the
skill files are the current version where the two differ. How Ayar fits with the app's own agents: [AGENTS.md](AGENTS.md).

Ayar lives in this repository. A developer who has never seen fact-extractor gives Ayar a support ticket raised by a
bid manager or a bid writer. Ayar walks them through the evidence on disk and in the API. It ends with a verdict (the
problem is in this app, the evidence points elsewhere, or it is unclear) and a handoff that carries the evidence.

Paths are relative to the repository root. `file:line` citations were checked against the worktree on 2026-11-26.
DECISIONS is cited by section number (`D 7.3`). The entries were renumbered when `docs/DECISIONS.md` was rewritten on 2026-12-05
(old sections 16 to 20 moved into sections 7 to 15, `## Measurements` and `## Open gaps`); `c6ca74a:docs/DECISIONS.md` keeps the old numbers.

---

## 1. The existing bots, and what to reuse

**I could not find them on this machine.** I searched `/home/biswa/workspace/` (12 repos) and `~` for:

- `CLAUDE.md`, `AGENTS.md`, `.claude/agents|skills|commands`;
- the words "Timothy", "diagnos", "CSO" and "handoff".

There is no form-service or asset-API repo here. The only hit for "Timothy" is a CSV row in a test fixture. What
exists:

- The only memory of the bots is `~/.claude/projects/-home-biswa-workspace-fact-extractor/memory/project-diagnostic-bots.md`.
  It says Timothy answers to "Timothy, do this", introduces itself at the start, and ends a ticket with a verdict and an
  evidence handoff.
- The closest local example of an in-repo bot is `nexus/.claude/skills/security-audit/`. It is a Claude Code project
  skill: `SKILL.md` has a front-matter `name` and `description`, a short body with the operating modes and safety rules,
  and one reference `.md` per topic (`HUNTING.md`, `VALIDATION-AND-REPORTING.md`, ...). Validators (`validate-findings.cjs`)
  check its output against `report-schema.json`.

So this proposal works the format out from first principles and borrows three patterns from security-audit:

1. A short `SKILL.md` that loads first, with reference files read only when a ticket needs them.
2. An explicit "guidance vs full run" switch, with safety rules stated before any steps.
3. A fixed output schema for the final report. For Ayar, that is the handoff.

**Action for the owner:** point Ayar's author at the Timothy repo before Phase 1. If Timothy is a CLAUDE.md section or
an agent rather than a skill, keep Ayar's content (sections 3 to 6) and change only the wrapper. The wrapper is the
cheap part.

## 2. Format, location, invocation, introduction

### Format: a Claude Code project skill, plus one pointer in CLAUDE.md

```
.claude/skills/ayar/
  SKILL.md          when to load, introduction, safety rules, the intake, the evidence map, the router to the trees
  TICKETS.md        one decision tree per ticket class (section 3 below)
  EXPECTED.md       "by design" list, each entry with its DECISIONS source (section 4)
  EVIDENCE.md       where every artifact lives and the jq/CLI line that reads it (section 3.0)
  HANDOFF.md        the handoff template (section 6)
  tickets/          made-up tickets with their expected verdicts, for testing Ayar (section 7)
CLAUDE.md           one line: "When someone writes 'Ayar, ...', load the `ayar` skill."
```

Why a skill and not a subagent:

- Ayar has to ask the developer questions, show them evidence and wait for their answer. A subagent runs in the
  background and returns only a summary, so it cannot hold that conversation. A skill runs in the main conversation.
- A subagent is still worth having later for the broad sweep. Phase 3 adds `.claude/agents/ayar-evidence.md`: given a
  bid and a fact or conflict ID, it reads the eight files below and returns the trace. Until the `bid trace` command
  exists (gap G3), this keeps file dumps out of the main conversation.

**Blocker to fix first: `.claude/` is ignored by git** (`.gitignore`, the line `.claude/` under "secrets and local
environment"). A skill put there would never be committed. Change that line to:

```
.claude/*
!.claude/skills/
!.claude/agents/
```

Personal `settings.local.json` stays ignored.

### Invocation

- "Ayar, look at this ticket: <pasted text>", or "Ayar, why does Durham show two due dates?". The skill's `description`
  names "Ayar" and the ticket words (fact missing, wrong date, conflict, chat changed, cost, stuck, upload refused,
  summary out of date), so it also loads when the name is left out.
- `/ayar` works as well, because a project skill can be invoked by name.

### Introduction (the first thing Ayar says, every session)

> I'm Ayar, the diagnostic guide for fact-extractor. That's the app a bid manager and a bid writer use to pull cited
> facts out of RFPs, addenda, call transcripts and deal notes. Give me a ticket and I'll walk you through the evidence
> on disk, step by step. At the end you get a verdict (the problem is in the app, it isn't, or we can't tell yet) and
> a handoff you can paste into the ticket.
> I only read. Before anything that would spend API tokens or change a bid, I'll ask, and I'll work on a copy of the
> runs folder.
> First: paste the ticket, and tell me which bid it is about.

### Safety rules (top of SKILL.md, before any step)

1. **Read-only by default.** These commands only read:
   - `fact-extractor tag`, `anchors`, `bid show`, `bid speakers <bid> <no>` with no sides given;
   - `eval score`, `eval stability`, `eval bid`, `eval chat --list`;
   - GET routes, jq over `runs/`.
2. **Ask first, and work on a copy**, before anything that spends tokens or changes a bid:
   - `bid run`, `bid add`, `extract` (it reads a new file);
   - `eval chat` without `--list`, `eval label-annotate`;
   - any POST, PATCH or DELETE route;
   - `scripts/rebuild_bid.py`.

   Copy with `cp -r runs "$SCRATCH/runs"` and pass `--store "$SCRATCH/runs"` (or `fact-extractor web --runs ...`).
3. **Deal notes and calls are internal.** `playbooks/deal-notes.md:15` has `visibility: internal`. A handoff that leaves
   the team quotes only external citations, or says that it leaves internal ones out (D 4.4).
4. **No real key in tests.** Run with `env -u OPENAI_API_KEY` unless the developer agrees to spend tokens. Without a key,
   `bid run` rebuilds from what is stored (`cli.py:283-286`).

---

## 3. The diagnosis flow

### 3.0 Intake (every ticket)

Ayar asks the developer these, one or two at a time, and fills in what it can find itself:

| # | Question | Why | Where Ayar looks if they don't know |
| --- | --- | --- | --- |
| 1 | The ticket text, word for word | The verdict is about what was asked | — |
| 2 | Which bid? | Everything is under `runs/_bids/<bid>/` | `GET /api/bids`; `ls runs/_bids` |
| 3 | Which fact, conflict, page or chat message? A link with `?fact=f_...` is best | Turns the ticket into IDs | the URL (`/bids/:id/facts?fact=f_...`, D 14.13); search `build/facts.json` for the words |
| 4 | When did they see it? | Matches the ledger (`at`) and chat events (`at`) | — |
| 5 | What did they expect, and where does it say so (document and page)? | Separates "the app is wrong" from "the source says otherwise" | — |
| 6 | Which server and runs folder? | A server started elsewhere reads another `runs/` | `GET /api/status` gives `runs_folder`, `model`, `has_key` (`api/bids.py:21-24`) |
| 7 | Was the server restarted since? | Jobs and the summary queue are in memory | — |

Then **orient**. These are always the same five reads:

```bash
B=runs/_bids/<bid>
uv run fact-extractor bid show <bid> --store runs                  # documents in issue order and what each still needs
jq -c '.documents[]|{no,doc_id,playbook,issue_number,issue_date,confirmed,status,error,result,speakers_confirmed}' $B/bid.json
jq -r '"\(.pipeline) \(.playbook) failed=\(.failed_calls|length) cut=\(.cut_calls|length) incomplete=\(.incomplete_calls|length)"' runs/_docs/*/<result>/report.json
wc -l $B/ledger/corrections.jsonl 2>/dev/null; ls $B/chat 2>/dev/null
jq -c '.[]|{id,origin,reason,status,title}' $B/build/conflicts.json
```

**The evidence map** (EVIDENCE.md). Each artifact, where it lives (`store/layout.py:1-14`), and the question it
answers:

| Artifact | Path | What it settles |
| --- | --- | --- |
| Manifest | `_bids/<bid>/bid.json` | type, issue number and date, `confirmed`, speakers and sides, `voices`, `status`, `error`, `result` per document |
| Uploads | `_bids/<bid>/files/<no>_<name>` | the exact bytes read; `sha256` is in the manifest |
| Units | `_docs/<doc>/<result>/units.json` | what code cut: id, page, section, text, kind, bbox, speaker, side |
| Labels | `.../labels.json` | per unit: `votes` (one per pass), `label`, `also`, `flags`, `key`, `value`, `key_votes` |
| Doc facts | `.../facts.json` | facts as extracted: `agreement`, `text_from` (`model` or `rfp`), `origin`, `problems`, `status` |
| Doc report | `.../report.json` | `pipeline`, counts, `seconds`, `output_tokens`, `cache_hit_calls_2_to_n`; per call: `name`, `kind`, `status` (ok, retried, incomplete, partial, failed: `extract/calls.py:26`), `usage`, `retries`, `log`, **raw `output`**; `relate_calls`; `xref` |
| Relations | `.../relations.json` | RELATE per unit: `kind`, `targets`, `candidates`; `incomplete`; `held_refs`; `against` |
| Result index | `_docs/index.json` | doc_id + sha256 + version → result (`store/results.py:1-8`) |
| Bid build | `_bids/<bid>/build/facts.json`, `conflicts.json`, `report.json` | derived by `bid.build`, never edited: `level`, `doc_no`, `relations`, `replaced_by`, `stale`, `group_id`, citations with `visibility` |
| Bid answers | `_bids/<bid>/answers/groups.json`, `pairs.json` | GROUP outputs per category (with raw call output); pair-check probabilities, `skipped` |
| Ledger | `_bids/<bid>/ledger/corrections.jsonl` | every change: `id`, `at`, `source` (ui, chat), `op`, `fact_id`, `fields`, `reason`, `conflict_id`, `target` (`ledger/entries.py:1-9`) |
| Summaries | `_bids/<bid>/ledger/summaries.json` | per section: `rows` (text, `fact_ids`, `checked`), `generated_at`, `input_hash`, `error`, `cost` |
| Chat | `_bids/<bid>/chat/<session>.jsonl`, `chat/current.json` | events `user_message`, `route`, `feedback`, `plan`, `llm_call`, `consistency_check`, `tool`, `assistant_message`, `turn_end`, each with `session_id`, `turn_id` and `seq` (`chat/log.py:1-20`) |
| Developer page | `/bids/:id/developer?tab=report\|costs\|chat` | the same reports, plus `GET /api/bids/{bid}/report` (`api/dev.py:37`) |
| Jobs | in memory only: `GET /api/jobs/{job}` | the steps of a reading; **lost on restart** (`bid/jobs.py:54-60`) |

### 3.1 The trees

Each step names the evidence, then what each outcome means. Each leaf ends in **APP**, **NOT APP** (with who owns it),
**BY DESIGN** (an entry in EXPECTED.md, told to the user as "this is how it works, and here is why") or **UNCLEAR**.

---

#### T1 "A fact is missing"

1. **Is the text in the document as code cut it?** Find the words in `units.json`, e.g. `jq -c '.[]|select(.text|test("insurance";"i"))|{id,page,text}'`.
   For a PDF, also run `uv run fact-extractor tag <file>` on the upload in `files/`.
   - Not in any unit, and the PDF page has the words only as an image: **NOT APP: scanned page.** Text-only PDFs are
     in scope; scanned pages are not (`read/pdf.py:3-4`). A fully scanned file fails with "the document has no text"
     (`bid/process.py:253-254`); a partly scanned one just has no units on those pages. Compare `meta.json` `pages`
     with the pages that have units. Owner: the user, who needs an OCR'd file.
   - Not in any unit, though the PDF has a text layer: **APP: reader.** Check `tag` and `anchors` first. If the text or
     IDs are wrong there, no prompt fixes it (README "Using it"). Owner: `read/`.
   - Glued words ("TheproponentmustbeanOracleapproved") in a table row: **APP, regression** of D 1.5.
2. **What did the votes say?** `jq -c '.[]|select(.id=="<unit>")|{label,votes,flags}' labels.json`
   - `["-","-","-"]`: the model judged it not a point, unanimously. **BY DESIGN** if it is boilerplate. Otherwise
     **APP: labelling quality**. Owner: the playbook. The fix must be a general rule, never a case patch, and with no
     wording from the test RFPs (D 0.4, D 0.5).
   - A `?` vote, or a LABEL call `incomplete` or `failed` in `report.json` covering that unit: the unit lost a vote
     (D 2.11, D 2.13). Look at the call's `log`. A failure with "rate limited too many times" or an API error is
     **NOT APP: provider (OpenAI)**. See T7.
   - `"="` (continuation): the text is on the fact it continues, which can be up to 3 units back (D 2.7). Look for it
     there: **BY DESIGN**.
   - Coded, but the fact is hidden: check `replaced_by`, the `replaced` flag, the "Hide replaced" filter (D 14.5) and the
     view switch (Bid hides post-award facts unless risky or with an amount, D 14.6).
3. **Was it deleted?** `grep '"fact_id": "<id>"' corrections.jsonl` with `op` `delete`. `source` says who: ui or chat.
   **NOT APP: a user action**, or T5 if the chat did it.
4. **Is it in a group?** A list or "same" group shows as one card (D 3.9). The fact exists. **BY DESIGN** (UI).

#### T2 "A fact is wrong": wording, category, flag

1. **Wording.** Compare `text`, `text_from` and `source_text`.
   - `text_from` is `rfp`: the RFP's own words are shown, because a figure was not in the units or the statement dropped
     a qualifier (D 5.8, D 3.13). **BY DESIGN.**
   - `text_from` is `model` with a wrong figure: the figure check should have stopped it. **APP**, high priority. Attach
     the STATE line from `report.json` (the call `STATE<n>` whose `output` has the unit ID) and the `normalize` inputs.
2. **Category.** `votes` and `agreement`.
   - `2/3` or `1/3`: a split vote, the "check this" marker. With no majority, the earliest code in precedence wins:
     X, G, D, S, E, C, R, B (D 2.5, `extract/label.py:4`, `:159`). On Durham, 17 facts are `1/3`, e.g. votes
     `['=','-','B']` gave B. **BY DESIGN**: a missed fact costs more than an extra one.
   - `3/3` and wrong: **APP: playbook quality**, same rule as T1.2.
3. **Flags.** `mandatory` and `desirable` come from modal verbs in code, only for R, S, G, C and X (D 2.8). "Describe
   your approach" is not mandatory. **BY DESIGN.** `post-award`, `risk` and `unclear` are voted; check `flags` against
   the votes in `labels.json`.
4. **Level or side wrong** (a call fact at L3 that should be L2): check the speaker's `side` and `acts_for` in
   `bid.json`. An adviser acting for the buyer counts as buyer (D 7.23). The user confirmed every side before reading,
   so this is **NOT APP: user input**, unless the confirmed side and the fact's level disagree.

#### T3 "The date (or value) on the Overview is wrong"

The Overview's cards come from the summaries; its counts come from the facts (`api/summaries.py:48-62`). Key dates is
the `dates` section, written by the model with one row per event, its date and time checked (D 10.9).

1. Find the row: `jq '.sections.dates.rows[]' summaries.json`, then its `fact_ids` and `checked`.
2. `checked: false`: the UI shows the cited facts marked "Not verified" (`summaries/check.py:3-4`). **BY DESIGN.** The
   check worked.
3. `checked: true`, but the cited facts disagree with each other: this is not a summary bug. Go to the facts' `key` and
   `value`, and to `GET /api/bids/{bid}/values`. On Durham, `proposal.due` has five facts: the RFP says 2 pm
   (`p8.t3r2`, L1), the deal notes say 5 pm (`p9.3`, L4) and also 2 pm (`p9.13`), and the row says "sources disagree on
   the time". The current value is settled in code: the level first, then the later document (`bid/keys.py:1-22`,
   D 8.2). **BY DESIGN.** The user decides through the open conflict.
4. The row is older than a change the user made: see T9.
5. The value is wrong at its source (the RFP itself says the other date): **NOT APP**. Point to the citation, page and
   unit.

#### T4 "This conflict makes no sense" (or "it missed a conflict")

1. `jq '.[]|select(.id=="<conflict>")' build/conflicts.json`. Read its `origin` (check, xref, relate, ladder, pair,
   consistency, key or raised: D 7.36) and its `reason`.
2. By origin:
   - **ladder / relate**: open the later document's `relations.json`, find the unit with `kind: DISAGREES` or
     `REPLACES` and the target, then its line in `report.json` under `relate_calls[].output`.
     - RELATE is one vote per unit, has never been measured on a real addendum, and answers even for `-` units (D 7.10,
       D 7.25, "Never measured").
     - A wrong DISAGREES is **APP: RELATE quality** (known weak area). The user can work around it: "Keep the RFP fact",
       or reject the relation (`POST /relations/{rid}/reject`).
   - **key**: two buyer sources hold different figures for one key, and the rule says a person decides (D 8.2).
     **BY DESIGN.**
   - **check / xref**: the Q fact's `origin`, and `xref` in `report.json`. External references and attachments missing
     from the PDF are never errors (D 6.5).
   - **pair**: `answers/pairs.json` probability ≥ 0.7. The 0.5 to 0.7 band only marks the fact `stale = "may conflict"`
     (`bid/pairs.py:14`, `:39-40`), and those thresholds are unmeasured.
   - **consistency**: raised when a fact was added or edited, at probability ≥ 0.7 over the top 8 related facts
     (`ledger/consistency.py:32`, D 11).
   - **raised**: the chat or the user raised it. Go to T5.
3. "It missed a conflict": the ladder never auto-replaces below L1 (D 7.3); two L1 documents issued together give a Q
   fact, not a replacement (`bid/ladder.py:7`); a check that failed or had no key is `skipped` (D 7.19). Check
   `pairs.json` for `skipped`, and the `--no-check`/`--no-xref` options.
4. A resolved conflict that came back "with a note": a later document reopened it, on purpose (D 7.16).

#### T5 "The chat changed something I didn't ask for" (or didn't do what I asked, or keeps asking for approval)

1. Ledger: `jq -c 'select(.source=="chat")' corrections.jsonl` around the ticket's time. Get `op`, `fact_id`, `fields`,
   `reason` and `at`.
2. Chat log: find the session with `chat/current.json` or the newest file in `chat/`. Then the turn: `user_message` →
   `plan` (its `changes`, `assumed`, `ask_reason`, `status`) → `tool` events (name, args, ok) → `assistant_message`.
   - **Today the only link between a ledger line and its turn is the time and the fact ID in the tool's clipped args.**
     That is gap G1.
3. Judge it:
   - The change is in the plan's `changes`, and the plan waited and was approved (`feedback` with the judge's verdict):
     the user said yes. **NOT APP: user approval.** Show them the plan text.
   - The change is in `changes` but the plan did not wait: approval is `risky` by default, and it stops only for a
     record (call or notes) fact, more than one fact, a conflict resolve, or an `assumed` guess (`chat/plan.py:63-81`,
     D 9.19). A single edit of one RFP fact runs without asking. **BY DESIGN**, adjustable with
     `FACT_EXTRACTOR_CHAT_PLAN_APPROVAL=always`.
   - The change is **not** in `changes`: the guards refuse unlisted changes (`chat/guards.py:1-10`, `:58`). If the
     ledger shows one anyway, **APP: guard bypass**, high priority.
   - One value changed in one place but not another: a known weakness, 1 in 5 runs (D 9.20). A keyed value should go
     through `set_value` (D 9.2 rule 13). **APP: known, measured.**
   - "Keeps asking": `always`, or every plan touches a record or several facts. **BY DESIGN.**
4. Undo is on the Changes page; an undo cannot itself be undone (D 9.1).

#### T6 "It cost too much"

1. Reading: each document's `report.json`. Sum `usage` per `kind`. About 50k output tokens for an RFP, two thirds of it
   the three label votes (D 13.3). Reasoning makes a label pass about 11k output tokens (D 2.15).
   `cache_hit_calls_2_to_n` is the share of calls 2 to n that hit the cache. The first call warms the cache, so its
   `cached_tokens` is 0 (D 13.2).
2. Price: `llm/cost.py:30-37`: $0.10 input, $0.01 cached, $0.50 output per million tokens, with a surcharge above 272K
   input. Compare with the estimate the confirm step showed (`POST /api/bids/{bid}/plan`, `bid/plan.py:120`).
3. A document read twice: the result is found by doc_id, sha256 and version (`store/results.py:1-8`). A bump of
   `extract/pipeline.py:41` (`VERSION`) or of the playbook version orphans every stored result, by design (D 3.11).
   A new upload with different bytes is a new result.
4. Chat: `turn_end.totals.cost_usd` per turn; a normal turn costs $0.0001 to $0.0015 (D 13.6). Summary rebuilds are
   in `summaries.json` `cost`.
5. A real charge far above the sum of logged `usage`: **NOT APP** (provider billing), or calls made outside the app.
   The CallLog records every call the app makes (`llm/calllog.py:1-5`).

#### T7 "The reading got stuck" or "failed"

1. `bid.json`: per document `status` (uploaded, confirmed, extracting, extracted, failed: `bid/manifest.py:24`) and
   `error`.
2. `failed` with an `error`: the message is the cause, as written (`bid/process.py:243-246`). A failed document does
   not stop the others (D 7.26).
   - "the document has no text": go to T1.1 (scanned).
   - `CallFailed: rate limited too many times`, an API error or a timeout: **NOT APP: provider**. The retry policy is 5
     backoffs for 429s, one retry for errors, a 120 s timeout (`llm/retry.py:20-24`).
3. `extracting` with `result: ""`, and `GET /api/jobs/{job}` unknown or the server restarted: the job died with the
   process. Jobs live only in memory (`bid/jobs.py:54-60`), so nothing on disk says how far it got. Two follow-on
   problems, both **APP, likely bug**:
   - `BidDocument.done` counts `extracting` as done (`bid/manifest.py:104-105`), so the document can no longer be
     removed (`bid/intake.py:64-65`) or retyped (`:192`).
   - `bid run` re-reads it, because `todo` keys on `not d.result` (`bid/process.py:307`). That recovers, at a token
     cost.
4. Still `running` after a long time: look at the job's steps. "queue waiting" means an earlier job of the bid is
   running, one at a time by design (`bid/jobs.py:70-71`, D 7.26).
5. Never started: `check_ready` refuses with the missing items (`api/jobs.py:72-80`). Go to T8.

#### T8 "My upload was refused" (or "it won't let me extract")

The message reaches the user as `{"detail": ...}` (`api/errors.py:26-28`). Ask for its exact words.

| Message | Where | Verdict |
| --- | --- | --- |
| "this file type is not supported" | `api/documents.py:22`, `:50-51` | BY DESIGN: .pdf .docx .json .txt .md .csv .xlsx only |
| "the file is larger than 100 MB" (413) | `api/documents.py:21-31` | BY DESIGN |
| "the file is not a PDF" / "not a readable PDF" / "could not be read" | `read/check.py:8-50` | NOT APP: damaged or mislabelled file |
| "this file is already in the bid" | `bid/intake.py:41-42` | BY DESIGN: same sha256 twice (D 7.9) |
| "... has N units; the limit is 20000" | `read/files.py:14`, `:58-59` | BY DESIGN |
| "these documents are not ready: d3: speakers not confirmed" | `bid/intake.py:309-334` | BY DESIGN: the readiness gate (D 7.8). A call needs speakers read and every side confirmed; an addendum needs an issue number and date; a reissue needs its previous version |
| "speakers not read yet" | same | finding the speakers needs an API key (README). NOT APP if `has_key` is false |
| "confirm must be true ..." | `api/jobs.py:85` | the UI asks before spending tokens. BY DESIGN |

#### T9 "The summary is out of date" (or "Not verified")

1. `GET /api/bids/{bid}/summaries` gives, per section, `stale` and `updating` (`summaries/service.py:56-61`).
2. `stale: true, updating: false` after a restart: the rebuild queue is in memory, and only sections that already have
   rows rebuild by themselves (D 10.6). Contract and requirements are written only when asked. **BY DESIGN.** Use
   Generate.
3. `error` set: the rebuild failed and kept the old rows (`summaries/service.py:148-160`). The message says why, e.g.
   no key (`ModelUnavailable`) or a provider error. **NOT APP** if it is the provider.
4. Fresh, yet a fact the user changed is not reflected: compare `input_hash` with what the facts give now. Deleted and
   replaced facts are left out (D 10.8). **APP** if the fingerprint missed a change (`summaries/fingerprint.py:1-5`).

#### T10 "Two runs gave different facts"

1. Same bytes, same version: the stored result is reused, so the facts cannot differ (D 0.6). Check `index.json` and
   `result` in the manifest. If they differ, a re-read happened: `--refresh` or a version bump.
2. A real re-extraction: `uv run fact-extractor eval stability a/facts.json b/facts.json` (no model call). About 1 unit
   in 10 changes code, mostly on split votes (D 2.6, D 2.6). **BY DESIGN.** Compare any difference with this noise
   before calling it a regression.
3. A reissued RFP: aligned units keep their votes (D 7.21). See `alignment.json`.

#### T11 "My bid disappeared" or "the page image is blank"

1. `GET /api/status` `runs_folder`. The default is `runs`, relative to where the server was started
   (`settings.py:21`, `:63`). Another folder means **NOT APP: deployment**.
2. A page image 404 "this document has no page images": the upload is missing from `files/` (`api/pages.py:37-39`).
   **The Durham sample has this today:** `bid.json` names `3_RFP24_0031_...pdf`, which is not in `files/`. The PDF is
   at the repo root with the same sha256.

---

## 4. Known expected behaviours ("by design, and here is why")

EXPECTED.md holds these. Ayar quotes the entry and its source, then says what the user can do.

| # | Behaviour the user sees | Why | Source |
| --- | --- | --- | --- |
| E1 | Two extractions of one file differ on about 1 fact in 6 (code or borderline) | No temperature or seed; every call is a fresh sample. Results are stored and shown again instead | D 0.6; D 2.6; README |
| E2 | The same file opened again shows the same facts and costs nothing | Found by doc_id + sha256 + version | `store/results.py:1-8`; D 13.3 |
| E3 | A fact marked `2/3` (or `1/3`) | A split vote is a "check this" marker; with no majority the earliest code in precedence wins | D 2.5, D 2.6; `extract/label.py:4` |
| E4 | A heading or boilerplate is not a fact; a question in a call is not a point | Playbook reading rules | D 2 (per-type rules) |
| E5 | "Describe your approach" is not marked mandatory | `mandatory` comes from modal verbs in code, for R/S/G/C/X only | D 2.8 |
| E6 | A fact is in the RFP's own words, not a one-line statement | A figure was not in the units, or a qualifier would be dropped | D 5.8; D 3.13 |
| E7 | A call or note that disagrees with the RFP does not change it; both stay and a conflict opens | The ladder: a lower level never changes a higher one | D 7.3; `bid/ladder.py:1-16` |
| E8 | Addendum 3 uploaded before addendum 2 still applies after it | "Later" means issue order, not upload order | D 7.5 |
| E9 | Two buyer sources giving different figures make a conflict, not an automatic winner | Buyer against buyer needs a person | D 8.2; `bid/keys.py:12-17` |
| E10 | A date replaces "TBD" even from a lower level | A dated value beats a placeholder | D 8.2 |
| E11 | A call can't be extracted until speakers are confirmed | A wrong side creates false conflicts | D 7.8, D 7.23; `bid/intake.py:309-318` |
| E12 | An adviser hired by the buyer counts as the buyer | Level 2 when acting for the buyer | D 7.23; README ladder |
| E13 | The same person listed twice ("Lauren", "Lauren from Budget and Management Services") | A name is kept only as the call writes it | D 1.12; Durham `bid.json` doc 1 |
| E14 | Scanned PDFs give no facts | Text PDFs only | `read/pdf.py:3-4`; `bid/process.py:254` |
| E15 | An attachment missing from the PDF, or a law cited, is not flagged as an error | Often supplied separately | D 6.5 |
| E16 | Repeated points show as one card, list items under one title | Groups change presentation, not which facts exist | D 3.8, D 3.9 |
| E17 | Corrections never change `facts.json`; the build files stay as extracted | Append-only ledger, replayed | D 9.1; `ledger/service.py:1-12` |
| E18 | An undo can't be undone; reopening a conflict takes its edits back | Ledger rules | D 9.1 |
| E19 | The chat asks "Shall I go ahead?" for some changes and not others | `risky`: records, more than one fact, a resolve, or a guess | D 9.19; `chat/plan.py:63-81` |
| E20 | The chat refuses to edit a fact in an open conflict, once | It must resolve the conflict instead | D 9.12; `chat/guards.py:41` |
| E21 | The chat refuses an edit that drops figures | Unless the correction says it removes them | D 9.10; `chat/guards.py:86` |
| E22 | A follow-up question makes the chat search again | History holds only question and answer text | D 9.22 |
| E23 | A summary row shows facts marked "Not verified" | The row's figure was not in its cited facts | D 10.3; `summaries/check.py:3-4` |
| E24 | Contract and requirements have no summary until asked | Written only on request | D 10.2 |
| E25 | A summary stays stale after a restart | The rebuild queue is in memory | D 10.6 |
| E26 | The first call of a reading shows 0 cached tokens | It warms the cache for the rest | D 13.2 |
| E27 | Two documents dropped together: the second waits | One job at a time per bid | D 7.26; `bid/jobs.py:1-4` |
| E28 | A setting `FACT_EXTRACTOR_CHAT_PLANNING=heavy` stops the server from starting | Old modes fail loudly | D 9.34; `settings.py:81-87` |
| E29 | Export CSV for sharing lacks some facts | Facts citing only internal documents are left out | D 4.4; `api/facts.py:81-91` |
| E30 | RELATE, the 0.5 review band and the "depends" question are not trustworthy yet | Never measured on real data. Say so; don't defend them | D "Never measured" |

E30 matters: Ayar must not use "by design" to defend unmeasured behaviour. An unmeasured mechanism that gives a wrong
answer is APP (known weak area). It is never "expected".

## 5. Gaps: evidence a bot needs that the app does not record

Ranked by how many tickets each one leaves UNCLEAR, then by effort. S is under a day, M is 1 to 3 days.

| Rank | Gap | Tickets | Today | Proposal | Effort |
| --- | --- | --- | --- | --- | --- |
| **G1** | **A ledger entry doesn't say which chat turn made it** | T5 | Entries have no `session_id` or `turn_id` (`ledger/entries.py:42`); chat events do (`chat/log.py:3-4`). The link is the time plus the fact ID in clipped tool args | Add `session_id` and `turn_id` (and the plan's ID) to `make()` when `source == "chat"`; log the new entry ID in the `tool` event | S |
| **G2** | **Reading jobs leave no record, and an interrupted document stays `extracting`** | T7 | Jobs and steps live only in memory (`bid/jobs.py:54-60`); `done` treats `extracting` as done (`bid/manifest.py:104-105`), which blocks remove and retype | Append job steps to `_bids/<bid>/jobs/<job>.jsonl`; on startup, turn `extracting` with no live job into `failed: "interrupted (server stopped)"`; drop `extracting` from `done` | S–M |
| **G3** | **No single trace for a fact**: unit → votes per pass → label → STATE line → fact → relations → conflicts → group → ledger entries → summary rows | T1–T4, T9 | All the data exists, across 8 files plus raw call outputs | A read-only `fact-extractor bid trace <bid> <fact_id\|d<no>:<unit>> [--json]`. Pure reads, no model; it becomes Ayar's first step | M |
| G4 | Provider evidence: no OpenAI request ID; rate-limit waits not logged | T6, T7 | `llm/retry.py:48-52` sleeps on 429 without calling `on_retry`; `llm/openai_client.py` keeps no `x-request-id` | Log each 429 wait in the call `log`; store the request ID per attempt in `CallRecord` and the chat `llm_call` | S |
| G5 | Which model produced a result | T6, T10 | `meta.json` and `report.json` have no `model` | Write `model` and `votes` into meta and report | XS |
| G6 | Refusals aren't logged on the server | T8 | `api/errors.py` returns JSON and logs nothing | One JSON line per 4xx/5xx to `runs/_logs/server.jsonl` (route, bid, status, detail) | S |
| G7 | A scanned page is caught late or never | T1, T7 | `check_upload` accepts any PDF with pages (`read/check.py:16`); a partly scanned file gives no warning | Count pages with no text at upload; put `pages_without_text` in `report.json` and on the document card | S |
| G8 | Summary rebuild history | T9 | `summaries.json` keeps only the latest `generated_at` and `error` | Append rebuilds to a log (section, hash, error, cost) | S |
| G9 | The stored Durham bid is "converted", not produced by the new pipeline | All tests | `version` `converted/rfp@1`, report `pipeline` `units-5`; RFP upload missing from `files/` | After `scripts/rebuild_bid.py` runs on `main` (D 19), re-point Ayar's test tickets | — (data) |

The top three, G1 to G3, cost about 3 to 5 days together. They turn the UNCLEAR outcomes of T5 and T7 into decidable
ones and cut every fact ticket to one command.

## 6. Handoff template (HANDOFF.md)

```markdown
## Ticket
<ID> — "<ticket text, word for word>" — raised by <bid manager | bid writer> on <date>
Bid: <bid_id> (<name>), runs folder <path>, server model <model>, key set <yes/no>, commit <git rev-parse --short HEAD>

## Verdict: <APP | NOT APP | BY DESIGN | UNCLEAR>
One sentence. For NOT APP: where the cause is (provider, the user's file, user input, deployment).
For BY DESIGN: the EXPECTED.md entry and its DECISIONS source.

## Evidence
| # | What | Path / command | Excerpt |
|---|------|----------------|---------|
| 1 | The fact as shown | `runs/_bids/<bid>/build/facts.json` f_… | `text`, `agreement`, `level`, `status` |
| 2 | The votes | `runs/_docs/<doc>/<result>/labels.json` <unit> | `votes: [...]` |
| 3 | The model's raw answer | `.../report.json` calls[name=…].output | the one line |
| 4 | ... | | |
Internal citations (deal notes, our side of a call) are left out of a handoff that leaves the team.

## Reproduction (no model calls unless stated)
1. `cp -r runs $SCRATCH/runs` (and restore any missing upload from its source)
2. `env -u OPENAI_API_KEY uv run fact-extractor ... --store $SCRATCH/runs`
3. Expected: … Actual: …

## What the user can do now
Workaround (resolve the conflict this way, reject relation r_…, Generate the section, upload an OCR'd file, ...).

## Suggested owner
<read/ | extract (playbook) | bid (relate, ladder, keys) | ledger | summaries | chat | api/web | provider (OpenAI) | user / bid team | deployment>
plus the DECISIONS entries a fix must respect (e.g. D 0.4: a general rule, no case patch).

## Open questions
What the evidence could not settle, and which gap (G1–G9) would have settled it.
```

## 7. Test plan: made-up tickets on the Durham bid, no live calls

**Setup**, done once per test run by a script in `.claude/skills/ayar/tickets/setup.sh`:

```bash
S=$SCRATCH/ayar; rm -rf $S; mkdir -p $S; cp -r runs $S/runs
cp "RFP24 0031 for Oracle ERP Implementation Partner - Addendum 1.pdf" \
   "$S/runs/_bids/durham/files/3_RFP24_0031_for_Oracle_ERP_Implementation_Partner_-_Addendum_1.pdf"   # same sha256 47abf33f…
export OPENAI_API_KEY=   # nothing may reach the model
```

The tickets below are planted on that copy. Each has a file in `tickets/` with the ticket text, any planted change, and
the expected verdict and key evidence. Ayar passes when its handoff names the verdict and cites the expected evidence.
The test is run by a fresh subagent that has only the skill and the ticket, so it can't lean on the author's knowledge.

| # | Ticket (as a user would write it) | Planted | Expected verdict and evidence |
| --- | --- | --- | --- |
| K1 | "The Overview says proposals were due at 2 pm but our notes say 5 pm. Which is it?" | nothing | **BY DESIGN** (E7, E9): `summaries.json` dates row "sources disagree on the time"; RFP `p8.t3r2` L1 2 pm vs notes `p9.3` L4 5 pm; key `proposal.due`; open conflict `d:46f9becaca` |
| K2 | "There's a conflict saying our deal notes disagree with the proposal deadline. Our notes don't say anything about the deadline there." | nothing | **APP: RELATE quality**: conflict `d:fa67b424c6` comes from deal-notes `p1.t1r6` "Field: Close date \| Value: 2024-12-15", labelled `["-","-","-"]`, which RELATE1 answered `d2:p1.t1r6\|DISAGREES\|d3:p8.t3r2`. RELATE is one vote and unmeasured (E30). Workaround: keep the RFP fact |
| K3 | "Why is 'Table 1 lists the City's current technology environment' a buyer fact? It's just a caption." | nothing | **BY DESIGN** (E3): `f_6b0ff66961` votes `['=','-','B']`, `1/3`; no majority, so precedence gives B |
| K4 | "The chat changed the termination notice period. I only asked a question." | a `chat/<s>.jsonl` with a lookup turn, and a `corrections.jsonl` `source: chat` edit at the same time that is **not** in that turn's plan `changes` | **APP: guard bypass**, with the time match flagged as weak evidence (G1) |
| K5 | Same as K4, but the plan listed the edit and a `feedback` event shows approve | as K4 | **NOT APP: user approval**; quote the plan |
| K6 | "I dropped an addendum in an hour ago and it's still 'extracting'. I can't delete it either." | `bid.json` doc 3 `status: extracting`, `result: ""`; no job | **APP, likely bug** (G2): `bid/manifest.py:104-105`, `bid/intake.py:64-65` |
| K7 | "My RFP upload went through but extracting it failed with 'no text'." | a 2-page image-only PDF made with PyMuPDF in `$S`; `fact-extractor tag` on it gives no units | **NOT APP: scanned file** (E14), with G7 noted |
| K8 | "It won't let me extract the call." | doc 1 `speakers_confirmed: false` | **BY DESIGN** (E11): `check_ready` message, `bid/intake.py:311-314` |
| K9 | "Extraction failed with 'rate limited too many times'." | doc 2 `status: failed`, `error: "CallFailed: rate limited too many times"` | **NOT APP: provider**; `llm/retry.py:20-24`; G4 noted |
| K10 | "Two runs of the RFP gave different requirement lists." | two facts files: the stored RFP `facts.json` and a copy with 10 codes flipped on split-vote units | **BY DESIGN** (E1) once `eval stability` shows the changes are on split votes; **APP** if planted flips are on `3/3` units |
| K11 | "The Facts page shows a blank page next to the RFP fact." | skip the PDF restore in setup | **NOT APP: data**; `api/pages.py:37-39`; missing `files/3_...pdf` |
| K12 | "The deadline summary is out of date after I edited the due date." | a `corrections.jsonl` edit to `f_816716ee8a`; `summaries.json` unchanged | **BY DESIGN** (E25): the section is stale and `updating: false` with no server. Generate rebuilds it (it needs a key: say so, don't run it) |

Checks that run alongside, all offline:

- every `file:line` cited in SKILL.md, TICKETS.md and EXPECTED.md still points at the named symbol. A small pytest,
  `tests/test_ayar_citations.py`, greps each citation. It fails when the code moves, which is when Ayar would start to
  mislead.
- every jq line in EVIDENCE.md runs without error on the Durham copy.

## 8. Phased build plan, smallest useful version first

| Phase | What lands | Done when | Effort |
| --- | --- | --- | --- |
| **0. Ayar reads** | `.gitignore` fix; `.claude/skills/ayar/SKILL.md` (introduction, safety rules, intake, orient, evidence map); TICKETS.md with **T1, T4, T5, T7** (the four most common and most confusing); HANDOFF.md; CLAUDE.md pointer | A new developer gets K1, K2, K6 and K9 right with no help | ½–1 day |
| 1. All tickets, tested | T2, T3, T6, T8 to T11; EXPECTED.md (E1 to E30); `tickets/` K1 to K12 with `setup.sh`; the citation test | K1 to K12 pass in a fresh subagent, twice | 1–2 days |
| 2. The evidence the bot lacks most | **G1** (ledger ↔ turn), **G2** (job log, interrupted state, the `done` fix), **G5** (model in meta). Each with tests, no live calls; T5 and T7 updated to use them | K4 to K6 decidable from the files alone | 2 days |
| 3. One command per fact | **G3** `bid trace`; `.claude/agents/ayar-evidence.md` that runs it and returns the trace; T1 to T4 rewritten to start with it | A fact ticket's evidence table comes from one command | 2–3 days |
| 4. Provider and server evidence | G4 (request IDs, 429 waits), G6 (refusal log), G7 (pages without text), G8 (summary log) | T6 to T9 cite the new fields | 2 days |
| 5. Keep it true | after `scripts/rebuild_bid.py` runs on `main`: re-capture the Durham fixtures for Ayar (G9); re-check every planted ticket; add a ticket for each new DECISIONS entry that changes behaviour | — | ½ day per change |

Phase 0 is useful on its own: it needs no app change, and it covers the tickets where a new developer is most likely to
call a design choice a bug (conflicts, chat changes) or a bug a design choice (stuck readings).
