# fact-extractor

Reads the documents of a bid (the RFP, its addenda, call transcripts and your own deal notes) and lists the cited facts they
state. It is built for two people:

- **A bid manager**, who decides whether to bid, plans the response, builds the compliance matrix and the submission checklist,
  and must not miss a deadline, a mandatory item, a scoring rule or a risky contract term.
- **A bid writer**, who needs the buyer's background and pain points to write the response.

Each fact is one source sentence, heading, list item or table row, with a category, flags and the page it came from. Documents
that disagree become conflicts for a person to settle. A chat and a Facts screen let the team correct the list; every change is
logged and can be undone.

Where the project is heading is in [GOAL.md](GOAL.md). Why the code is the way it is, and what was measured, is in
[docs/DECISIONS.md](docs/DECISIONS.md). The web app is described in [docs/WEB_UI.md](docs/WEB_UI.md), the chat in
[docs/CHAT.md](docs/CHAT.md), and every model call in [docs/AGENTS.md](docs/AGENTS.md).

## How it works

```
file -> units (code cuts sentences, headings, list items, table rows, pictures; each gets an ID such as p3.7)
     -> each picture read once by the model; its lines become units (p4.f1.1)
     -> one round of parallel model calls on one cached prefix:
          label every unit (3 votes) | state every unit | find contradictions | find cross-references
     -> majority vote -> facts (the model never writes the fact list)
documents of a bid, in issue order -> what a later document does to an earlier one (RELATE),
     the priority ladder, one GROUP, pair check, RULES check (our plans against the buyer's rules) and POLICY check
     (the buyer's terms and our plans against our company rules) for the bid -> the bid's facts and conflicts
     -> the Overview laid out in code, its cards written by the card runner (`cards run`) -> your changes on top (the ledger)
on request: the chat (plans, then reads and changes facts through tools), the compliance matrix, write-ups
```

Every model call, and what code does with its answer, is listed in [docs/AGENTS.md](docs/AGENTS.md).

A single RFP is a bid with one document.

## Setup

