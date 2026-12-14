# The chat workspace

What the web app does, as built. It is a React app (React Spectrum, light theme only) over a FastAPI server, both in this
repo. Start it with `./start.sh` (README). The server listens on 127.0.0.1 only, and the API key never reaches the browser
(`api/serve.py:HOST`, `api/bids.py` `status`). Why the code is the way it is: [DECISIONS.md](DECISIONS.md).

A single RFP is a bid with one document. There is no other kind of run.

## 1. Code map

| Where | What |
| --- | --- |
| `src/fact_extractor/api/` | One router per area, the services they share, the wire models (`wire.py`) and the error handlers, and `reading.py`, the one way a bid is read. No logic of its own besides that |
| `src/fact_extractor/ledger/` | The corrections log and what is replayed from it (section 5) |
| `src/fact_extractor/chat/` | The chat agent: tools, plan, turn, search, log ([CHAT.md](CHAT.md)) |
| `src/fact_extractor/summaries/` | The Overview's cards as data (definitions, stored answers, the answer hash, layout, the planner, suggestions) and the write-ups the chat writes on request. The runner that writes a card is in `chat/` (`card_runner.py`) |
| `src/fact_extractor/matrix/` | The compliance matrix: BLOCKS, CROSSWALK and PLACE (model, on request), the rows (code), the team's decisions (ledger `matrix` entries), the buyer's workbook. Design: `compliance-matrix-proposal.md` |
| `web/src/` | The app: one folder per page (`home/`, `overview/`, `facts/`, `matrix/`, `outline/`, `conflicts/`, `values/`, `changes/`, `developer/`, `intake/`, `pages/`), the shell, the chat panel (`chat/`), the Bids-page chat (`homechat/`), shared pieces (`ui/`: pictures, tables, citation lines), `lib/` (pure helpers with tests), `api/` (queries) |
| `web/openapi.json`, `web/src/api.gen.ts` | The API schema and the TypeScript types generated from it (`npm --prefix web run gen:types`) |
| `web/mock/` | The approved mocks, kept as design references (`npm --prefix web run mock`) |
| `web/e2e/` | Playwright specs against a scripted server: 21 specs covering the bids list, intake, facts, matrix, the response outline, Overview cards and charts, pictures, the chat, changes and the developer page |

Rules the app keeps:
- What the server cannot give is left out, not faked: no cost or time meters on the intake, no confidence percentages, no
  owner or stage of a bid.
- Server state goes through one query cache (TanStack Query). A write invalidates what it touched.
- A page's filters, the open fact and the open chat are in the URL, so a view can be linked. Once the assistant is open it stays open across the bid's pages until it is closed (the bid frame puts `chat=1` back when a link to another page drops it). The message typed and not sent stays too, across pages, Facts and closing the assistant.
- One error style (`InlineError`) and one set of colour tokens (`web/src/tokens.css`).

## 2. Routes and pages

React Router URLs. The server serves `index.html` for any path that is not under `/api`, with no-cache; the hashed bundles under
`assets/` are cached for a year (`api/static.py`).

