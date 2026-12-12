# The trees

One tree per ticket class. Each step names the evidence, then what each outcome means. Each leaf ends in **APP**,
**NOT APP**, **BY DESIGN** (an entry of `EXPECTED.md`) or **UNCLEAR**. Commands are in `EVIDENCE.md`; they assume
`source .claude/skills/ayar/env.sh "$RUNS" "$BID"`. `D 7.3` is `docs/DECISIONS.md` section 7, entry 3.

In every tree: find the IDs first (fact `f_...`, unit `p8.t3r2`, conflict `d:...`), then follow them through the files.
A fact's unit is `citations[].id`; its document is `doc_no`.

---

## T1 "A fact is missing"

1. **Is the text in the document as code cut it?** Search `units.json` of that document for the words. For a PDF, also
   run `fact-extractor tag` on the upload in `files/`.
   - Not in any unit, and the page has the words only as an image: **NOT APP: scanned page** (E14). Text PDFs only
     (`src/fact_extractor/read/pdf.py:3-4` `Scanned pages (no text layer)`). A fully scanned file fails with "the
     document has no text" (`src/fact_extractor/bid/process.py:333-333` `the document has no text`). A partly scanned
     one just has no units on those pages: compare `pages` (in `bid.json`, and in `meta.json` once it is read) with
     the pages that have units. An empty `tag` output with exit 0 is the evidence that a PDF has no text layer. Nothing warns
     about it (G7). Owner: the user, who needs an OCR'd file.
   - Not in any unit, though the PDF has a text layer there: **APP: reader.** Check `tag` and `anchors` first. If the
     text or the IDs are wrong there, no prompt fixes it. Owner: `read`.
   - Words glued together ("TheproponentmustbeanOracleapproved") in a table row: **APP: reader, a regression** of D 1.5.
2. **What did the votes say?** Read the unit in `labels.json`.
   - `["-","-","-"]`: every pass judged that it states no point. Boilerplate, a heading, a contents line, a question in
     a call: **BY DESIGN** (E4). A real requirement: **APP: labelling quality.** Owner: `extract` (the playbook). The
     fix must be a general rule (D 0.4, D 0.5).
   - A `?` vote, or a LABEL call listed in `failed_calls` or `incomplete_calls` of `report.json`: the unit lost a vote
     (D 2.11, D 2.13). Read that call's `log`. "call failed: rate limited too many times", an API error or a timeout
     is **NOT APP: provider** when the lost vote decided the label; G4 limits what you can show.
   - `"="`: a continuation. Its text is on the fact it continues, at most 3 units back (D 2.7). Find that fact: **BY DESIGN.**
   - The unit has a code and a fact, but the user does not see it: step 3 and 4, then the filters. "Hide replaced" is
     on by default (D 14.5); the Bid view hides post-award facts unless risky or with an amount (D 14.6): **BY DESIGN**
     (E16 for groups).
3. **Was it deleted?** Look for the fact ID in `corrections.jsonl` with `op: delete`. `source` says who: `ui` is a
   person, **NOT APP: user action**; `chat` goes to T5; `document` is a later document.
4. **Is it in a group?** `group_id` on the fact. A list or "same" group shows as one card (D 3.9). The fact exists:
   **BY DESIGN** (E16). The user can ungroup.
5. **Is its document in the bid at all?** A document with no `result` in `bid.json` contributes nothing: go to T7 or T8.

## T2 "A fact is wrong": wording, category, flag, level

1. **Wording.** Compare `text`, `text_from` and `source_text` on the fact.
   - `text_from: rfp`: the document's own words are shown, because a figure of the statement was not in the units or
     the statement dropped a qualifier (D 5.8, D 3.13): **BY DESIGN** (E6).
   - `text_from: model` with a figure the source does not have: the figure check should have stopped it. **APP**, high
     priority. Owner: `extract`. Attach the `STATE<n>` call of `report.json` whose `output` has the unit ID.
   - The source itself says it: **NOT APP: the document.** Point to the page and unit.
2. **Category** ("why is this a buyer fact?", "this is a requirement, not a scoring rule"). Read `votes` and `agreement`.
   - `2/3` or `1/3`: a split vote. With no majority the code that comes first in the playbook's precedence wins
     (`src/fact_extractor/extract/label.py:4-5` `With no majority`; the order is
     `src/fact_extractor/playbooks/rfp.md:9` `precedence: [X, G, D, S, E, C, R, B]`), because a missed fact costs more
     than an extra one (D 2.5). `=` and `-` are not codes, so one code vote against them wins. The mark is the app saying "check this" (D 2.6): **BY DESIGN** (E3). The user can
     delete or recode the fact.
   - `3/3` and wrong: **APP: playbook quality.** Owner: `extract`. Same rule for the fix as T1.2.
3. **Flags.** `mandatory` and `desirable` come from modal verbs, in code, only for R, S, G, C and X
   (`src/fact_extractor/text/modal.py:9` `BINDS_BIDDER`). "Describe your approach" has no modal verb, so it is not
   mandatory (D 2.8): **BY DESIGN** (E5). `post-award`, `risk` and `unclear` are voted: check `flags` in `labels.json`.
4. **Level or side** (a call fact at L3 that should be L2). The level comes from the speaker's side, never from the
   model. Read the speaker's `side` and `acts_for` in `bid.json`. An adviser acting for the buyer counts as the buyer
   (`src/fact_extractor/bid/levels.py:19-20` `the buyer's adviser too`; D 7.23): **BY DESIGN** (E12). The user
   confirmed every side before the read, so a wrong side is **NOT APP: user input**. **APP** only if the confirmed
   side and the fact's level disagree.

## T3 "The date (or value) on the Overview is wrong"

