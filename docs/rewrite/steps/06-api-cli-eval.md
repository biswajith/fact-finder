# Step 5: `api/`, `cli.py`, `eval/`

Goal:
- A thin HTTP layer and CLI over the services, and one evaluation package.
- Delete `web/server.py`, `web/runs.py` and the old `cli.py`.

## `api/`

`create_app(settings, services)` builds the app. `services` is injected: the ledger,
summaries, chat, the bid store, jobs and a page renderer. This replaces
`create_app`'s ad hoc test hooks.

Routes are bid-scoped; a bid of one document is the single-RFP case:

| Router | Routes |
| --- | --- |
| `bids.py` | `GET/POST /api/bids`, `GET/PATCH /api/bids/{bid}` (name, team, precedence), `DELETE` |
| `documents.py` | `POST /api/bids/{bid}/documents` (upload), `PATCH/DELETE …/documents/{no}`, `GET …/documents/{no}/lines`, `POST …/speakers/suggest` |
| `jobs.py` | `POST /api/bids/{bid}/plan` (what would run, the call count, and a cost estimate from `llm/cost`), `POST /api/bids/{bid}/process`, `GET /api/jobs/{job}` |
| `facts.py` | `GET /api/bids/{bid}/facts` (filters, views, paging), `GET …/facts/{id}`, `POST`, `PATCH`, `DELETE`, `POST …/restore`, `GET …/facts.csv?audience=team\|external` |
| `conflicts.py` | `GET …/conflicts`, `POST …/{id}/resolve`, `POST …/{id}/reopen` |
| `values.py` | `GET …/values`, `PUT …/values/{key}` (set_value) |

**`key` conflicts are wired in here** (deferred from phase 3). `bid.keys.key_conflict` exists, and `Ledger.resolve` can apply its `set_value` changes, but the build does not emit these conflicts yet. Add them to the build output and the ledger state now, next to the values route, so a buyer-vs-buyer value shows in both Values and Conflicts. This changes the golden Durham conflict count by one (it has one `needs_review` value). Record that as an intended difference.
| `changes.py` | `GET …/changes` (the feed, already worded), `POST …/changes/{id}/undo` |
| `relations.py` | `POST …/relations/{rid}/reject`, `POST …/groups/{gid}/ungroup` |
| `summaries.py` | `GET …/summaries`, `POST …/summaries/generate`, `GET …/timeline` |
| `pages.py` | `GET …/documents/{no}/pages/{n}.png` (LRU cache) |
| `chat.py` | `GET/DELETE …/chat`, `POST …/chat` (SSE), `GET/DELETE …/chat/sessions[/{id}]` |
| `dev.py` | `GET …/report` (calls, tokens, costs, including summaries) |
| `static.py` | the built frontend; `index.html` served with no-cache |

Rules kept:
- Bind to 127.0.0.1.
- The API key never reaches the browser.
- A path that escapes the runs folder returns 404.

New rules:
- Pydantic `Wire` models for every request and response. The frontend's
  `types.ts` is generated from the OpenAPI schema (`openapi-typescript`, a dev
  dependency), which replaces the 684 hand-written lines.
- Every route is tested.

The overview endpoint is not carried over. The new UI composes the overview from
`summaries` + `conflicts` + counts, or gets one; that is decided by mock 3.

## `cli.py`

| Command | Does |
| --- | --- |
| `bid create/add/speakers/show/run` | Same as today; `run` = process |
| `extract FILE` | Convenience: creates a one-document bid and runs it. It is the old `extract`, on the new path |
| `tag FILE`, `anchors FILE` | Debug output |
| `web [--port] [--reload]` | Start the server |
| `eval score\|bid\|chat\|stability\|golden` | See below |

Removed: `compare`, `precision`, `bid relate` (process re-asks RELATE itself), and
`chat-eval`'s planning modes.

## `eval/`

| Module | From |
| --- | --- |
| `score.py` | `score.py` + `read_lines` |
| `bid_eval.py` | `bideval.py` |
| `chat_eval.py` | `chateval.py`, planning modes `plan`, `plan-never`, `plan-always` |
| `stability.py` | `stability.py` |
| `golden.py` | `golden.py`; fact rules come from the playbook |
| `deepeval_suite.py` | `evalsuite.py`, without precision |

`evals/` (the DeepEval tests) stays where it is and imports `eval/`.

## Gate

- API tests green.
- `./start.sh` serves the **old** frontend against the new API through a
  temporary adapter in `web/src/api.ts`, so the app works end to end before the
  UI rebuild starts. If the adapter turns into more than a route map, skip it:
  the old UI is then offline until step 6, and the CLI and tests carry the gate.
- Deleted: `src/fact_extractor/web/`.