The first screens (Home, Bids, a bid's home) load with the app; every other page is its own chunk, fetched on first visit while the frame, nav and chat stay on screen.

| URL | Page | What it shows |
| --- | --- | --- |
| `/` | Home | A greeting that follows the hour (morning 05:00-11:59, afternoon to 16:59, evening to 20:59, otherwise a light line for working late, one a day, such as "Working late? Hope you are caffeinated."), the chat composer (with chips for the bids it is about), "Since your last visit" (`GET /api/briefing`, lines built by code from stored data) and "Needs you" (at most 6 bids: pinned, then due within 30 days, then recently changed). There is no owner, "Mine" or "Shared with me": the server has no users (DECISIONS 14.17) |
| `/bids` | Bids | The full list: search, status and due filters, saved views, sort, grouping by due window, a pin star on each row, and multi-select "Ask about these" (5 at most). New bid. Header tabs outside a bid: Home, Bids (count); inside a bid the header reads "Bids / <bid>" |
| `/bids/:bid` | Bid home | Before the first read: the intake steps and what is next. After it, redirects to Overview |
| `/bids/:bid/intake` | Documents | The intake wizard, five steps (below) |
| `/bids/:bid/overview` | Overview | A counts bar (open conflicts, risks, mandatory, unclear), above it **Needs your answer** (`overview/NeedsAnswer.tsx`: every open conflict, one asked of the buyer tagged "Asked the buyer", each opening its `ConflictAsk` in place; not drawn when none is open), then, on an Overview the assistant laid out, the arrangement bar (below), then the cards in two columns. Every card is one `CardView`: a title, a status chip (Waiting, Writing, Out of date, Failed), a ⋯ menu (Edit, Write again, Hide), a card written again after the customer's answer to a conflict (or taking it back) has the chip "Rewritten after your answer to '<title>'", linking to that conflict, the answer drawn with the chat's own markdown, and one footer line (facts cited, cost, when and why it was written, what was checked); the outline card is the chat's outline block and has no Edit or Write. A card being written shows its run live, as a chat turn does (`GET .../overview/stream`). A view picker (All, Bid, After award), Lay out for this bid, Add card and Customize. Customize shows the two columns to drag cards within or across (or move them with the arrow keys), hide and show them; Done saves the layout for the bid. On a laid-out Overview a card the assistant added has an "Added by the assistant" mark and Gates, Submission and Key dates show "Always shown" and cannot be hidden. **Card dialog** (Edit on a card, or Add card; `overview/CardDialog.tsx`, words in `lib/cardsView.ts`): a Title and a Prompt. A system card's title is read-only, its prompt is the bid's own wording, and "Reset to the app's wording" (`POST .../cards/{id}/reset`) shows only when the bid has its own. A card the reader added has an editable title and prompt, and Delete. Add card opens it empty (`POST .../cards`); saving sends `PATCH .../cards/{id}` with only what changed, and the server writes the card again. The server's refusals show in the dialog. Pinning a chat answer to the Overview is removed until it is rebuilt |
| `/bids/:bid/facts` | Facts | The list, with filters, grouping and the open fact. The chat docks on the right |
| `/bids/:bid/matrix` | Compliance matrix | The buyer-facing matrix: three tabs. Requirements (grouped by proposal section or RFP section; each row's place with Confirm and Move to, its answer and comment for the buyer, Not a requirement; folds for rows with no place, rows outside the proposal, rows that are not requirements). RFP sections (each block's kind and place, confirmed with one click). Proposal outline (parts, limits, criteria, rows). Draft the matrix asks the model after a dialog that says how many calls; Download for the buyer gives the .xlsx |
| `/bids/:bid/outline` | Response outline | The bid's latest response outline in two panes: the outline's nav on the left, the selected view on the right (`?view=`, below). 404 shows "Make the outline" |
| `/bids/:bid/conflicts` | Conflicts | One inbox for every origin |
| `/bids/:bid/values` | Values | One current value per key |
| `/bids/:bid/changes` | Changes | The activity feed, with Undo |
| `/bids/:bid/dev` | Developer | Run report, costs and chat log (folded in the nav) |
| `/bids/:bid/summaries/:writeupId` | Write-up | A summary the chat wrote, full width, with its pictures and tables |
| anything else | | Redirects to `/` |

Source: `web/src/App.tsx`. The nav of a bid lists Overview, Facts, Compliance matrix, Conflicts, Values and Changes, most with counts; before the first
read they are greyed out. Documents stays in the nav after the first read (to add an addendum).

### Query parameters

| Page | Parameters |
| --- | --- |
| Facts | `fact` (the open fact), `chat=1` (chat docked), `q`, `view` (`Bid`, `After award`), `cats` (comma-separated codes), `flag`, `doc` (document number), `replaced=show` (replaced facts are hidden by default) |
| Overview | `view` |
| Conflicts | `id` (focus one conflict), `origin`, `status` |
| Values | `show` (all, other, conflict, review), `q` (the search; a fact's "See it on the Values page" sets it to its key) |
| Developer | `tab` (`report`, `costs`, `chat`) |
| Compliance matrix | `tab` (`rows`, `blocks`, `outline`), `by` (`part`, `block`) |

### Intake (five steps)

1. **Bid details**: name, customer, due date and the team (name and role, free text).
2. **Documents**: drop files (`.pdf .docx .xlsx .csv .json .txt .md`, up to 100 MB). The server proposes each document's type, issue
   number and date, and says whether rules or the model suggested them. A proposal whose number or date is not in the document says
   so. The person confirms each document; the document inspector lists its pictures. A file that is already in the bid is refused.
3. **Call speakers**: for a call transcript, who speaks each line and which side each person is on (buyer, ours, other, unknown;
   an adviser the buyer hired counts as the buyer). Confirmed before reading.
4. **Review and start**: what will run, the number of model calls and a cost estimate (asked again from `POST /plan` when the
   accuracy changes), the accuracy (1, 3 or 5 votes), the reading order with the line "Issue order decides which document wins, not
   upload order", and, when the buyer documents state an order of precedence, the editor that sets it. Reading asks for
   confirmation because it spends tokens.
5. **Extraction**: one line for each finished document, the running document's steps with a live clock, and the finished counts.

Source: `web/src/intake/IntakePage.tsx`, `web/src/lib/intakeView.ts`.

### Facts

A list of items: a point stated in several places, or the rows of one list, is one item. Filters: search, view (All, Bid, After
award), document, flag, category, and "Hide replaced". Each fact shows its category, flags, level chip (L1 to L4), source document,
and, when a later document replaced it, a link to the replacement. At most 60 items show, with "Show 60 more". Export CSV has two
forms: for the team (all citations) and for the buyer (no internal citations, and no fact that cites only those).

The open fact replaces the list in the main column, with a back link. It shows the text, the key and value it states, its citations
with the quote and the page image (the cited words highlighted), each picture it was read from with the reading, the whole table a
cited row is in, the reading votes, where else it is stated (relations), its
conflicts, and edit, delete, restore and "Ask in chat". A relation to an earlier document can be rejected here; a group in the
list can be ungrouped. The chat panel can be dragged from its left edge (340 to 960 px, always leaving 320 px for the page; the width is kept
in the browser).

### Overview arrangement (the Overview the assistant lays out)

For a bid whose Overview the assistant laid out (`GET /api/bids/{bid}/overview/arrangement` says `planned`), a bar above the cards shows what it did and lets the reader change it (`web/src/overview/ArrangementBar.tsx`, words in `lib/arrangementView.ts`; DECISIONS 10.11):
- "Read as" a bid manager or a bid writer: reorders the cards, no model call (`PUT .../arrangement/role`); refused with 409 once the reader arranged by hand.
- "Why these cards": the code-template line for each kept card, each card added and each card left off.
- "Show the standard Overview" (and "Back to the assistant's layout" to come back): `PUT .../arrangement/standard`. Going back also clears the reader's arrangement, so "Read as" is free again; the reader's own order is not kept.
- After the reader arranges (a move or hide by hand, or by the chat; not Done with nothing moved, and not accepting a suggestion), "Read as" is locked with a note that names the way back, and a banner says so with a one-click "Back to the assistant's layout". The assistant only suggests: a card to show or a card to add, each with Accept and Decline (`POST .../arrangement/suggestions/{id}`).
- A bid the assistant did not lay out has none of this and looks as before.

### Response outline

The bid's latest outline (`GET /bids/{bid}/outline`), the one the chat made last. The page never changes the outline itself: each
button sends a chat message in the bid's one chat turn (the stream the docked chat shares) and opens the chat (`?chat=1`). The
outline is read again when the turn ends.

**Two panes.** The left pane is the outline's nav: Needs you (open questions, open conflicts, items left out or not placed, with a
count), Summary, Your instructions, the parts numbered under their volumes, forms and attachments, Whole response, Packaging and
sending, and Left out (with its tabs: left out, needs no response, not criteria, not placed). The right pane shows the selected
view, with a find box above the nav. The view is in the URL (`?view=needs`, `summary`, `instructions`, `all`, `whole`, `sending`,
`drafting`, `fixed`, `part:<key>`, `leftout` with `tab=`), so a link and Back return to it; none, or one the outline lacks, opens
what needs the user, or the summary when nothing does (`lib/outlinePageView.ts`: `viewParams`, `viewFromParams`). A click on the view already shown adds no Back step (`onView`), and sending a message from the page opens the chat with `replace`, or leaves it open. A part's view shows its
**must-show headlines** (a short line each, from the plan step; the first clause of the point when a stored plan has none) with the
full point on click, its items as **one line each** (the full text and the facts on click, in a drawer), and its risks and checks.
"All items" is one table of every item.

**Live drafting is in the same panes.** While `outline`, `answer_outline` or `edit_outline` runs, the `outline_build` events
(CHAT.md; section 4 here) fill the nav and the views as they arrive (`outline/useLiveOutline.ts`, `DraftingView.tsx`): each part
shows waiting, placing, writing, ready; "Drafting now" lists the turn's steps and lines; each finding is told as it moves (found,
fixing, fixed or asking), naming the parts it touches. After the run, "What I fixed" and "What I left for you" list the repair, and
each changed part carries a note. **The same notes show with no run**: `GET /api/bids/{bid}/outline` carries the stored repair
record (`repair`), so they are there when the page is opened later. (`OutlineLive` and `PartSection` were removed, 2026-12-08.)