The Overview's cards are written by the card runner, each from a short prompt; its counts come from the facts
(`src/fact_extractor/api/overview.py:47-48` `The counts the Overview's tiles show`). Key dates is the `dates` card:
the model writes its answer from the date facts, and code looks for every date, time and number of a line of prose in the
facts that line cites (D 10.9).

1. Find the card's answer in `widgets.json` (`.written.dates.answer`), the facts it cites (`cited`) and the figures
   no cited fact states (`unchecked`).
2. The figure is in `unchecked`: the page shows the line and says it was not verified
   (`src/fact_extractor/chat/card_cites.py:10-10` `the page says it was not verified`). The check worked: **BY DESIGN** (E23).
3. The figure is not in `unchecked`, and the answer is right about its cited facts, but the facts disagree with each
   other (a line that says so, or two lines for one event with different values). This is not a card bug. Read the facts' `key` and `value`, then the key's current value (`state.py ... values <key>`).
   - The value is settled in code: the level first, then the later document
     (`src/fact_extractor/bid/keys.py:10-11` `The source level ranks them`; D 8.2). A lower level never changes a
     higher one; both stay and a conflict opens for the user (D 7.3): **BY DESIGN** (E7).
   - Buyer against buyer (levels 1 and 2 with different figures): status `needs_review`, a `key` conflict, a person
     decides (`src/fact_extractor/bid/keys.py:14-15` `needs a person`): **BY DESIGN** (E9).
   - Tell the user which source says what, and which conflict to resolve: the open conflict whose `fact_ids` hold the
     disagreeing facts. Titles repeat; tell conflicts apart by `fact_ids` and `description`.
   - Editing a fact's text does not change the key's current value. Only `set_value` does (D 8.3). If the user edited
     the text and the value did not follow, that is how keys work: tell them to set the value on the Values page.
4. The answer is older than a change the user made: T9.
5. The value is wrong at its source (the RFP itself gives the other date): **NOT APP: the document.** Point to the
   citation, page and unit.
6. The current value contradicts the level rule (the notes won over the RFP with no `set_value` in the ledger):
   **APP.** Owner: `bid` (keys).

## T4 "This conflict makes no sense" (or "it missed a conflict", or "it came back")

1. Read the conflict in `build/conflicts.json` (or `state.py ... conflicts` for the ones derived from Q facts, whose
   IDs start `q:`). Two conflicts can have the same title: pick by `description`, which quotes the later unit's
   words, and by `fact_ids`. Note `origin` (check, xref, relate, ladder, pair, consistency, key, raised: D 7.36; team: D 7.5), `reason`,
   `description`, `fact_ids` and `doc_id`.
2. By origin:
   - **ladder** or **relate**: a later document's unit was related to an earlier fact. The `description` quotes the
     later unit's words. The earlier fact lists the relation under `relations` in `build/facts.json`: its `id`
     (`r_...`), `kind`, and `from` (document and unit; `from.fact_id` is empty when the later unit has no fact). Then
     read that unit in the later document's `relations.json` (`kind`, `targets`, `votes`), its label votes in
     `labels.json`, and the model's raw line in `report.json` under `relate_calls[].output` (written
     `d<no>:<unit>|KIND|d<no>:<target>`).
     - The two really disagree: the ladder kept both and asks the user (D 7.3): **BY DESIGN** (E7).
     - The later unit does not speak about the target at all, or is a unit labelled `-`: **APP: RELATE quality.** RELATE
       answers for every unit, even `-` ones (D 7.10), with one vote (D 7.25), and has never been measured on real data
       (E30). Do not defend it. The user can choose "Keep the RFP fact", or reject the relation. Owner: `bid` (relate).
   - **key**: two buyer sources hold different figures for one key (D 8.2): **BY DESIGN** (E9).
   - **check** or **xref**: read the Q fact's `origin` and `xref` in `report.json`. A law cited, or an attachment
     missing from the PDF, is never an error (D 6.5): if one was flagged, **APP**. A real contradiction inside the
     document: **NOT APP: the document.**
   - **pair**: `answers/pairs.json` has the probability. 0.7 or more makes a conflict; 0.5 to 0.7 only marks the fact
     `stale = "may conflict"` (`src/fact_extractor/bid/pairs.py:39-40` `REVIEW_BAND = 0.5`). The thresholds are
     unmeasured (D 7.19, E30): a wrong one is **APP (known weak area)**.
   - **consistency**: raised when a fact was added or edited, at 0.7 or more against the 8 closest facts
     (`src/fact_extractor/ledger/consistency.py:32` `MAX_RELATED = 8`; D 11.1). Same rule as pair.
   - **raised**: the chat or a person raised it. For the chat, go to T5.
   - **team**: a document added after the bid team set a value or edited a fact gives another (D 7.5): **BY DESIGN**
     (E32). `reason` is `team <entry id>`: that line of `ledger/corrections.jsonl` is the team's change, with who, when
     and why. Issued on a later day than the change, the app chose "Use the document" itself (a `resolve` with source
     `document`); otherwise it waits for a person.
3. **"It missed a conflict."**
   - Below level 1 nothing replaces anything automatically, and a lower level never changes a higher one (D 7.3): look
     for an open conflict instead of a replacement.
   - Two level-1 documents issued together that disagree give a conflict, not a replacement
     (`src/fact_extractor/bid/ladder.py:7-7` `issued together`).
   - A pair check that failed or had no key is `skipped` in `pairs.json` and asked again next time (D 7.19). With no
     key at read time, **NOT APP: deployment** (no key).
   - The later unit is in `incomplete` of `relations.json`: RELATE gave no answer for it. Provider or APP: read the
     `relate_calls` log.
   - RELATE answered `NONE` or `CONFIRMS` for a real disagreement: **APP: RELATE quality** (E30).
   - One of our plans (a call, the notes) breaks a buyer rule: read `answers/breaches.json`. The plan's and the rule's
     fact IDs must be in `plans` and `rules` (our side's levels 3 and 4; the buyer's G or X at levels 1 and 2, D 7.32).
     Not listed: the rule is not coded G or X, **APP: extract (LABEL)**. Listed, but no pair in `breaks`: **APP: RULES
     quality** (E30). The file is missing or `rules` is empty: the bid was read before RULES, or with no key.
