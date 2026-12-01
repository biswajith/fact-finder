# The chat workspace

What the web app does, as built. It is a React app (React Spectrum, light theme only) over a FastAPI server, both in this
repo. Start it with `./start.sh` (README). The server listens on 127.0.0.1 only, and the API key never reaches the browser
(`api/serve.py:HOST`, `api/bids.py` `status`). Why the code is the way it is: [DECISIONS.md](DECISIONS.md).

A single RFP is a bid with one document. There is no other kind of run.

## 1. Code map

| Where | What |
| --- | --- |
| `src/fact_extractor/api/` | One router per area, the services they share, the wire models (`wire.py`) and the error handlers. No logic of its own |
| `src/fact_extractor/ledger/` | The corrections log and what is replayed from it (section 5) |
| `src/fact_extractor/chat/` | The chat agent: tools, plan, turn, search, log (sections 4 and 6) |
| `src/fact_extractor/summaries/` | The summaries behind the Overview |
| `src/fact_extractor/matrix/` | The compliance matrix: BLOCKS, CROSSWALK and PLACE (model, on request), the rows (code), the team's decisions (ledger `matrix` entries), the buyer's workbook. Design: `compliance-matrix-proposal.md` |
| `web/src/` | The app: one folder per page (`overview/`, `facts/`, `conflicts/`, `values/`, `changes/`, `developer/`, `intake/`, `pages/`), the shell, the chat panel, `lib/` (pure helpers with tests), `api/` (queries) |
| `web/openapi.json`, `web/src/api.gen.ts` | The API schema and the TypeScript types generated from it (`npm --prefix web run gen:types`) |
| `web/mock/` | The approved mocks, kept as design references (`npm --prefix web run mock`) |
| `web/e2e/` | Playwright smoke tests against a scripted server |

Rules the app keeps:
- What the server cannot give is left out, not faked: no cost or time meters on the intake, no confidence percentages, no
  owner or stage of a bid.
- Server state goes through one query cache (TanStack Query). A write invalidates what it touched.
- A page's filters, the open fact and the open chat are in the URL, so a view can be linked.
- One error style (`InlineError`) and one set of colour tokens (`web/src/tokens.css`).

## 2. Routes and pages

React Router URLs. The server serves `index.html` for any path that is not under `/api`, with no-cache; the hashed bundles under
`assets/` are cached for a year (`api/static.py`).

| URL | Page | What it shows |
| --- | --- | --- |
| `/` | Bids | The bids in a table: name, customer, due, documents, facts, status (Documents or Read), changed. Search. New bid |
| `/bids/:bid` | Bid home | Before the first read: the intake steps and what is next. After it, redirects to Overview |
| `/bids/:bid/intake` | Documents | The intake wizard, five steps (below) |
| `/bids/:bid/overview` | Overview | Four tiles (open conflicts, risks, mandatory, unclear), a Key dates timeline, then a card for each summary section. Key dates, Submission and Go/no-go start open. A view picker (All, Bid, After award) and Update summaries. Each card ends in a link to the facts of its categories |
| `/bids/:bid/facts` | Facts | The list, with filters, grouping and the open fact. The chat docks on the right |
| `/bids/:bid/matrix` | Compliance matrix | The buyer-facing matrix: three tabs. Requirements (grouped by proposal section or RFP section; each row's place with Confirm and Move to, its answer and comment for the buyer, Not a requirement; folds for rows with no place, rows outside the proposal, rows that are not requirements). RFP sections (each block's kind and place, confirmed with one click). Proposal outline (parts, limits, criteria, rows). Draft the matrix asks the model after a dialog that says how many calls; Download for the buyer gives the .xlsx |
| `/bids/:bid/conflicts` | Conflicts | One inbox for every origin |
| `/bids/:bid/values` | Values | One current value per key |
| `/bids/:bid/changes` | Changes | The activity feed, with Undo |
| `/bids/:bid/dev` | Developer | Run report, costs and chat log (folded in the nav) |
| anything else | | Redirects to `/` |

Source: `web/src/App.tsx`. The nav of a bid lists Overview, Facts, Compliance matrix, Conflicts, Values and Changes, most with counts; before the first
read they are greyed out. Documents stays in the nav after the first read (to add an addendum).

### Query parameters

| Page | Parameters |
| --- | --- |
| Facts | `fact` (the open fact), `chat=1` (chat docked), `q`, `view` (`Bid`, `After award`), `cats` (comma-separated codes), `flag`, `doc` (document number), `replaced=show` (replaced facts are hidden by default) |
| Overview | `view` |
| Conflicts | `id` (focus one conflict), `origin`, `status` |
| Values | `show` (all, other, conflict, review) |
| Developer | `tab` (`report`, `costs`, `chat`) |
| Compliance matrix | `tab` (`rows`, `blocks`, `outline`), `by` (`part`, `block`) |