- At the top: when it was made, its counts, and a notice when the bid changed since (`stale`): make it again from the chat.
- "Change the outline": a box whose Send sends `Change the outline: <words>`. It is off while a turn runs, when the server has no
  key, or when the outline cannot be changed (`editable`, said once under the box; a stale outline says it in the notice).
- "Your instructions": each with its ID, the customer's words, Applied / Not applied with the reason / Withdrawn, and what it
  changed. Withdraw sends `Withdraw my instruction <id> ("<words>").`
- The open questions, drawn by the same component as the chat's outline card (`chat/OutlineQuestions.tsx`), and the answered ones.
- The open conflicts that hold an item, each a link to the Conflicts page; packaging and sending, with the due date and where it
  comes from.
- A part's view (and, in the nav, the parts under their volume heading with the rules for the whole volume, then the parts of no volume under "Parts"). Each part:
  kind and whether it is the buyer's or proposed, limit, what it is for, the customer's instructions for it, the items answered in
  full there (with what to say), those only mentioned there (with where they are answered in full), what scores it, and the plan's
  must-show points (headline, then the full point), risks and failed checks. A pass/fail condition is listed once, naming its requirement twin.
- What applies to or is scored across the whole response; folds for left out, needs no response, not scoring criteria and not
  placed, each with its reason.
- With no outline: "Make the outline" sends `Make an outline of the whole response.`

The chat's outline card links here ("Open the outline page"). The words are in `lib/outlinePageView.ts`.

### Conflicts