4. **"It came back."** A later buyer document reopens a conflict the user had resolved, with a note, on purpose (D 7.16): **BY DESIGN.**

## T5 "The chat changed something I didn't ask for" (or didn't do what I asked, or keeps asking)

1. **The ledger.** List the entries with `source: chat` around the ticket's time: `op`, `fact_id`, `fields`, `reason`, `at`.
   No such entry: the chat changed nothing. Look for a `ui` or `document` entry on that fact, or go to T2.
2. **The chat log.** Find the session (`chat/current.json`, or the newest file in `chat/`). Find the turn by time. Read
   it in order: `user_message` -> `plan` (its `changes`, `assumed`, `ask_reason`, `status`) -> `tool` events (name,
   args, ok) -> `assistant_message`. A plan that waited is answered in the *next* turn: `user_message` -> `feedback`
   (the judge's `verdict`) -> `plan` with `status: approved` -> `tool` events.
   - The only link between a ledger entry and its turn is the time and the fact ID in the tool's arguments (G1). Say
     so in the handoff.
   - Reading the events: `source: forced` is a new message,
     `source: plan` is a reply to a plan that waited. Old logs still show `mode: heavy` and the call purpose `plan_heavy`; there is only one mode. A field that is empty is left out: a `plan` event with no
     `status` did not wait, and one with no `assumed` guessed nothing.
   - "I only asked a question": read the `user_message`. The chat may read a question as a request; when it does, the
     plan must say so in `assumed` and wait. Whether it did is what step 3 judges.
3. **Judge it.** Take the first that fits.
   - The change is in the plan's `changes`, the plan waited (`status: awaiting_approval`), and the next turn's
     `feedback` has `verdict: approve`: the user said yes. **NOT APP: user approval.** Quote the plan text they were shown.
   - The change is in `changes` and the plan did not wait. Under the default `risky`, a plan waits only for a change to
     a record (a call or notes fact), an edit or delete of the buyer's own text (any fact of a buyer document, even one),
     a conflict resolve, or a change that rests on a guess; and, unless the plan's `kind` is `do` or `correction` with
     nothing in `assumed`, for more than one fact or matrix row (one record in such a named change runs; a `question` that lists no changes answers at once and the reply opens "Taking this to mean: ..."; a plan revised after feedback is judged by the same rules, not asked again by default) (`src/fact_extractor/chat/plan.py:73-73` `def why_ask`; D 9.19,
     9.56). The `kind` is on the `plan` event (the planner's own call: read the user's words and judge whether it fits). An edit the
     user's own words named (`kind: do`, `assumed` empty) of a fact that is neither a record nor the buyer's text runs without asking:
     **BY DESIGN** (E19). A plan of `kind: file` with no `changes` never waits. `FACT_EXTRACTOR_CHAT_PLAN_APPROVAL=always` makes every plan wait.
   - The change (an `edit`, `delete` or `resolve`) is **not** in the plan's `changes`, yet a `tool` event shows it ran
     with `ok: true`. The guard refuses a change the plan does not list
     (`src/fact_extractor/chat/guards.py:76-78` `def check_listed`; D 9.18). **APP: guard bypass**, high priority. Owner: `chat`.
     - First rule out the two paths the guard does not cover. `add`, `raise` and `set_value` need no entry in `changes`
       (`src/fact_extractor/chat/plan.py:43` `CHANGE_OPS`). And a turn whose plan could not be written runs with no
       plan and no guard; its `route` or `plan` event has the note "ran without a plan"
       (`src/fact_extractor/chat/turn.py:320` `ran without a plan`; D 9.33): **APP (known, unmeasured)**.
   - A corrected value changed in one fact but not in another that states it: a known weakness, 1 run in 5 (D 9.20).
     A keyed value should go through `set_value` (D 9.2). **APP (known, measured).** Owner: `chat`.
   - The chat refused an edit (`ok: false`, then perhaps a second try that ran): a fact in an open conflict is sent
     back once (E20); an edit that drops figures is
     refused (E21): **BY DESIGN.**
   - "It keeps asking": the setting is `always`, or every plan touches a record, the buyer's text, several facts without a named change, or a conflict: **BY DESIGN** (E19). "It keeps asking for a change I named": look at the plan's `kind` and `assumed`; a `kind` that is not `do` or `correction`, or an `assumed` the planner wrote when the words said what and where, is the planner's reading: **APP: planner** (D 9.56).
   - "It didn't do it": a plan with `status: awaiting_approval` and no approving turn after it. Anything short of a
     clear yes counts as "revise" (D 9.15): **BY DESIGN.** A `tool` event with `ok: false`: read its `summary`.
4. Undo is on the Changes page. An undo cannot itself be undone (D 9.1).

## T6 "It cost too much"

1. **Reading.** Each document's `report.json`: sum `usage` per call `kind`. An RFP is about 50k output tokens, two
   thirds of it the three label votes (D 13.3); reasoning makes one label pass about 11k output tokens (D 2.15).
   `cache_hit_calls_2_to_n` is the share of input that calls 2 to n read from the cache. The first call warms the
   cache, so its `cached_tokens` is 0 (D 13.2): **BY DESIGN** (E26).
2. **Price.** `src/fact_extractor/llm/cost.py:32-33` `"gpt-6-luna": Price(0.10, 0.01, 0.50`: dollars per million
   tokens for input, cached input and output, with a surcharge above 272K input tokens. Compare with the estimate the
   review step showed (`src/fact_extractor/bid/plan.py:119` `def plan`). Estimates, not invoices.
3. **Read twice?** A result is found again by doc_id, sha256 and version
   (`src/fact_extractor/store/results.py:3-4` `found by the document's ID`). It is read again only when: the bytes
   differ (a new sha256), `--refresh` was passed, the pipeline version changed
   (`src/fact_extractor/extract/pipeline.py:59` `VERSION = `) or the playbook's version changed (D 3.11, D 2.19):
   **BY DESIGN** (E2). Check `_docs/index.json`: two rows for one doc_id say why (different sha256 or version).
   A document left `extracting` and released at a restart is also read again (T7).
4. **Chat.** `turn_end.totals.cost_usd` per turn; a normal turn is $0.0001 to $0.0015 (D 13.6). A card's write is
   not in the chat log: it is in `widgets.json` under `written.<card>.cost`, and its turn in `cards/<card>.jsonl`.
5. **The bill is far above the logged usage.** Every call the app makes is recorded
   (`src/fact_extractor/llm/calllog.py:1` `A record of every model call`). **NOT APP: provider billing**, or calls made
   outside the app with the same key. The app keeps no provider request ID to match against (G4), and does not store
   which model a result used (G5).

## T7 "The reading got stuck" or "failed"

A reading is a job in the server's memory. The manifest holds only each document's `status`
(`src/fact_extractor/bid/manifest.py:104` `status: str`) and `error`.

1. Read `status`, `error` and `result` per document in `bid.json`.
2. **`failed`.** The `error` is the cause, as it was raised
   (`src/fact_extractor/bid/process.py:323-324` `status="failed"`). One failed document does not stop the others (D 7.26).
   - "interrupted: the server stopped while this document was being read; read it again": the server stopped or
     restarted mid-read (a `--reload` restart on a code change counts), and the next start released the document
     (`src/fact_extractor/bid/manifest.py:264` `INTERRUPTED = `). The app recovered as built. The cause is the stop:
     **NOT APP: deployment**, unless the server crashed, which nothing on disk records (**UNCLEAR**, G2). The user
     reads the document again (this spends its tokens again) or removes it.
   - "the document has no text": T1 step 1 (scanned).
   - "... has N units; the limit is 20000": **BY DESIGN** (T8).
   - Any other message, such as a Python error: **APP: bug.** Owner: by the message (`read`, `extract`, `bid`).
   - A model call that fails does **not** fail the document. A rate limit, an API error or a timeout marks that call
     `failed` in `report.json` and its units get one vote fewer (D 2.13). Look in `failed_calls` and the call's `log`.
3. **`extracting`.** Written when a read starts (`src/fact_extractor/bid/process.py:329` `status="extracting"`),
   replaced when it ends, and released at the next server start. So `extracting` on disk means one of three things.
   Ask question 7 of the intake, and check `GET /api/status` on the user's server (do not start one on the real folder).
   - A job is reading it now: `GET /api/jobs/{job}` (the UI has the job ID) shows `status: running` and recent steps.
     Wait. A first step "queue waiting" means an earlier job of the bid is running; jobs run one at a time
     (`src/fact_extractor/bid/jobs.py:82-82` `an earlier job of this bid is running`; D 7.26): **BY DESIGN** (E27).
   - No server is running on this folder, or it has not started since the read was cut off, or the read was a CLI
     `bid run` that was killed: nothing has released the document. **APP (known, G2).** The fix is in place: starting
     the server marks it `failed` with the "interrupted" message
     (`src/fact_extractor/bid/manifest.py:267-270` `def release_interrupted`). Then it can be read again or removed.
   - The server has been up the whole time and the job never ends: hung inside the process. Calls time out after 120 s
     and rate limits back off 5 times (`src/fact_extractor/llm/retry.py:20-24` `class RetryPolicy`), so a read does
     not take an hour. **APP**, and **UNCLEAR** on the cause: no job record exists on disk (G2). A restart releases it.
   - You cannot reach the user's server, or nobody knows whether it restarted: the verdict is still **APP (known,
     G2)**, because a document should not stay `extracting` for longer than a read takes. Put the cause under open
     questions. `GET /api/status` has no start time, so a restart is always somebody's word. To show the release, copy
     the runs folder, start a server on the copy (safety rule 2) and read `bid.json` again.
   - **"I can't delete it" / "can't change its type".** While `extracting`, the document counts as done
     (`src/fact_extractor/bid/manifest.py:111-112` `def done`), so removing it is refused with "an extracted document
     cannot be removed" (`src/fact_extractor/bid/intake.py:65-66` `if d.done`) and retyping with "an extracted document
     cannot change its type" (`src/fact_extractor/bid/intake.py:196-197` `if d.done`). For a stuck document this is
     part of the same bug: **APP (known, G2).** It ends when the document is released.