### Intake (five steps)

1. **Bid details**: name, customer, due date and the team (name and role, free text).
2. **Documents**: drop files (`.pdf .docx .xlsx .csv .json .txt .md`, up to 100 MB). The server proposes each document's type, issue
   number and date, and says whether rules or the model suggested them. A proposal whose number or date is not in the document says
   so. The person confirms each document. A file that is already in the bid is refused.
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
with the quote and the page image (the cited words highlighted), the reading votes, where else it is stated (relations), its
conflicts, and edit, delete, restore and "Ask in chat". A relation to an earlier document can be rejected here; a group in the
list can be ungrouped. The chat panel can be dragged from its left edge (340 to 960 px, always leaving 320 px for the page; the width is kept
in the browser).

### Conflicts

One list across the origins `check`, `xref`, `relate`, `ladder`, `pair`, `key`, `consistency` and `raised`
(`domain/facts.py:ConflictOrigin`), filtered by origin and status (open, resolved). Each card gives the reason in words, the facts
involved, each option with a line saying what choosing it changes, and a box to answer in your own words. A resolved conflict can be
reopened, which takes its changes back.

### Values

One row for each key, grouped by the thing it is about: the current value with its status (`auto_resolved`, `needs_review`,
`tentative`, `decided`) and the reason, the source facts (document, level, text), the other values stated and why they lost, and a
badge that opens the conflict. Filters: search, and with other values, with an open conflict, needing review. "Set value" asks for a
value and an optional reason, and is one change that the Changes page can undo.

### Changes

Every change on top of what the documents said, newest first, in words, with the removed and added words marked inside an edited
fact, who made it (the team on screen, or the chat) and when, the reason, a link to the fact and Undo. An undone change stays in the
list, marked.

### Developer

Three tabs. Report: for each document, its facts, calls, tokens and seconds, and the bid's build. Costs: tokens and dollars for each
document and for the summaries. Chat log: the chat sessions and the events of one.

## 3. API routes

All under `/api`. Every body and response is a Pydantic model in `api/wire.py`; a refusal is `{"detail": "..."}` with its status
(`api/errors.py`: a ledger error carries its own status, a bad value is 400, a path that leaves the runs folder is 404). A bid ID is
checked before it makes a path (`api/deps.py`).

| Method and path | Does |
| --- | --- |
| `GET /status` | The model's name, whether a key is set, the runs folder |
| `GET /bids`, `POST /bids` | List the bids; create one (name, deal_id, customer, due) |
| `GET/PATCH/DELETE /bids/{bid}` | Read; change name, customer, due, team, precedence (a change to the precedence rebuilds the facts); delete (refused while a job runs) |
| `POST /bids/{bid}/documents?name=` | Upload (the raw file is the body; type read from `name`; 413 over 100 MB) |
| `PATCH/DELETE /bids/{bid}/documents/{no}` | Change a document's id, label, playbook, issue number, date, previous version, confirmed, speakers; remove it |
| `GET /bids/{bid}/documents/{no}/lines` | The lines of a call, each with who speaks it |
| `POST /bids/{bid}/documents/{no}/speakers/suggest` | Ask the model who speaks and on which side |
| `GET /bids/{bid}/documents/{no}/pages/{n}.png` | The page image; `?fact_id=` highlights the words that fact cites |
| `POST /bids/{bid}/plan` | What reading would do: documents, calls, an estimate of tokens and dollars. No model call |
| `POST /bids/{bid}/process` | Start reading (`confirm` must be true; `votes` 1, 3 or 5). Returns a job ID |
| `GET /jobs/{job}` | A job's status and its steps |
| `GET /bids/{bid}/facts` | Items (filters, view, `offset`, `limit` up to 100000, default 60), counts by category, the documents |
| `GET /bids/{bid}/facts.csv` | The filtered list as CSV; `audience=team` or `external` |
| `GET /bids/{bid}/facts/{fact}` | One fact |
| `POST /bids/{bid}/facts`, `PATCH`, `DELETE` | Add (a fact citing `d<no>:<unit>` units), edit text, category, flags or note; delete. An edit or add runs the consistency check |
| `POST /bids/{bid}/facts/{fact}/restore` | Take back every change to the fact except its creation |
| `GET /bids/{bid}/conflicts` | Every conflict, open first |
| `POST /bids/{bid}/conflicts/{id}/resolve`, `/reopen` | Choose an option (`option`) or answer in your own words (`text`); reopen |
| `GET /bids/{bid}/values`, `PUT /bids/{bid}/values/{key}` | The current values; set one (`value`, `kind` correction, update or decision, `reason`, `new`) |
| `GET /bids/{bid}/changes`, `POST .../changes/{id}/undo` | The feed; undo one change |
| `POST /bids/{bid}/relations/{rid}/reject`, `/groups/{gid}/ungroup` | Say a relation or a group is wrong |
| `GET /bids/{bid}/summaries`, `POST .../summaries/generate` | The summaries (and whether they are being written); queue sections to be written again |
| `GET /bids/{bid}/timeline?fact_ids=` | 1 to 12 facts as dated rows in time order |
| `GET /bids/{bid}/overview?view=` | The tile counts and the counts by category for one view |
| `GET/DELETE /bids/{bid}/chat` | The conversation; clear it |
| `POST /bids/{bid}/chat` | One customer message; the reply is a `text/event-stream` (section 4) |
| `GET/DELETE /bids/{bid}/chat/sessions`, `.../sessions/{id}` | The session logs; delete one or all |
| `GET /bids/{bid}/report` | The developer report: each document's calls and tokens, the build, the summaries' cost |
| any other path | The built frontend |