One list across the origins `check`, `xref`, `relate`, `ladder`, `pair`, `key`, `consistency` and `raised`
(`domain/facts.py:ConflictOrigin`), filtered by origin and status (open, resolved). Each conflict is a `ConflictAsk` card
(`conflicts/ConflictAsk.tsx`, also drawn in the chat for a conflict the chat raised, with an "Open in Conflicts" link). It shows the
question, the reason in words, where each fact is stated (document, page, the quoted fact, who said it), and one toggle per answer with
a line on what it changes. Several answers may be picked; "Ask the buyer" stands alone (picking it clears the others and picking
another clears it). A toggle that would clash with a pick already made says so under it (the server's `clashes`). Answer sends the
picks and/or the own-words box to `POST .../answer`; it is on once something is picked or written and the picks do not clash. When
they clash, the card says why, records nothing and shows "Talk it through in the chat": it opens the chat dock (`?chat=1`) and sends a message written by code
(`talkMessage`: "I picked "A" and "B" on "<title>"; they clash: <reasons> What should I do?", with any own words) with
`conflict_choice: {conflict_id, options, text}` in the POST body (CHAT.md section on the outline card's click); the button is off while a turn
runs or when the server has no API key. The same button in a card drawn inside the chat sends into that chat. A 400 or
409 sentence from the server shows under the card. "Ask the buyer" keeps the conflict open, tagged "Asked the buyer". A resolved
conflict can be reopened ("Reopen"), which takes its changes back. **The run on the card** (`conflicts/ConflictRun.tsx`): while the answer's run is queued or going the card shows its steps in words and the page asks again every 2.5 s until it ends; applied, it lists what the run wrote in words ("Edited fact [f_d2]: ..."); not applied or failed, it shows the reason with "Take back the answer" and "Continue in the chat" (a message written by code that asks the chat to carry on and to ask before it changes anything), and no "Try again". Under it a line says which Overview cards are being rewritten (or were) for the answer. The logic is in `lib/conflictsView.ts`. The chat's own question
card (`AskCard`) is unchanged.
### Values

One row for each key, grouped by the thing it is about: the current value with its status (`auto_resolved`, `needs_review`,
`tentative`, `decided`) and the reason, the source facts (document, level, text), the other values stated and why they lost, and a
badge that opens the conflict. Filters: search, and with other values, with an open conflict, needing review. "Set value" asks for a
value and an optional reason, and is one change that the Changes page can undo.

A fact whose key's current value is no longer its own (set on this page or by the chat, or settled from another source) shows
it in its row ("Now $210,000" and the status) and in its panel, with the value it states marked as the record's and a link to
the value here (`value_now`, DECISIONS 8.3).

### Changes

Every change on top of what the documents said, newest first, in words, with the removed and added words marked inside an edited
fact, who made it (the team on screen, or the chat) and when, the reason, a link to the fact and Undo. An added fact shows its
category and the page it cites. A set value shows its name with the value it replaced struck out and the new one marked. A choice
on a conflict lists what it changed under "What it changed", naming each fact it deleted, edited or marked replaced; those
changes are not rows of their own, and undoing the choice takes them back. An undone change stays in the list, marked, with who
undid it and when.

When the bid's due date was typed and a buyer document also states one, a row "Due date: typed <a> \u2192 document <b> (uploaded <date>)" says which is newer (the last discovered date wins, by the time it was typed or uploaded). Its button, "Keep the typed date", puts the typed date back; the row then reads the other way round with "Use the document's date". It has no Undo and is not counted among the changes.

### Developer

Three tabs. Report: for each document, its facts, calls, tokens and seconds, and the bid's build. Costs: tokens and dollars for each
document and, in a Cards table, for each Overview card (card, written at, reason, cost, error, and the total). Chat log: the chat sessions and the events of one.

The Chat log shows where the chat's seconds went, by stage, in one vocabulary for the whole page. The server groups the session
log (`chat/timing.py`, which the chat eval's report uses too) and gives each group its plain label and a line on what it is, so
the page holds no wording of its own:

- Each turn card, open or shut, has a stacked bar of its stages in the order the answer goes through them, one colour a stage
  (the chat charts' palette, then more Spectrum colours; a stage is always the same colour). Under it: a sentence on the biggest
  stage ("Most of the time: Splitting the question, 5.2 s (37%). The first words showed at 11.9 s.") and a legend with every stage's
  seconds. A stage under 6% of the bar is in the legend only. The bar is an image with a label that lists the stages and seconds.
  "First words at" is the seconds of every call and tool before the compose call plus the seconds into compose the first token
  came; the sentence leaves it out when the turn has no compose call.
- "Where the chat spends its time" is a table of the same stages for the session (above the turn cards) and for all sessions of the
  bid (a fold above the sessions table): stage, what it is, times, seconds, share, dollars; longest first, the biggest highlighted,
  stages with no time hidden. Under it, "Worth knowing" gives the counts (questions answered from the lookups alone, draft answers
  replaced, rounds that only ticked steps off, refused plan calls) that are not zero.
- A model call in a turn's step list is named by the same labels ("Looking things up, round 1", "Writing the plan, round 2",
  "Only ticking steps off", "Writing the answer"), followed by the tools it asked for, its tokens, seconds and dollars.

## 3. API routes

All under `/api`. Every body and response is a Pydantic model in `api/wire.py`; a refusal is `{"detail": "..."}` (`wire.Refusal`, declared once for every route as `4XX`) with its status
(`api/errors.py`: a ledger error carries its own status, a refusal of what was sent is 400, a damaged stored file or a server fault is 500, a path that leaves the runs folder is 404). A bid ID is
checked before it makes a path (`api/deps.py`). The server answers only requests made to this machine: a Host other than 127.0.0.1, localhost or [::1], or an Origin that is not the server's own host and port, gets 403 before any route (`api/local_only.py`, D 15.14).

| Method and path | Does |
| --- | --- |
| `GET /status` | The model's name, whether a key is set, the runs folder |
| `GET /labels` | The words the server owns: each fact category's name in order (`categories`: `code`, `name`) and the file suffixes an upload may have (`accepted`) |
| `GET /bids`, `POST /bids` | List the bids (each with `open_conflicts`, `state`: documents, reading or ready, its reading progress, a code-built `status_line` and `pinned`); create one (name, deal_id, customer, due) |
| `GET/PATCH/DELETE /bids/{bid}` | Read; change name, customer, due, team, precedence (a change to the precedence rebuilds the facts), `pinned` (kept on the bid, shown on the home and the Bids list); delete (refused while a job runs) |
| `POST /bids/{bid}/documents?name=` | Upload (the raw file is the body; type read from `name`; 413 over 100 MB) |
| `PATCH/DELETE /bids/{bid}/documents/{no}` | Change a document's id, label, playbook, issue number, date, previous version, confirmed, speakers; remove it |
| `GET /bids/{bid}/documents/{no}/lines` | The lines of a call, each with who speaks it |
| `POST /bids/{bid}/documents/{no}/speakers/suggest` | Ask the model who speaks and on which side |
| `GET /bids/{bid}/documents/{no}/pages/{n}.png` | The page image; `?fact_id=` highlights the words that fact cites |
| `GET /bids/{bid}/documents/{no}/pictures` | Each picture with its reading and state: read, set aside, not read |
| `GET /bids/{bid}/documents/{no}/pictures/{unit}.png` | The picture, taken again from the uploaded file; a reading's ID gives its picture |
| `GET /bids/{bid}/documents/{no}/tables/{unit}` | The whole table a row is in, joined over page breaks |
| `POST /bids/{bid}/plan` | What reading would do: documents, calls, an estimate of tokens and dollars. No model call |
| `POST /bids/{bid}/process` | Start reading (`confirm` must be true; `votes` 1, 3 or 5). Returns a job ID |
| `GET /jobs/{job}` | A job's status and its steps |
| `GET /bids/{bid}/facts` | Items (filters, view, `offset`, `limit` up to 100000, default 60), counts by category, the documents |
| `GET /bids/{bid}/facts.csv` | The filtered list as CSV; `audience=team` or `external` |
| `GET /bids/{bid}/facts/{fact}` | One fact |
| `POST /bids/{bid}/facts`, `PATCH`, `DELETE` | Add (a fact citing `d<no>:<unit>` units), edit text, category, flags or note; delete. An edit or add runs the consistency check |
| `POST /bids/{bid}/facts/{fact}/restore` | Take back every change to the fact except its creation |
| `GET /bids/{bid}/matrix`, `GET .../matrix.xlsx` | The compliance matrix view; the buyer's workbook |
| `POST /bids/{bid}/matrix/draft` | Ask the model for the blocks and places still missing (`fresh` asks every step again). Spends tokens |
| `POST /bids/{bid}/matrix/decide` | One team decision (`what`: block, row, exclude, include or answer), a ledger `matrix` entry |
| `GET /bids/{bid}/conflicts` | Every conflict, open first |
| `POST /bids/{bid}/conflicts/{id}/answer`, `/reopen` | `answer`: one or several options (`options`, checked for clashes first: 409 with the pairs and reasons) and/or own words; "Ask the buyer" stands alone and keeps the conflict open; `dismissed: true` (no options, words optional as the reason) closes it as "Not a real conflict" with no run and no changes (400 with options). Reopen. `GET /bids/{bid}/conflicts/buyer-questions?format=docx|csv` exports the open asked conflicts (No., Document, Section, Page, Question; 400 for another format). A conflict carries `question`, `sources` (document, page, section, quote, who said it), `clashes`, `exclusive`, `asked`, `picks`, `run` (the run of the answer in force, while it is going or after) and `cards` (the Overview cards re-run for the answer: id, title, state) |
| `GET /bids/{bid}/conflicts/{id}/runs/{run_id}` | One run's record: status, steps, entries written, closing line and reason, cost, error, times. `answer` starts a run for own words or a pick with changes of its own (its record comes back as `run`); `reopen` ends one still going |
| `GET /bids/{bid}/values`, `PUT /bids/{bid}/values/{key}` | The current values; set one (`value`, `kind` correction, update or decision, `reason`, `new`) |
| `GET /bids/{bid}/changes`, `POST .../changes/{id}/undo` | The feed (Undo is offered where a row says `undoable`: a live entry, never a document's row or the due row); undo one change. An `overview` entry is undone on the current layout; a move that no longer applies is refused with 409 |
| `POST /bids/{bid}/relations/{rid}/reject`, `/groups/{gid}/ungroup` | Say a relation or a group is wrong |
| `GET /bids/{bid}/timeline?fact_ids=` | 1 to 12 facts as dated rows in time order |
| `GET /bids/{bid}/overview?view=` | The tile counts and the counts by category for one view |
| `GET /briefing?since=` | "Since your last visit": lines built by code from stored data (documents read, dates an addendum moved, new open conflicts, bids due within 14 days, bids being read), each with the bid and where it leads. `since` is an ISO time (default: 7 days back); 400 for one that is not |
| `GET/POST/DELETE /chat` | The Bids-page conversation; one message (`message`, `context`: 0 to 5 bid IDs, each once); clear it. The reply is a `text/event-stream` like the bid chat's, read only. 400 for an empty message, a repeated bid or more than 5; 404 for an unknown bid; 409 for a bid being read (CHAT.md section 12) |
| `GET /bids/{bid}/overview/arrangement` | What the assistant laid out: `planned`, who and when, the role and the roles, `arranged_by_reader`, `standard`, the why lines, the cards left off, the current suggestions, and the cards that may not be hidden (`locked`); `{planned: false}` for a bid it did not lay out |
| `PUT /bids/{bid}/overview/arrangement/role`, `.../standard` | Read the Overview as another role (409 once arranged by hand); show the standard Overview or the assistant's layout again. 404 for a bid not laid out |
| `POST /bids/{bid}/overview/arrangement/suggestions/{id}` | Accept (`accept` true: the card is shown or added and the ledger keeps an `overview` entry from the page) or decline (not made again) a suggestion; 404 when it is not among the current ones |
| `POST /bids/{bid}/overview/arrange` | Lay the Overview out now, as the first read does (in code, no model call: the eight cards in the role's order), then queue the cards that have no answer. A bid already laid out is returned as it is; 409 for a bid being read, with no facts or arranged by hand; 400 with no model key |
| `GET/PUT/DELETE /bids/{bid}/overview/layout` | The bid's Overview layout: two columns of card keys and the hidden ones (or the default, `saved` false); save it; reset it. Every card is in it by ID |
| `GET/POST /bids/{bid}/cards` | The bid's cards with where each answer stands (`busy` while one is queued or running); add a card (`title`, `prompt`) and write it |
| `PATCH/DELETE /bids/{bid}/cards/{id}`, `POST .../{id}/reset` | Change a card's prompt (an added card's title too; a system card keeps its title) and write it again; delete an added card; put a system card back to the shipped prompt |
| `POST /bids/{bid}/cards/write`, `POST .../cards/{id}/write` | Write every card that has no answer, a failed one or a stale one; write one by hand |
| `GET /bids/{bid}/overview/stream` | The cards being written, as server-sent events (a card's state, and the events of its run) |
| `GET/DELETE /bids/{bid}/chat` | The conversation; clear it |
| `POST /bids/{bid}/chat` | One customer message; the reply is a `text/event-stream` (section 4) |
| `GET/DELETE /bids/{bid}/chat/sessions`, `.../sessions/{id}` | The session logs; delete one or all |
| `GET /bids/{bid}/chat/timing[?session_id=]` | Where the chat's seconds and dollars went, by stage: all sessions combined, or one session with the same for each turn, its first-words time and the plain name of each model call |
| `GET /bids/{bid}/chat/writeups/{id}` | A write-up the chat stored, as checked: what a `[[summary:ID]]` line shows |
| `GET /bids/{bid}/chat/charts/{id}` | A chart the chat stored, as checked: what a `[[chart:ID]]` line shows |
| `GET /bids/{bid}/chat/calendars/{id}` | A calendar the chat stored, as checked: what a `[[calendar:ID]]` line shows (an estimated event, counted from a time after another, has `estimated`, `after` and `offset`, and shows as `about <date>` with `Estimated: <offset> after <after>`). The block opens as the list; a List/Month toggle shows one month table for each month from the first event's to the last (weeks start Monday, estimated events marked, same citation chips; an event with no valid date is left out of the grid) |
| `GET /bids/{bid}/chat/calendars/{id}/file` | The same calendar as an .ics file to download |
| `GET /bids/{bid}/chat/tables/{id}` | A table written for an Overview card, as checked: its columns, rows with their facts, and the facts in no row |
| `GET /bids/{bid}/chat/tables/{id}/file` | The same table as a CSV file to download (its columns and a Sources column of fact IDs, every row; the table block's "Download CSV") |
| `GET /bids/{bid}/report` | The developer report: each document's calls and tokens, the build, and each card's last run (when, why, cost, error) with the cards' total cost |
| any other path | The built frontend |

Jobs: one queue for each bid. Jobs run one at a time on a thread of their own, so two documents dropped together queue. A job
reports a step for each document (`cut`, `extract`, `relate`, `save`) and for the bid (`plan`, `group`, `pairs`, `rules`, `build`,
`summaries`), each `running`, `done`, `reused` or `failed` (`bid/steps.py`, `bid/jobs.py`); a job that waits for an earlier one of
the bid shows a `queue` step, `waiting`; reading a document's pictures shows as
its `cut` step, "reading the pictures". A document that fails does not stop the others. Reading runs `bid/process.py:Reader`:
read each ready document's pictures and extract it, in issue order, ask RELATE again where it left units unanswered, GROUP, the
pair check, RULES (our plans against the buyer's rules, `bid/breaches.py`), the build, then the Overview is laid out (`plan_overview`, in code) and the job hands the cards to the card runner (Section 6). The `summaries` step is that layout; reading writes no card itself.

## 4. The chat

`POST /api/bids/{bid}/chat` takes `{"message": "..."}` and streams server-sent events, one JSON object each:

| Event | Fields | Means |
| --- | --- | --- |
| `text` | `delta` | A piece of the reply |
| `tool` | `name`, `label`, `ok` | A tool ran. `ok` false is a failure the model reads and can correct |
| `plan` | `status`, `steps`, `findings`, `changes`, `assumed`, `question`, `ask_reason`, `feedback`, `source`, `note` | The plan record, and where it stands (`chat/plan.py:Route.record`). `awaiting_approval` is a plan that waits for a yes |
| `changed` | `what`: the kinds the tool changed: `facts`, `conflicts` and `summaries` (the cards that rest on them are now out of date) for a fact or conflict change, `outlines`, `matrix`, and `overview`, `widgets`, `changes` for a change to the Overview | The page reloads what those kinds show (`api/changed.ts` `kindsOf`): a fact or conflict change every page, an outline change the outline, a matrix change the matrix and the change log; a `changed` with no or an unknown `what` reloads everything. The end of a turn reloads the chat and the outlines, and everything when the turn failed |
| `conflict` | `conflict_id` | The agent raised a conflict for the customer to choose |
| `error` | `message` | Something failed; the stream still ends with `done` |
| `done` | `message` | The stored reply (text, tools, conflict IDs, the plan record, and `report`: what the chat changed this turn and what its plan left unmade, DECISIONS 9.31) |

The stream's shape is in `web/src/lib/chatEvents.ts`; it is not in the OpenAPI schema. The Bids-page chat (`POST /api/chat`) streams the same events except `plan`, `changed` and `conflict` (it changes nothing), and a `tool` event also carries the `bid` it looked in; `web/src/homechat/useHomeChatStream.ts` reads it with the bid chat's own reducers. The `outline_build` events are described in section 8.5 of `outline-how-it-works.md`; a `finding` event now also names the `parts` it touches. The panel is `web/src/chat/`:
`useChatStream.ts` reads the stream, `PlanViews.tsx` draws the plan and its status (the steps done and not done, and in the tray each change the plan would make) and the report under a reply ("What changed"), and `Markdown.tsx` draws the reply with its
`[[source:]]` (`SourceSnippet`), `[[timeline:]]` (`Timeline`), `[[summary:]]` (`WriteupBlock`) and `[[chart:]]` (`ChartBlock`) lines.

The outline block (`OutlineBlock`) draws an `[[outline:ID]]` line from `GET /bids/{bid}/chat/outlines/{id}`: "Response outline" and what it is about, the parts in order (title, then in brackets its kind when it is not a plain section, "proposed" when the buyer did not prescribe it, "returned as <file>", the number of items answered there in full, and "{n} mentioned" when items answered in full elsewhere are mentioned there), one line of counts ("142 items · 3 left out · 5 for sending · 1 not placed", a zero count left out except the items; the items are the requirements and pass/fail conditions, a requirement that is also a pass/fail condition once, and evaluation statements are not counted; the card does not show the parts' `criteria` counts), the open questions (a question closed by an answer that changed nothing is no longer open), the answered questions ("Answered questions": each question and its answer, with "(left as it is)" when the answer changed nothing), the open conflicts that hold an item ("Open conflicts": "R1, R2 in <part titles>: <conflict title>", or "in an open conflict" instead of the title for one from a call or deal notes, each with an "Open in Conflicts" link to that conflict), a "Download outline" link to `.../outlines/{id}/outline.md`, and "Open the outline page" (`/bids/:bid/outline`). The wording is in `lib/outlineView.ts`; the questions are drawn by `OutlineQuestions`, which the outline page uses too. Each open question is a group named by its question text, in the region "Open questions". When the server says the outline is `answerable` (only the bid's latest, made since questions carry their changes) and the card is drawn in the chat panel, the group is the chat's own question card (`AskCard`): up to three lines that explain the question ("What was found", "The buyer's words", each quoted, and "Why it is open"; an empty one is left out), a button for each option's `label` (the option's text, saying what choosing it means), with what it does to the outline (`did`) under an option that changes it, and "None of these". A click sends the label as the message with `outline_choice` (`outline_id`, the question's `finding`, the option's `key`) in the POST body instead of `choice`; "None of these" only puts the cursor in the message box. The buttons are off while a turn runs. Otherwise (not `answerable`, or drawn outside the panel) the questions are text with their option labels. The panel gives the card its two actions through `outlineAnswering.ts`. When a turn ends, the outline queries are refetched, so an older card loses its buttons once a newer outline exists.

A long tool (the outline takes minutes) sends `progress` events (`name`, `text`) before its own `tool` event. Every line of the turn is kept in order in the pending reply (the outline page draws them all as steps). While the turn streams, the panel shows the latest line under the working spinner, as a polite status named "Progress" ("Making the outline: Step 3 of 6: Placing each requirement in a part"); each line replaces the last, and the line goes when that tool's `tool` event arrives. It is kept in the pending reply only, never in the stored message.

**The home chat dock** (`web/src/homechat/`). On every page outside a bid (home, Bids) the Assistant button opens the Bids-page chat in the same dock as a bid's chat (`chat/ChatDock.tsx`), and the home page has its composer in the page. A context bar above the message box holds one chip per bid in the context (an ✕ takes one out); "+ Add narrative proposal" opens a picker, and typing `@` offers bids by name. At most 5; a bid being read cannot be added. Each row of the Bids list can be added with "Ask about these". When the context changes mid-conversation a divider says so ("Now about ..."). An answer's `[[source:BID/FACT]]` draws a cite chip that opens the fact in its bid; `[[open:BID]]` draws an "Open <bid>" link. `[[chart:BID/ID]]`, `[[calendar:BID/ID]]`, `[[table:BID/ID]]` and `[[summary:BID/ID]]` draw that bid's stored output with the bid chat's own block, under a small "From <bid name>" line; a marker for a bid that is not in the answer's context is not drawn. Fact chips link to the fact in the bid they name. A fact chip in any chat answer or Overview card reads the document label and the unit ID (`RFP p7.6`, DECISIONS 14.6), with the category and the fact's words as its tooltip; the Bids-page chat's chip puts the bid name first. Inside a bid the docked chat is the bid's own chat and shows its bid as a locked chip (display only). The conversation is the one stored in `_chats/home` (Clear empties it).

How a turn runs, the plan and when it waits for a yes, the judge, the tools and their guards, the prompts and the session log:
[CHAT.md](CHAT.md).

## 5. The ledger

The only way to change a bid after it is built. Every change by the team or the chat is one line appended to
`<bid>/ledger/corrections.jsonl`; the effective facts, conflicts and values are replayed from the build and the log
(`ledger/replay.py:replay`), so an undo is exact. The build's files (`build/facts.json`, `conflicts.json`) are never edited.

An entry has an `id`, `at`, `source` (`ui` or `chat`), `op`, `fact_id`, `fields`, `reason`, `conflict_id` and `target`
(`ledger/entries.py`). The ops:

| Op | Does | Notes |
| --- | --- | --- |
| `add` | A fact the customer writes (ID `u_...`) | Cites units as `d<no>:<unit>`; refused when none exists |
| `edit` | Text, category, flags or note | Other fields are refused. The fields it replaced are kept, so the Changes page can show the diff |
| `delete` | Marks the fact deleted | `restore` writes one `undo` for each live change except the creation |
| `undo` | Cancels the entry in `target` | An undo cannot itself be undone |
| `raise` | A conflict with options, each carrying `edit` or `delete` changes | Each option's changes must do everything its text promises |
| `resolve` | Chooses an option or records the customer's words, and applies the option's changes | An edit or delete made by a resolve counts only while that resolve is live |
| `set_value` | The current value of a key (kind `correction`, `update` or `decision`) | The facts that state the key are not changed; each says its value is no longer current. The same value again changes nothing unless it settles a tentative or disputed value |
| `reject_relation` | A relation to an earlier document is wrong | Rebuilds the bid; the fact it replaced is current again |
| `ungroup` | The facts of a group are shown one by one | |
| `matrix` | A team decision on the compliance matrix: `fields.what` is block, row, exclude, include or answer; `fields.key` names the block or row (`entries.MATRIX_DECISIONS`) | Wins over every model answer; shows on Changes and can be undone |

Reopening a conflict undoes its resolve, and the changes that resolve made go with it. The log is never re-sorted: its order
carries meaning. Relations are not log entries; the build applies them in issue order before the log is replayed.

The ledger also checks every added or edited fact (`ledger/consistency.py`): the top 8 related facts by the chat's search ranking,
one Decisions API question for each, and a pair above 0.7 becomes a conflict with three options (the new fact applies, the old
stands, both are true). Nothing resolves itself. With no key, or on a failed call, the check is skipped and the fact stays.

A change makes the cards that cite what changed out of date (the answer hash, section 6); the card runner writes them again in the
background once the bid has been quiet for about 30 seconds.

## 6. Overview cards and write-ups

Every Overview card is a short prompt with a title and an answer (DECISIONS 10.13 to 10.16). Eight system cards belong to every bid, in the keys
the old sections had: buyer, submission, gates, scoring, questions (Clarifications), contract, requirements and dates (Key dates). Four more
(what the buyer told us, competitors and next steps, what changed, forms to complete) are offered as suggestions. The
reader can add a card (a title and a prompt), change a card's prompt (a system card's can be reset to the app's wording) and delete an added card. The Response
outline card is not written: it shows the chat's outline block of the bid's latest outline.

One runner writes them all (`chat/card_runner.py`; `queue(bid, cards, reason)`; reasons `after_read`, `added`, `accepted`, `asked`, `facts_changed`,
`documents_changed`, `prompt_edited`, `by_hand`, `conflict_answered`, `facts_added`; the footer says "new facts were added"). A card is one headless chat turn: its prompt is the message, the chat's reads and
the checked `table`, `chart`, `calendar` and `summarise` tools are offered, no write tool, and a question ends the card as failed. The answer is the chat's
markdown with its marker lines, drawn by the chat's own renderer (`overview/CardView.tsx`). Blocks were checked against their facts when stored; a prose
line with a figure that no cited fact states is listed under the card as not checked. A card is out of date when its answer hash changed: the facts it
cites (and what its blocks cite), the documents read, or the prompt. Three cards are written at once for a bid and six across bids; nothing is written when
a page opens, and a fresh card is not written again. `fact-extractor cards run --bid ID` writes the cards that need it from the command line; `bid run` writes none.

The page lists the cards with `GET /api/bids/{bid}/cards` and polls it while a card is queued or running; `GET /api/bids/{bid}/overview/stream` sends each
running card's events as they happen, and a page that joins late gets what it missed, so the card draws as the chat does. A card shows a chip for waiting,
writing, out of date or failed, "Rewritten after your answer to ..." when a conflict answer made it stale (DECISIONS 14.19), and one footer line with the facts
it cites, the unchecked lines and the cost.

**Write-ups** are different: a summary in sections the chat writes when the customer asks for one (the `summarise` tool), of the
bid, one document or a topic. A PLAN call picks the sections, claims and pictures; code checks each claim's figures against its
facts and recomputes table comparisons; a WRITE call turns the checked plan into prose. It is stored under the bid's `chat/`
folder and shown where the reply says `[[summary:ID]]` (a claim and a table's row cite the team's changes as C1, C2, ... too), and full width at `/bids/:bid/summaries/:id` (`summaries/writeup.py`,
DECISIONS 9.36).

## 7. Files on disk

Under the runs folder (`runs/` by default; `--runs` or `FACT_EXTRACTOR_RUNS`). Data is not tracked in git. Every name that comes
from outside is checked, and one that would leave its folder is a 404 (`store/layout.py`, `store/fs.py`).

| Path | Holds |
| --- | --- |
| `_bids/<bid>/bid.json` | The manifest: documents, types, numbers, dates, team, speakers, precedence |
| `_bids/<bid>/files/` | The uploaded files |
| `_bids/<bid>/build/` | `facts.json`, `conflicts.json`, `report.json`: derived by the build from the documents' results, never edited |
| `_bids/<bid>/answers/` | `groups.json`, `pairs.json`, `breaches.json` and `matrix.json`: the model's answers about the whole bid, never asked twice |
| `_bids/<bid>/ledger/` | `corrections.jsonl` (section 5) |
| `_bids/<bid>/ledger/conflict-runs/` | `<run_id>.json`, the record of a run that applied an answer to a conflict (status, steps, entries written, closing line, cost, error), and `<run_id>.log.jsonl`, its conversation |
| `_bids/<bid>/chat/` | One `<session>.jsonl` for each conversation, `current.json`, `writeups/w_<hash>.json` (the stored write-ups), `tables/t_<hash>.json` (the chat's tables), `charts/c_<hash>.json`, `calendars/k_<hash>.json` and `vectors/<model>-<dims>.npz` (the facts by meaning, for the chat's search) |
| `_bids/<bid>/overview.json` | The Overview card layout, once the team has customised it |
| `_bids/<bid>/widgets.json` | The bid's cards: the ones it added (reader, chat), a system card's own prompt, and what was written for each card (`written`: the answer, its cited facts, the hash and its inputs, unchecked lines, steps, times, error, cost). Older widget entries stay in the file and are never read |
| `_bids/<bid>/cards/<card>.jsonl` | The conversation of a card's last run (the card's own log, never the bid's chat) |
| `_docs/index.json` | Result key (document ID, file hash, pipeline version, playbook) to result folder |
| `_pictures/<version>/<hash>.json` | One stored reading per image, by the image's hash: a picture is read once |
| `_docs/<doc>/<result>/` | `meta.json`, `units.json`, `labels.json`, `facts.json`, `report.json`, `relations.json`, `alignment.json`, the source file |

A document is extracted once. Asking again finds the stored result and calls no model; a new extraction is stored beside the old
one. Manifests and results are written atomically.