4. **`uploaded` or `confirmed`, and it never started:** the start was refused. Go to T8.
5. **The job failed but every document says `extracted`:** the job's own error is "no document was extracted: ..." or
   the step after the build failed. It never fails a reading; the cards are written apart from it: go to T9.

## T8 "My upload was refused" (or "it won't let me extract")

Every refusal reaches the user as `{"detail": "<message>"}` (`src/fact_extractor/api/errors.py:39-41` `def _refused`).
Ask for its exact words; refusals are not logged (G6). A 500 "something went wrong on the server" or "a stored file could not be read (bid.json)" is **APP**: read the server log, it holds the error and the file. `bid show` prints what each waiting document still needs.

| Message | Where | Verdict |
| --- | --- | --- |
| "this file type is not supported" | `src/fact_extractor/api/documents.py:42` `SOURCE_SUFFIXES` | **BY DESIGN**: .pdf .docx .json .txt .md .csv .xlsx only |
| "the file is larger than 100 MB" (413) | `src/fact_extractor/api/documents.py:21-23` `MAX_UPLOAD` | **BY DESIGN** |
| "the file is not a PDF", "the file is not a readable PDF", "the file could not be read" | `src/fact_extractor/read/check.py:17-17` `the file is not a PDF` | **NOT APP: the user's file** is damaged or has the wrong extension |
| "this file is already in the bid" | `src/fact_extractor/bid/intake.py:43-43` `this file is already in the bid` | **BY DESIGN**: the same sha256 twice (D 7.9) |
| "... has N units; the limit is 20000" | `src/fact_extractor/read/files.py:67-67` `the limit is` | **BY DESIGN**: `MAX_UNITS` |
| "these documents are not ready: d1: speakers not confirmed" | `src/fact_extractor/api/jobs.py:66-71` `def check_ready` | **BY DESIGN** (E11): the readiness gate (D 7.8). See below |
| "the bid has no confirmed document" | `src/fact_extractor/api/jobs.py:73-73` `the bid has no confirmed document` | **BY DESIGN**: confirm a document's type first |
| "confirm must be true: reading the documents calls the model and spends API tokens" | `src/fact_extractor/api/jobs.py:79-79` `confirm must be true` | **BY DESIGN**: the UI asks before spending tokens |
| "OPENAI_API_KEY is not set" (or ANTHROPIC_API_KEY, with `FACT_EXTRACTOR_PROVIDER=anthropic`) | `src/fact_extractor/api/services.py:76-76` `{self.key_name} is not set` | **NOT APP: deployment.** `GET /api/status` shows `has_key: false` |
| "an extracted document cannot be removed" (or "cannot change its type", "its ID") | `src/fact_extractor/bid/intake.py:66-66` `an extracted document cannot be removed` | For an extracted document: how the code works, no decision recorded. For one stuck `extracting`: T7 step 3 |
| "this server answers only requests made to this machine ..." or "a page from another site may not use this server" (403) | `src/fact_extractor/api/local_only.py:14-15` `NOT_LOCAL` | **BY DESIGN** (D 15.14): open the app at 127.0.0.1 or localhost; a proxy or another host name is refused |