Jobs: one queue for each bid. Jobs run one at a time on a thread of their own, so two documents dropped together queue. A job
reports a step for each document (`cut`, `extract`, `relate`, `save`) and for the bid (`plan`, `group`, `pairs`, `build`,
`summaries`), each `running`, `done`, `reused` or `failed` (`bid/steps.py`, `bid/jobs.py`). A document that fails does not stop the
others. Reading runs `bid/process.py:Reader`: extract each ready document in issue order, ask RELATE again where it left units
unanswered, GROUP, the pair check, the build, then the first five summaries.

## 4. The chat

`POST /api/bids/{bid}/chat` takes `{"message": "..."}` and streams server-sent events, one JSON object each:

| Event | Fields | Means |
| --- | --- | --- |
| `text` | `delta` | A piece of the reply |
| `tool` | `name`, `label`, `ok` | A tool ran. `ok` false is a failure the model reads and can correct |
| `plan` | `status`, `steps`, `findings`, `assumed`, `changes` | The plan, and where it stands. `awaiting_approval` is a plan that waits for a yes |
| `changed` | `what`: `facts`, `conflicts`, `summaries` | The page must reload these |
| `conflict` | `conflict_id` | The agent raised a conflict for the customer to choose |
| `error` | `message` | Something failed; the stream still ends with `done` |
| `done` | `message` | The stored reply (text, tools, conflict IDs, the plan record) |

The stream's shape is in `web/src/lib/chatEvents.ts`; it is not in the OpenAPI schema.

### Tools

The model holds no facts. It reads and changes them through these tools (`chat/tools.py`). A failure is a result the model reads,
never an exception.

| Tool | Reads or changes | Does |
| --- | --- | --- |
| `search` | reads | Ranks the labelled text and the facts for one or more queries. A hit is its whole point: the other rows of its list or table, the linked facts of other documents (disagreements first), the open conflicts, the source and the speaker |
| `get_fact` | reads | Up to 20 facts in full |
| `get_values` | reads | The current value of keys, and what the other sources say |
| `list_conflicts` | reads | The conflicts, with their options |
| `get_summary`, `facts_not_in_summary` | reads | A section's rows; the facts the rows leave out |
| `edit_fact` | changes | Text, category, flags or note. An edit that drops more figures than it adds is refused unless `values_removed` is set |
| `add_fact` | changes | A new fact citing `d<no>:<unit>`. Refused when none of the cited units exists. Runs the consistency check |
| `delete_fact`, `restore_fact` | changes | |
| `set_value` | changes | The current value of a key. Refused with a question when the customer's words fit several keys |
| `raise_conflict` | changes | A conflict with one option for each reading, each carrying its changes |
| `resolve_conflict` | changes | Only with the customer's stated choice |
| `generate_summary` | changes | Queue summary sections |
| `propose_plan`, `update_plan` | the plan | Offered with the plan only: write the plan; tick steps off or revise the rest |

Source: `chat/tools.py:TOOLS`, `chat/tools_read.py`, `chat/tools_write.py`, `chat/tools_plan.py`, argument models in `chat/args.py`.

### The turn

Every message gets a plan. `chat/turn.py:Turn` is a state machine; `Turn.trace` lists the stages a turn went through.