Requirements: Python 3.11 or later, [uv](https://docs.astral.sh/uv/), Node.js 26 (`web/.nvmrc`) with npm (for the web app), and an OpenAI API key
for anything that calls a model. `jq` is needed only by Ayar, the diagnostic skill (docs/AGENTS.md §7). Tests, `tag`, `anchors` and the `eval` commands that only score make no model call.

```bash
./start.sh            # installs what is missing, creates .env from .env.example, builds the web UI, serves http://127.0.0.1:8765
./start.sh --port 9000
./start.sh --dev      # development: Vite on http://localhost:5173 (open this one), the server restarts when Python changes
```

Every step of `start.sh` is skipped when it is already done. By hand: `uv sync`, `cp .env.example .env`, then
`npm --prefix web install && npm --prefix web run build` and `uv run fact-extractor web`.

`.env` holds a real key; it is git-ignored. Real environment variables win over it.

| Variable | Purpose |
| --- | --- |
| `OPENAI_API_KEY` | Needed by every command that calls a model. Reading, chat and the Overview cards need it; browsing a built bid does not |
| `FACT_EXTRACTOR_PROVIDER` | `openai` (default) or `anthropic`: who serves extraction, chat, the Overview cards and picture reading. `--provider` overrides it. The plan judge, the conflict checks and search by meaning stay on OpenAI |
| `ANTHROPIC_API_KEY` | Needed with `FACT_EXTRACTOR_PROVIDER=anthropic`. `OPENAI_API_KEY` is still needed for the plan judge, the conflict checks and search by meaning |
| `FACT_EXTRACTOR_MODEL` | Model for extraction, chat and the Overview cards. Default `gpt-6-luna`, or `claude-haiku-5-5` with the anthropic provider. `--model` overrides it |
| `FACT_EXTRACTOR_CARD_SLOTS` | Overview cards written at once across all bids (default 6; one bid takes 3 at most) |
| `FACT_EXTRACTOR_DECISIONS_MODEL` | Model for the Decisions API questions (plan judge, pair check, consistency check). Default `gpt-6-luna` |
| `FACT_EXTRACTOR_ANNOTATOR_MODEL` | Second annotator of the unit label set (`eval label-annotate`). Default: the extraction model, at high reasoning effort |
| `FACT_EXTRACTOR_CHAT_PLAN_APPROVAL` | When a chat plan waits for a yes: `risky` (default), `always` or `never` |
| `FACT_EXTRACTOR_CHAT_COMPOSE_EFFORT` | Reasoning effort of the call that writes the chat's final reply: `low` (default), `medium`, `high`, or `off` |
| `FACT_EXTRACTOR_RUNS` | The runs folder. Default `runs` |
| `FACT_EXTRACTOR_CHAT_BREAKDOWN` | `off` stops the chat breaking a new question into the parts its answer is made of before it plans. Default on |
| `FACT_EXTRACTOR_EMBED_MODEL` | The chat's search by meaning: an OpenAI embedding model. Default `text-embedding-3-small`; `off` searches by words only |
| `FACT_EXTRACTOR_CHAT_PLANNING` | Gone. Every message gets a plan, and any value but `plan` is refused |
| `OPENAI_BASE_URL` | A proxy or compatible endpoint, read by the `openai` SDK |

## The command line

`uv run fact-extractor --help` lists the commands. `--store` is the runs folder (default `runs`).

| Command | Does | Model call |
| --- | --- | --- |
| `tag FILE [--doc-id]` | Prints the tagged text the model reads | no |
| `anchors FILE [--doc-id]` | Prints the anchor map, one JSON object per unit | no |
| `extract FILE --deal-id ID [--doc-id] [--model] [--votes N] [--store] [--refresh] [--no-statements] [--no-xref] [--no-check] [--parallel N] [--out FILE] [--report FILE]` | Reads one file as a bid of one document and writes its facts (`-` is stdout). A file already read is shown from the store; `--refresh` reads it again | yes, the first time |
| `bid create NAME [--deal-id]` | Starts an empty bid and prints its ID | no |
| `bid add BID FILE... [--type T] [--number N] [--date YYYY-MM-DD] [--yes]` | Adds files and shows what each looks like. Nothing is read until you confirm (`--yes`) | a small call proposes the type, if a key is set |
| `bid speakers BID NO [NAME=buyer\|ours\|other\|unknown ...]` | Shows or sets who is on which side in a call | no |
| `bid show BID` | The documents in issue order and what each still needs | no |
| `bid run BID [--votes N] [--model]` | Reads every ready document, relates, groups, checks pairs, checks our plans against the buyer's rules (RULES) and the bid against our company rules (POLICY), builds and lays the Overview out; it writes no card | yes |
| `cards run --bid ID [--runs DIR]` | Writes the Overview cards that have no answer, a failed one or a stale one, one headless chat turn each (3 at once), and prints each card's state and cost; run again it writes none (docs/DECISIONS.md 10.13 to 10.16) | yes |
| `web [--runs DIR] [--port N] [--reload]` | Starts the chat workspace | when you chat or read |
| `eval score GOLD... --facts FILE [--show N] [--json FILE]` | Recall against a reference list, by source ID | no |
| `eval bid BID KEY.json` | Scores a built bid against a hand-made key of relations, groups and sides | no |
| `eval chat CASES.yaml [--only IDS] [--repeat N] [--parallel N] [--out DIR] [--list]` | Plays chat cases against a bid and scores them (`--list` shows the cases) | yes, unless `--list` |
| `eval conflicts CASES.yaml [--store DIR] [--only IDS] [--out DIR] [--list]` | Answers each case's conflict on a copy of a bid through the conflict-decision run and checks how it ended and what it changed (`evals/conflicts/`; `--list` checks the names and calls no model) | yes, unless `--list` |
| `eval cards CASES.yaml [--store DIR] [--only IDS] [--out DIR] [--list]` | Writes each case's Overview card on a copy of a bid with the card runner and checks what it shows: status, patterns, the facts cited, unverified figures, blocks, tools, cost (`evals/cards/`; `--list` checks the fact IDs and calls no model) | yes, unless `--list` |
| `eval home CASES.yaml [--store DIR] [--only IDS] [--out DIR] [--list]` | Sends each case's message to the Bids-page chat over a copy of the named bids and checks the reply: patterns, tools, the bids it opens, and that nothing was written (`evals/home/`; `--list` checks the store has the bids and calls no model) | yes, unless `--list` |
| `eval search GOLD.yaml [--weight W] [--top N] [--json FILE]` | Where the facts a question needs land in the chat's search, by variant (`evals/search/`) | embeds the questions only with an API key |
| `eval outline KEY.yaml (--record FILE \| --bid ID [--store DIR])` | Scores a stored outline against an answer key (`evals/outline/`) | no |
| `eval matrix BID REFERENCE.json [--store DIR]` | Scores a bid's stored matrix against a reference set (`evals/matrix/`) | no |
| `eval label-sample FILE --gold LIST... --out TSV [--n 150] [--seed 1]` | Draws the units to label, at random over all units, and fills `reference` from the hand-written lists (docs/unit-labels.md) | no |
| `eval label-annotate TSV FILE [--model]` | A second model labels the sampled units (`second`, `unsure`) | yes |
| `eval labels TSV --result labels.json... [--json FILE]` | Precision and recall of the unit labels against the label file; PROVISIONAL figures beside the reviewed ones | no |
| `eval label-review TSV --out SHEET [--result ...] [--show-extractor]` and `eval label-merge TSV SHEET` | Writes the rows a person must decide, and puts the filled sheet back | no |
| `eval stability A.json B.json [--show N] [--json FILE]` | How far two runs of one document agree | no |
| `eval check READING_DIR [--model] [--list] [--out FILE]` | Asks the CHECK call once on a stored reading (`runs/_docs/<doc>/res_*`) and shows each contradiction's sides with their units beside the reading's own; `--list` shows the prompt's size and the old Q facts | yes, unless `--list` |

Not in the table: the `eval label-*` commands take `--playbook` and `--doc-id`. `--help` on each command is
complete. The compliance matrix is drafted from the web app; `eval matrix` only scores a stored one.

`uv run python scripts/rebuild_bid.py` makes the Durham and Ulster bids again from `examples/multi-doc` (it spends tokens).

Two runs never give the same list: the model's wording and borderline calls change each time. `eval stability` says by how much.
Read a difference between two configurations against the difference between two runs of one configuration first.

## From code

`fact_extractor.api` labels units of text you already have, with your own keys and your own model client (anything with
`async complete(request, on_text) -> Response`, see `fact_extractor.llm.LLMClient`). It imports no PDF or model library. The agent
harness uses it. Its names and signatures are fixed by `tests/architecture/test_harness_contract.py`.

```python
from fact_extractor.api import SourceUnit, label_units

units = [
    SourceUnit("u1", "Proposals are due March 3, 2027.", "sentence", 1, "1", "Schedule"),
    SourceUnit("u2", "The vendor must provide 24/7 support.", "list_item", 1, "1", "Requirements"),
]
result = await label_units("rfp-1", units, my_client, votes=3)
for fact in result.facts:
    print(fact.category, fact.unit_keys, fact.flags, fact.status, fact.text)
```

`failed_calls` lists model calls that failed twice (they do not raise); check it before trusting a sparse result.

## The packages

Imports flow downward through this table: a package may import any package above it, never one below, and a test enforces
it (`tests/architecture/test_layers.py`, order in `tests/architecture/source.py:LAYERS`). The last column lists the main ones. `settings.py` (the one
place the environment is read) and `models.py` (the names the harness imports) are leaves any package may use.

| Package | Job | Depends on |
| --- | --- | --- |
| `domain` | Plain typed records: unit, fact, conflict, citation, ID rules, keys. No IO | none |
| `text` | Figure checks (dates, amounts, times), words, modal verbs | `domain` |
| `read` | Files to units: PDF, Word, sheets, JSON, notes, and the pictures in Word and PDF files; tagging for the model | `domain` |
| `playbooks` | One markdown playbook for each document type, and its parser | `text` |
| `llm` | The one place that talks to a model: the text, picture, completion, chat and Decisions clients, retry, prices, call log, a scripted fake | `domain`, `settings` |
| `store` | The runs folder: layout, atomic writes, stored results | `domain`, `read` |
| `company` | The company's own rules (one list for every bid: words, approver, on or off), kept in `runs/_company` | `domain`, `store` |
| `extract` | One document: reading its pictures, the calls, votes, facts, cross-references, speakers, document type | `domain`, `text`, `read`, `playbooks`, `llm`, `store` |
| `bid` | A bid: manifest, issue order, intake, RELATE, the ladder, reissues, GROUP, pair check, keyed values, the build, jobs | `extract`, `store`, and those above |
| `structure` | The map of a document from its units alone: sections, lists, tables | `bid`, `domain` |
| `ledger` | The corrections log, replay, undo, conflicts, the consistency check | `bid`, `extract`, `text`, `store`, `llm` |
| `summaries` | The Overview's cards as data (definitions, stored answers, the answer hash, layout, planner, suggestions) and the chat's checked write-ups | `bid`, `ledger`, `extract`, `text`, `store`, `llm` |
| `matrix` | The compliance matrix: BLOCKS, CROSSWALK and PLACE (model, on request), the rows (code), the team's decisions, the buyer's workbook | `bid`, `ledger`, `structure`, `read`, `text`, `store`, `llm` |
| `outline` | The response outline: gather, find, structure, place, check and repair, plan; answers and changes in words ([docs/outline-how-it-works.md](docs/outline-how-it-works.md)) | `matrix`, `bid`, `ledger`, `text`, `store`, `llm` |
| `chat` | The chat agent: tools, plan, turn, search, session log; the headless turn that writes Overview cards and conflict runs ([docs/CHAT.md](docs/CHAT.md)) | `outline`, `matrix`, `summaries`, `structure`, `bid`, `ledger`, `text`, `store`, `llm` |
| `eval` | Scoring, bid, chat, conflict, card and Bids-page evals, stability, the unit label set, the matrix score | `chat`, `outline`, `matrix`, `bid`, `ledger`, `summaries`, `extract`, `text`, `playbooks`, `store`, `llm` |
| `api` | FastAPI: one router for each area, no logic | `chat`, `outline`, `matrix`, `ledger`, `summaries`, `bid`, `extract`, `read`, `store`, `llm` |
| `cli.py` | The command line | `api`, `chat`, `bid`, `eval`, `extract`, `ledger`, `summaries`, `read`, `llm`, `playbooks`, `store` |

Outside the package: `web/` (the React app), `tests/`, `evals/` (chat, card and Bids-page cases, including the `speed-*.yaml` timing cases; search gold files in `search/`; the unit label files; the matrix reference set), `examples/` (the
multi-document test files with their key), `poc/` (hand-written reference lists and hand labels), `scripts/`.

## Gotchas

- **No OCR.** A scanned page has no text layer and gives few or no units; a full-page image is taken for a scan or a background,
  not a picture. Pictures inside a page or a Word file are units, and the model reads each one once (docs/AGENTS.md). Run `tag`
  or `anchors` first: the unit count should look plausible. Headings come from font size and bold short lines; tables from the words on the page. Odd layouts
  (multi-column, rotated pages) can mis-tag, so read the `tag` output when results look wrong.
- **Reading costs tokens.** About 50k output tokens for a 50-page RFP, two thirds from the three label votes, plus one call for each picture. The review step of the
  web app and `POST /api/bids/{bid}/plan` show an estimate before anything runs. `--parallel` (calls at once, default 48) lowers the
  load if you hit rate limits.
- **A document is read once.** The result is stored and found again by the file's content, the pipeline version and the
  playbook, so opening it again calls no model. `--refresh` reads it again, beside the old result. A picture's reading is stored by
  the image's hash (`_pictures/`) and never asked for twice.
- **Caching depends on a byte-identical prefix.** The system prompt and the tagged document must not change between calls. Put new
  instructions in the task message. Check `cache_hit_calls_2_to_n` in a run report; near 0 means the cache is not working.
- **Runs are noisy.** About one unit in ten gets a different code between two reads of one document, and no temperature or seed is
  set. A fact whose three votes did not all agree is marked `2/3`. Compare configurations against that noise.
- **The checks cover citations and figures, not truth.** A fact can cite real units and still be a wrong reading. Review
  `needs_review` and `conflict` facts, and spot-check the rest against the cited text.
- **Square brackets and cell separators.** In the tagged text, square brackets of the source become round and table cells are
  joined with ` ; `, so they cannot be mistaken for an ID or the `|` separator. The anchor map keeps the original.
- **Old stored runs do not load.** The rewrite reads only its own format. Durham and Ulster have to be read again
  (`scripts/rebuild_bid.py`).
- **Live runs are few.** The rewrite was run live once on Durham and Ulster (docs/live-run-2026-11-30.md), and pictures on
  Durham (DECISIONS 1.15). The tests use scripted models and never call one.

## Tests

```bash
uv run pytest -q                       # no network, no model call; about 3,300 tests
uv run mypy                            # strict, src/fact_extractor
uv run ruff check src tests scripts evals   # lint; CI runs this and every check above that calls no model
npm --prefix web run test              # vitest
npm --prefix web run build && npm --prefix web run e2e   # Playwright against a scripted server
```

`.env` is read by the CLI, so a key in it changes the result of four tests in `tests/test_cli.py` that expect none: run them with
the key unset.

## Documents

| File | What it is |
| --- | --- |
| [GOAL.md](GOAL.md) | Where the project is heading, and where it stands |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Every decision, lesson and measurement, each with its source in the code |
| [docs/WEB_UI.md](docs/WEB_UI.md) | The pages, API routes, the chat's stream, the ledger, the files on disk |
| [docs/CHAT.md](docs/CHAT.md) | How the chat works: the turn, planning and approval, the judge, the tools and guards, the prompts, the log |
| [docs/AGENTS.md](docs/AGENTS.md) | Every model call and what code does with its answer; the chat agent; the harness API; Ayar, the diagnostic bot |
| [docs/todo.md](docs/todo.md) | Everything still open, in one list |
| [docs/unit-labels.md](docs/unit-labels.md) | The unit label set: sampling, annotating, reviewing, scoring |
| [docs/live-run-2026-11-30.md](docs/live-run-2026-11-30.md) | The first live run after the rewrite: recall, cost, time, stability |
| [docs/compliance-matrix-proposal.md](docs/compliance-matrix-proposal.md) | The compliance matrix: design, reference set, model runs |
| [docs/split-votes.md](docs/split-votes.md) | Analysis from the design review |
| [docs/archive/](docs/archive/) | Plans that were built or dropped, and docs about the code before the rewrite; each says where the current description is |
| [docs/mocks/pictures/](docs/mocks/pictures/) | The approved mocks of pictures and tables in the app |
| [examples/multi-doc/KEY.md](examples/multi-doc/KEY.md) | The made-up call and notes for Ulster and Durham, and what they plant |