What the readiness gate wants (`src/fact_extractor/bid/intake.py:324-338` `def ready`):

- every document: its type confirmed ("type not confirmed");
- an addendum, a call or notes: an issue date; a change addendum also an issue number;
- a call: the speakers read ("speakers not read yet": this needs the model, so a key. **NOT APP: deployment** when
  `has_key` is false), then confirmed ("speakers not confirmed"), and every speaker on a side ("a speaker has no side")
  (`src/fact_extractor/bid/intake.py:313-321` `def _missing_speakers`). A wrong side creates false conflicts, so a
  person confirms before any token is spent (D 7.23);
- a reissued RFP: its previous version chosen.

The user fixes these in the Documents step. Read `speakers_confirmed`, `voices` and each speaker's `side` in `bid.json`.

## T9 "The card is out of date" (or "not verified", or shows an error)

1. Read the card in `widgets.json` (`.written.<card>`): `finished_at`, `error`, `answer`. Then is it stale: `state.py ... cards`
   (`state` and `why`), or `GET /api/bids/{bid}/cards` on a running server, which also gives `queued` and `running`.
   A card is stale when what its answer was written from differs from the stored `hash`
   (`src/fact_extractor/summaries/answer_hash.py:3-4` `An answer is stale when what it was written from changed`): the facts it cites as they are
   now (a note edit and a conflict raised, settled or taken back on a cited fact count: D 13), the documents read, and the card's prompt.
2. **`error` is set.** The run failed; the card keeps the answer it had, if any
   (`src/fact_extractor/chat/card_runner.py:217-220` `def queue_after_read`).
   - With `error` set, stop here: `stale` is then beside the point. Nothing dates the error (`finished_at` is the
     time of that failed run), and there is no history of writes (G8).
   - "CallFailed: rate limited too many times", an API error or a timeout: **NOT APP: provider.** The chat client does
     not retry (`src/fact_extractor/llm/retry.py:2-2` `the chat, the completions`): a card runs on it, so one provider
     error fails the card. The waits and the provider's request ID are not logged (G4). The user writes the card again later.
   - "OPENAI_API_KEY is not set": **NOT APP: deployment.**
   - Anything else: **APP.** Owner: `chat` (the card runner).
3. **Stale, no `error`, not queued or running.** No write ran. Find the change that made it stale: a ledger entry with `at`
   after the card's `finished_at`, on a fact the answer cites. Every card that cites the fact goes
   stale with it: list them (EVIDENCE.md, "cards that cite a fact").
   - The server restarted after that change: the rewrite waits in the runner's memory and was lost (D 10.6): **BY DESIGN**
     (E25). The user writes the card (it needs the key and spends tokens: say so, do not run it).
   - A card never written (`state` is `not written`): a read only queues the cards after it, and `bid run` never writes
     them: **BY DESIGN** (E24).
   - No restart, and a change was made through the app: the rewrite should have been queued. **UNCLEAR**; there is no
     history of writes (G8). Leaning **APP**. Owner: `chat` (the card runner).
   - A card that is stale with no ledger entry after its `finished_at` was not made stale by a user's change: look at
     `why` (documents read again, prompt edited).
   - Before you promise that writing the card fixes it: if the user edited the text of a fact that has a `key`, the key's
     value did not change (T3 step 3). Compare the fact's text with `state.py ... values <key>` and say what you find.
4. **Fresh (not stale), yet a change the user made is not reflected.** A card answers from the facts it cites, so a change to a
   fact the answer does not cite does not make it stale. Otherwise the hash missed a change: **APP.** Owner: `chat` (the card runner).
5. **"Not verified".** The figure is in `unchecked`: it was in none of the facts its line cites, and the page says so
   (D 10.3): **BY DESIGN** (E23).

## T10 "Two runs gave different facts"