| Stage | What happens |
| --- | --- |
| START | Store the customer's message before anything else, so a dropped connection loses nothing |
| JUDGE | Only when a plan was waiting for a yes: the Decisions API sorts the reply into approve, revise, cancel or new request. Anything short of a confident approve (0.6) counts as revise |
| CANCEL, APPROVE, REVISE | Say nothing was changed; carry out the stored steps; write the plan again with the changes and ask again |
| EXPLORE | Look up what the plan depends on (up to 4 read-only rounds), then propose the plan with `propose_plan`: steps, findings, the changes it will make (facts to edit or delete, conflicts to resolve) and what it assumed |
| ASK | A plan that must wait for a yes, or a question in place of a plan, ends the turn |
| SHOW | A plan that need not wait is shown, then carried out with the lookups still in view |
| RUN | The tool loop: up to 8 rounds (16 when a plan runs), the last with tools switched off so the cache prefix matches, then the compose call |
| WAIT | A running plan was proposed again with a change that needs a yes: nothing more runs this turn |
| FINISH | Clean the `[[source:]]` and `[[timeline:]]` blocks, store the reply, close the log, end the stream with `done`. A failure at any stage goes here |

When a plan waits: `FACT_EXTRACTOR_CHAT_PLAN_APPROVAL` is `risky` (the default: the plan changes a call or notes fact, changes more
than one fact, resolves a conflict, or rests on a guess), `always` or `never` (`chat/plan.py:why_ask`). While a plan runs, a tool
call that changes a fact or conflict the plan did not list is refused; a plan may be proposed again twice. An edit to a fact in an
open conflict is sent back once, pointing to `resolve_conflict`.

The loop runs without reasoning (the model rejects tools together with a reasoning effort). The final reply is written again by a
compose call with reasoning and no tools (`FACT_EXTRACTOR_CHAT_COMPOSE_EFFORT`); the draft is the fallback. The system prompt is
static and the history is cut in blocks (whole up to 40 messages, then a block of 20), so the API caches the prefix.

Every turn is logged in the session file `<bid>/chat/<session>.jsonl`: each model call, tool, check and Decisions probability, with
tokens and cost (`chat/log.py`). A failed log write is counted, never raised. Clearing the chat ends the session; the file stays.

## 5. The ledger

The only way to change a bid after it is built. Every change by the team or the chat is one line appended to
`<bid>/ledger/corrections.jsonl`; the effective facts, conflicts and values are replayed from the build and the log
(`ledger/replay.py:replay`), so an undo is exact. The build's files (`build/facts.json`, `conflicts.json`) are never edited.

An entry has an `id`, `at`, `source` (`ui`, `chat` or `document`), `op`, `fact_id`, `fields`, `reason`, `conflict_id` and `target`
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

Reopening a conflict undoes its resolve, and the changes that resolve made go with it. The log is never re-sorted: its order
carries meaning. Relations are not log entries; the build applies them in issue order before the log is replayed.

The ledger also checks every added or edited fact (`ledger/consistency.py`): the top 8 related facts by the chat's search ranking,
one Decisions API question for each, and a pair above 0.7 becomes a conflict with three options (the new fact applies, the old
stands, both are true). Nothing resolves itself. With no key, or on a failed call, the check is skipped and the fact stays.

A change marks the summary sections that depend on it out of date (a fingerprint of the facts, conflict decisions and set
values); sections that already have rows are written again in the background, one at a time.

## 6. Summaries

Seven sections: buyer, submission, gates, scoring, clarifications (written as the last step of reading a bid), contract and
requirements (written when asked, from the page or the chat), and Key dates (one row per event). Each has fixed rows, and each row
cites the facts it rests on. A row shows the model's wording only when every figure in it is in the cited facts; otherwise the page
shows those facts, marked "Not verified" with the figure that failed (`summaries/check.py`). A deleted or replaced fact never
feeds a section.

## 7. Files on disk

Under the runs folder (`runs/` by default; `--runs` or `FACT_EXTRACTOR_RUNS`). Data is not tracked in git. Every name that comes
from outside is checked, and one that would leave its folder is a 404 (`store/layout.py`, `store/fs.py`).

| Path | Holds |
| --- | --- |
| `_bids/<bid>/bid.json` | The manifest: documents, types, numbers, dates, team, speakers, precedence |
| `_bids/<bid>/files/` | The uploaded files |
| `_bids/<bid>/build/` | `facts.json`, `conflicts.json`, `report.json`: derived by the build from the documents' results, never edited |
| `_bids/<bid>/answers/` | `groups.json` and `pairs.json`: the model's answers about the whole bid, never asked twice |
| `_bids/<bid>/ledger/` | `corrections.jsonl` (section 5) and `summaries.json` |
| `_bids/<bid>/chat/` | One `<session>.jsonl` for each conversation, and `current.json` |
| `_docs/index.json` | Result key (document ID, file hash, pipeline version, playbook) to result folder |
| `_docs/<doc>/<result>/` | `meta.json`, `units.json`, `labels.json`, `facts.json`, `report.json`, `relations.json`, `alignment.json`, the source file |

A document is extracted once. Asking again finds the stored result and calls no model; a new extraction is stored beside the old
one. Manifests and results are written atomically.