1. **Same bytes, same version, no `--refresh`:** the stored result is reused, so the facts cannot differ (D 0.6). If
   they do, there were two reads: check `_docs/index.json` and each `meta.json` (`sha256`, `version`, `created`).
2. **A real second read.** A read with `--refresh` is stored beside the old one, so `index.json` has two rows. If you
   only have two exported facts files, the second read's version and date are the developer's word: say so.
   `fact-extractor eval stability A B` on the two files (no model call): the line "same codes per ID" is the share of
   cited units that kept their code. Then list the facts whose code changed and read their votes in the first run
   (EVIDENCE.md has the line).
   - Both runs cite about the same IDs, about 1 unit in 10 or fewer changed code, and the changes are on split votes
     (`2/3`, `1/3`): the measured run-to-run noise (D 2.6, D 2.6): **BY DESIGN** (E1). The stored result is the one to
     work from; split votes are the "check this" marker.
   - Changes on `3/3` facts, or far more than 1 in 10, or different IDs cited: not noise. Check `version` and
     `playbook` in both `meta.json`. Different versions: **BY DESIGN** (the pipeline or playbook changed, D 3.11).
     The same version: **APP: regression to investigate.** The model that ran is not stored (G5).
3. **A reissued RFP:** aligned units keep their votes (D 7.21). See `alignment.json` in the result folder.

## T11 "My bid disappeared" or "the page image is blank"

1. **The bid is gone.** `GET /api/status` gives `runs_folder`. The default is `runs`, relative to where the server was
   started (`src/fact_extractor/settings.py:24` `DEFAULT_RUNS_DIR = "runs"`), or `FACT_EXTRACTOR_RUNS`, or `--runs`.
   Another folder than the one holding the bid: **NOT APP: deployment.** The folder is right and `_bids/<bid>/` is
   gone: someone deleted the bid (`DELETE /api/bids/{bid}`; not logged, G6): **NOT APP: user action**, **UNCLEAR** on who.
2. **A page image is blank.** The route answers 404 "this document has no page images" when the document's stored
   upload is not a PDF file on disk (`src/fact_extractor/api/pages.py:37-38` `this document has no page images`;
   `src/fact_extractor/api/views.py:55-58` `def bid_pdf`). Compare `file` in `bid.json` with `ls files/`.
   - The file is missing: **NOT APP: data / deployment** (the runs folder was copied without it). An operator copies
     the PDF back under the stored name (`file` in `bid.json`, not the name it was uploaded as); check its `sha256sum` against the manifest. The facts are intact: they come
     from the stored result.
   - The document is a .txt, .md or .docx: it has no pages to draw. How the code works; the text shows instead.
   - The file is there and is a PDF: 404 "no page N" means the fact cites a page the PDF does not have: **APP.** Owner: `api`.
   - **The Durham test bid has this:** `bid.json` names the RFP's PDF, which is not in the fixture's `files/` (G9). The same
     PDF is at the repository root.

## T12 "The outline is wrong"

The response outline is the proposal outline the chat's `outline` tool makes from the bid (it plans no section's content: that is the
writer's content outline, made after kickoff): the parts of the response in order, the
requirements, pass/fail conditions and evaluation statements placed in them, what was left out and why, and the customer's
instructions. It is a stored record, `chat/outlines/<id>.json` (EVIDENCE.md, "The outline"; how it works:
`docs/outline-how-it-works.md`). The tickets look like this: "a part is missing", "R12 is under the wrong part", "R40 is
nowhere", "the outline is out of date", "my instruction was not applied", "it changed something I did not ask for", "the
outline will not build".

The outline's steps are model judgements, each checked strictly by code, and none has votes to read. They have been run on a
model only a few times and never measured (E30 applies in spirit): never defend a model's placement as by design. A wrong
placement that the buyer's own words support is **NOT APP: the document**; one they do not support is **APP**.

Changes made after the first draft are all in `repair`: an answer, a change in words or a withdrawal adds its changes and
refusals to the same lists, `repair.before` stays the first draft and `repair.after` is the outline as it stands.

1. **Which outline?** List the bid's outlines and take the latest (EVIDENCE.md). The latest is the one with the latest `created`
   (`src/fact_extractor/outline/stored.py:71` `def latest_outline`). An answer, a change in words or a withdrawal stores a new
   outline and leaves the old one.
   - The user looked at an older outline (a card in an earlier chat message, an old ID): compare its `created` with the latest's.
     The chat says "outline X was replaced by Y". **BY DESIGN** (E35). Look at the latest.
   - No `chat/outlines/` folder: no outline was made, or `DELETE /api/bids/{bid}/outline` removed them all
     (`src/fact_extractor/outline/stored.py:103` `def clear_outlines`; not logged, G6). **NOT APP: user action**, **UNCLEAR** on who.
     If the chat log has a failed `outline` call, go to step 8.
   - Is it out of date? The record keeps `built_from`, a fingerprint of the bid's items, their places, the buyer's parts and the due
     date (`src/fact_extractor/outline/gather.py:244` `def fingerprint`). Nothing on disk says whether it still matches: ask a
     running server (`GET /api/bids/{bid}/outline`, `stale`; `src/fact_extractor/api/outlines.py:98` `stale = changed_since`).
     With no server it is **UNCLEAR** (gap G10), unless the ledger or `bid.json` shows a change after `created`.
2. **An item is missing, or "a requirement is nowhere".** The outline's items are the matrix's rows plus the buyer's current facts of
   category R, S, E, G and X that no row holds (`src/fact_extractor/outline/lists.py:4-4` `that no row holds`). Find the item by its
   label or its words (EVIDENCE.md) and read `where` and `status`.
   - No such item: the fact is not on the lists. A fact that is deleted (ledger `op: delete`), replaced, flagged `example`, or from a
     call or deal notes (level 2 or later) is never an item (`src/fact_extractor/outline/lists.py:29` `def current_facts`), and a row the
     team excluded in the matrix is not one either: **BY DESIGN** when it is so (E39), **NOT APP: user action** for a deletion. If the
     fact itself is missing, go to **T1**. If its document was added after the outline was made, it is step 1 (out of date).
   - `where` is `left_out`, `sending`, `no_response` or `not_criteria`, with a `reason`: the item was placed outside the parts and the
     reason is the model's. Nothing disappears silently: the page and the download list it under its own heading. Read the reason and the
     buyer's words. A conduct rule left out, or a rule about how to package and send: **NOT APP: the document**, and the customer can
     ask for the item to be put in a part (step 6). An item that asks the writer to produce or prove something but sits in `left_out` or
     `sending`: **APP: placing quality**. Owner: `outline`.
   - `where` is `not_placed`: the model gave no answer for it, even when asked again (`faults` names the step): **APP**. Owner: `outline`.
3. **An item or a part is in the wrong place** ("R12 is under the wrong part", "it is mentioned in five parts"). `main` is the one part
   that answers an item in full, `places` the parts that also mention it. A mention elsewhere is allowed when the buyer's words say
   the item is also answered or confirmed there, or the part is a form that records it.
   - Read `repair.before` and `repair.after` for the label, then the `changes` and `refusals` that name it (EVIDENCE.md). No change
     names it, so the first draft put it there: the placing step's answer.
   - A change moved it: read the finding's `what`, the change's `reason` and its `buyer_words`. K1 to K6 are code checks and M1 to M4 the
     model's review (step 10).
   - The change belongs to a finding of check I (an instruction's ID, I1, I2, ...): the customer asked for it (step 6). **NOT APP: user
     action.** Quote the instruction's words and `at`.
   - The buyer's words behind the placement are ambiguous or contradict each other (read the unit): **NOT APP: the document**. They are
     clear and the placement disagrees: **APP: placing or repair quality**. Owner: `outline`. A quote is checked only to exist in the
     buyer's documents, not to justify the move.
   - A broken outline: a `main` that is not one of the item's `places`, an item at "whole" and also in a part, a part key twice. The code
     checks stop the run on these (`src/fact_extractor/outline/draft.py:44` `EDIT_TOOLS` lists the tools they guard): **APP: code**.
   - The compliance matrix puts the item elsewhere (`answers/matrix.json`, the item's `heading`): the outline takes the matrix as a hint
     only, so a difference is not a fault by itself.
4. **A part is missing or extra.** Read the parts (`key`, `title`, `buyer_title`, `proposed`, `from`, `kind`).
   - The part is there under another title: a buyer's part renamed in words keeps the buyer's own title as `buyer_title`, and the writer
     sees `title`. Find the instruction in `instructions`: **NOT APP: user action** (E36).
   - A heading of the buyer's documents is never a proposed part: when the buyer prescribes an outline, it is the outline, and only
     sub-sections are added inside its parts (`src/fact_extractor/outline/shaping.py:334` `def check_structure`). A buyer's heading that is
     "missing" is a sub-section of the part it sits in (the outline makes no sub-sections: they are the writer's, E36), or a file the part is
     returned as: read the part's `returned_as`. **BY DESIGN** (E36).
   - The buyer prescribes a part and the outline lacks it: read `prescribed.found` (the P labels the reading found, with the buyer's
     words) against the parts' `from`. In `found` but in no part's `from`, `returned_as` or `not_parts`: the structure check should have
     refused it: **APP: code**. Not in `found`: the reading did not see it: go to **T1** for its unit. The model finds the parts only
     when the reading has none (`prescribed.answer`).
   - A proposed part nobody asked for (`proposed: true`, `from: []`): the model added it for items that fit no buyer's part. Read the
     findings K1 (it sits between the buyer's parts), K2 (nothing is placed in it), K5 and K6 (it draws on sections the buyer's parts
     cover). One that is still there after the repair, with its finding "left" or "not settled": **APP: repair**; quote the reason.
   - A part was merged, removed or moved: `repair.changes` with `tool` `merge_parts`, `remove_part`, `move_part`, `set_returned_as`:
     read it as in step 3.
   - Two outlines of one bid have different parts: the first draft varies between runs (outline-how-it-works, section 7, fault 5, not
     planned to fix because the repair stage is meant to absorb it). By itself it is not a fault. **APP (known weak area)** only when the
     later one is worse in a way the buyer's text settles. Say it was not measured.
5. **"It does not say what to write in a part", "no sub-sections", "no key message", "no plan"** (a ticket about a part's plan, "must show",
   "what to say" or risks). The outline is the proposal outline only: since 2026-12-11 (D 9.52) it makes no plan for a part, so a record of
   version 3 has no `plan`, `plan_faults` or `guidance`. What a part must say, its sub-sections, win themes, proof and graphics are the
   writer's content outline after kickoff: **BY DESIGN** (E40). A record of version 1 or 2 may still hold a `plan`; it is ignored and not
   shown. What a part is scored by is its `criteria`, set by placing (step 3). A wrong or missing criterion at a part is a placing fault: step 3.
6. **"My instruction was not applied", "it came back", "I withdrew it but it is still there".** Read `instructions` (`state`, `reason`,
   `did`, `withdrawn_at`; an old record may carry `guidance`) and the chat's `tool` events for `edit_outline` and `answer_outline`. Every instruction ever given is
   kept, withdrawn ones included.
   - `applied`: its change is in `repair.changes` and in `did`. If the user does not see it, check which outline they look at (step 1). A
     newer instruction may have undone it: at the moment of an edit nothing stops that, and only the order on a remake protects the older
     one (outline-how-it-works, section 8.3, "Open points"). Say it is a known open point. **UNCLEAR** about intent. Owner: `outline`.
   - `not applied` with the reason "this belongs to the content outline": the instruction was only about how to write a section (it was
     stored as guidance for a plan). The outline plans no section, so it is kept and not applied again: **BY DESIGN** (E40). A new
     instruction of that kind changes nothing and the chat says it belongs to the writer's content outline.
   - `not applied`, with a `reason`: look for the tool refusal behind it in `repair.refusals` (`call.finding` is the instruction's ID).
     - A tool refused it (a buyer's part cannot be removed, the title exists, the item is not at that place, a quote is not in the buyer's
       documents): **NOT APP: the request** cannot be carried out as worded, and the reason says what to ask instead. Splitting a part,
       removing a buyer's part and an exact undo cannot be done yet: **BY DESIGN** (E37).
     - No refusal, and the chat log has a `fault` event `unbacked_refusal` (`src/fact_extractor/chat/faults.py:7` `unbacked_refusal`), or
       the `edit_outline` result says `unbacked`: the agent gave up with no tool refusing it. The app sent it back once with the tools it
       had not tried and flagged what stayed (`src/fact_extractor/outline/edit.py:162` `def unbacked`). **APP: edit agent**, a model
       judgement with no check behind it. The customer can say it again more exactly. Owner: `outline`. The flag is in the chat log and
       the tool's result only: the record shows an ordinary "not applied".
   - `withdrawn`: it is not applied again, but what it changed stays in this outline until the outline is made
     again or the customer says how it should be instead (`src/fact_extractor/outline/instructions.py:44-45` `What it changed stays`):
     **BY DESIGN** (E34).
   - After a remake an instruction is `not applied` with "the outline asks you about it: ..." or "it could not be applied again: ...": the
     outline's own repair ran first, then each instruction was handed back, oldest first. None is dropped without a word. The customer
     can withdraw it or say what they want now: **BY DESIGN** (E37).
   - An instruction is missing from the latest outline but is in an older one: the latest was not made from that older one
     (`answered_from`), or the outlines were deleted. **NOT APP: user action** for a delete.
7. **"My answer or my change did nothing" / "the chat said nothing changed".** An answer or an edit that changes nothing stores no new outline and
   keeps no instruction: the chat says so (`src/fact_extractor/outline/stored.py:93` `def close_question`). **BY DESIGN** (E33). A closed
   question is in `o_<id>.closed.json` and listed among the answers; a second answer gets "was already answered"
   (`src/fact_extractor/outline/answer.py:107` `was already answered`). An answer whose change was refused ("the change of option 1 could not be
   applied"): nothing is stored. **BY DESIGN** when the bid changed in between (E35), **APP: repair** when it did not.
8. **"The outline will not build" / an error from the chat.** Read the chat's `tool` events for `outline` (`ok: false`; `summary` is the
   error) and the turn's `turn_end`.
   - "the bid already has an up-to-date outline of ...": the chat refuses to make it again unless the customer asked for a new one
     (`src/fact_extractor/chat/tools_outline.py:85` `the bid already has an up-to-date`): **BY DESIGN** (E38). The customer says "make it
     again": the chat calls it with `new: true`.
   - "Nothing can be changed while you plan": making an outline is a change and runs only as a step of the plan the customer sees. The
     chat should have put it in the plan: **APP: chat**. Go to **T5** for the turn.
   - "the outline could not be made: ..." (`src/fact_extractor/outline/run.py:98` `the outline could not be made`): the structure answer
     failed its checks twice; nothing was stored. The problems after it say which. **APP: structure step.** A provider error or an empty
     answer is **NOT APP: provider**; the outline's calls run on the chat client and are not retried (T9).
   - "the ... counts do not add up" (`src/fact_extractor/outline/run.py:360` `counts do not add up`): **APP: code**.
   - "an internal fact is in a prompt" (`src/fact_extractor/outline/asking.py:81` `an internal fact is in a prompt`): code found a fact from a
     call or deal notes about to reach a model and stopped the run, as designed (D 9.46). That is why it will not build: **APP**, a fact of
     our own got into what the outline reads. Name the fact from the message. For an edit in words, the same guard refuses words that quote
     such a fact ("say it again without the quote"): **BY DESIGN**.
   - "OPENAI_API_KEY is not set": **NOT APP: deployment.**
   - The chat said it made the outline and no `outline` call is in the log: **APP: chat**. Go to **T5**.
9. **"The outline is out of date" after a new document or a change.** The fingerprint covers the items, their places, the buyer's parts and
   the due date. A new document that changes any of them, an edited or deleted fact, a matrix decision or the due date set by the team makes
   the outline stale; a change that touches none of them does not. The outline does not rewrite itself: the page says it is out of date, an
   answer or a change in words is refused, and making it again applies the customer's instructions again (D 9.46, D 9.49). **BY DESIGN**
   (E35). If the server says `stale` right after a fresh outline and the user changed nothing, **APP: outline** (the fingerprint moved:
   compare the items and the due date with `built_from`). If a new outline was made and the page shows the old one, it is step 1.
10. **"The repair changed something I did not ask for."** Every change has its finding and reason in `repair.changes`, every refused call in
    `repair.refusals`, and the text of the outline lists them under "What was checked and changed" (`markdown`). K1 to K6 are code checks:
    a proposed part between the buyer's parts, a proposed part with nothing in it, an item sitting only in parts other than the buyer's words
    name, something to send back that has no part, two proposed parts that draw on the same buyer sections (K5), and a proposed part whose items all come from sections a buyer's part already covers (K6). M1 to M4
    are the model's review: two parts that are the same thing, a part that is the form another part is answered in, an item missing a place,
    an item that does not belong. A change its finding and the buyer's words support: **BY DESIGN** (E36). A change they do not support:
    **APP: repair**. A finding that ends "left" or "not settled" with a reason, or a question "asked", is the app saying the documents do not
    settle it: not a fault.

A fix to the placing, the structure or the repair is a general rule with no wording from the test documents (D 0.4, D 0.5): say so in the handoff.
