# Agents and model calls

Every place this project asks a model, what it is asked, which client sends it, and what code does with the answer. One rule
runs through all of them: **the model answers closed questions about units and facts; code builds the lists, checks every
answer, and stores it so it is never asked twice.** The only open-ended agent is the chat ([CHAT.md](CHAT.md)).

Also here: the developer-side agent (Ayar, the diagnostic bot) and the API another agent harness uses.

## 1. The clients

All model traffic goes through `src/fact_extractor/llm/`, the only package that imports a model SDK (OpenAI, Anthropic). Tests swap every client
for a scripted one (`llm/scripted.py`), so no test calls a model.

| Client | File | Shape | Used by |
| --- | --- | --- | --- |
| `OpenAIClient` (`LLMClient`) | `llm/openai_client.py` | Streamed text completion of a `Request`, retried by `llm/retry.py`, logged by `llm/calllog.py` | Extraction rounds, RELATE, GROUP, RULES, POLICY, CLASSIFY, WHO |
| `OpenAIPicture` (`PictureClient`) | `llm/picture.py` | One image and a task, strict JSON schema, not streamed, retried by `llm/retry.py`. The only call that sends an image | PICTURE |
| `OpenAICompletion` (`CompletionClient`) | `llm/completion.py` | A plain answer to a system prompt and a user message, no tools | Write-ups and tables of the chat (`summarise`, `table`), the matrix, the outline |
| `OpenAIChat` (`ChatClient`) | `llm/chat.py` | Streamed turn with tools: text pieces, then complete tool calls, then token counts | The chat loop and compose call |
| `AnthropicClient`, `AnthropicPicture`, `AnthropicCompletion`, `AnthropicChat` | `llm/anthropic_text.py`, `llm/anthropic_chat.py` | The same four shapes on Claude, chosen by `FACT_EXTRACTOR_PROVIDER=anthropic`; `llm/providers.py` builds whichever the provider names | As the OpenAI four |
| `OpenAIDecisionsClient` (`DecisionsClient`) | `llm/decisions.py` | Typed questions answered with probabilities (`choice`, `predicates`), through langchain-openai | The plan judge, the pair check, the consistency check |

Provider: `FACT_EXTRACTOR_PROVIDER`, `openai` (default) or `anthropic` (DECISIONS 13.8). Models: `FACT_EXTRACTOR_MODEL`
(default `gpt-6-luna`, or `claude-haiku-5-5` with anthropic) for everything but the Decisions questions, which use
`FACT_EXTRACTOR_DECISIONS_MODEL`. Prices for the cost estimates are in `llm/cost.py`. Every call is logged with its purpose,
tokens and seconds: a document's calls in its `report.json`, the bid's in the build report, the chat's in its session log.
Every client maps the SDK's errors to `RateLimited` or `CallFailed` (`llm/openai_common.py`, `llm/anthropic_common.py`).

## 2. Reading one document (`extract/`)

`extract/pipeline.py`. Before the round, each picture is read once (PICTURE), so its readings are units like any other. Then
one round of parallel calls on one cached prefix (the system prompt and the tagged document), and votes in code. Nothing in
the round depends on another call's answer. CLASSIFY and WHO are small calls made at intake, before reading.

| Call | Asks | Answer | Code then |
| --- | --- | --- | --- |
| LABEL ×votes (default 3) | For every unit: a category code, `=` (continues the unit above) or `-` (no fact), flags, a key and value, names | One line per unit, `END\|n` | Majority vote per unit; a fact is a coded unit with its continuations (`extract/facts.py`). A unit whose votes split is marked `2/3` |
| STATE | One plain statement per coded unit | One line per unit | The fact line shown in the app |
| CHECK | Contradictions inside the document | ID lists and a note | Conflicts of origin `check` |
| XREF | Cross-references ("see Section 3.15") | Unit and target | Verified in code; a broken one is a conflict of origin `xref` |
| PICTURE (once per picture, before the round) | What kind of picture, and each piece of information it shows | Strict JSON | Each line becomes a `reading` unit after the picture, labelled like any other; stored by image hash (`extract/pictures.py`) |
| CLASSIFY (on upload) | The document's type, issue number and date | Closed line | A proposal the person confirms (`extract/classify.py`) |
| WHO (calls only) | Who speaks each line of a transcript | One line per line, batches of 80 | Speakers and sides the person confirms (`extract/speakers.py`) |

A missing unit in an answer is asked again (`CallSpec.cover`). The playbook of the document's type (`playbooks/*.md`) supplies
the codes and rules. The words sent to the model are markdown files: `playbooks/*.md` and `playbooks/shared/` (the frame, the category definitions and the flag tests), and the task texts in `extract/prompts/` (DECISIONS 15.8). The result is stored under `_docs/` keyed by file hash, pipeline version and playbook, and is never
regenerated.

## 3. Building a bid (`bid/`)

`bid/process.py:Reader` runs these after each document is read, in issue order.

| Call | Asks | Code then |
| --- | --- | --- |
| RELATE (per later document, in batches) | For each unit, what it does to the earlier documents: `REPLACES`, `REMOVES`, `CONFIRMS`, `CLARIFIES`, `DISAGREES`, `ADDS`, choosing targets among candidates code gathered | Lines naming a target code did not offer are dropped; the priority ladder (`bid/ladder.py`) decides what a relation does to a fact. Asked again only for units left unanswered (`bid/relate.py`) |
| GROUP (once per bid, per category) | Which facts state the same point, and which are items of one list | A "same" group whose figures differ stays separate. Stored in `answers/groups.json` (`bid/group.py`) |
| Pair check (Decisions) | For each pair code listed as possibly disagreeing ("depends", and "related" or "old value" pairs keys do not settle): do they give different values or rules for the same thing? | 0.7 or more becomes a conflict of origin `pair`; 0.5 to 0.7 is "may conflict". Stored in `answers/pairs.json` (`bid/pairs.py`) |
| RULES (once per bid, after the pair check) | Which of our plans (current facts of levels 3 and 4: our side of a call, the deal notes; up to 120) break which of the buyer's rules (gates and rules of conduct, levels 1 and 2; up to 80), whichever document came first | Lines `P<n>\|R<n>,R<n>`; a number out of range is dropped. Each pair becomes a "breaks a rule" conflict, its ID fixed by its two facts so a breach RELATE also found shows once; a pair whose relation the team rejected is skipped. Stored in `answers/breaches.json` with the prompt it was asked with; asked again only when the plans, the rules or the wording change, and a failed call keeps the stored answer (`bid/breaches.py`, `bid/prompts/rules-system.md`). Same client as RELATE |
| POLICY (once per bid, after RULES) | Which of the bid's statements break which of our company rules (the rules that are on, `C<n>\|name\|words`). Statements: the buyer's current facts of levels 1 and 2 in the categories contract, gate, disqualifier, requirement and submission, and our own of levels 3 and 4 (`S<n>\|buyer or ours\|source\|text`), in batches of 150, then one extra `POLICY-JOIN` call (`bid/prompts/policy-join-system.md`, only when a rule has two or more exceptions) that joins exceptions which are the same commitment | Lines `S<n>,S<n>\|C<n>\|asks\|within`, one per commitment and rule (repeats and list items together), then `END\|n`; a number out of range, or an empty asks or within, is dropped. Each line becomes one "company rule" conflict naming the rule's approver and worded from asks and within, its ID fixed by the first statement and the rule. Scored by `eval policy`. Stored in `answers/policy.json` with the rules and statements it was asked with; asked again only when they or the wording change. When the rules changed since, the Conflicts page offers "Check again" (`bid/policy.py`, `bid/prompts/policy-system.md`). Same client as RELATE |

Keyed values (`bid/keys.py`) are settled in code, not by a model.

## 4. On request

| Call | Triggered by | Asks | Code then |
| --- | --- | --- | --- |
| Consistency check (Decisions) | Adding or editing a fact (page or chat) | For the 8 nearest facts by the chat's search: does the changed fact give a different value or rule for the same thing? | 0.7 or more: a conflict (page, `add_fact`) or a finding for the agent (`edit_fact`). Skipped without a key (`ledger/consistency.py`) |
| New facts and the cards (Decisions) | The card runner's quiet pass, after the team added a fact (page or chat) and the bid was quiet for the debounce time; a key must be set | One predicate per written, fresh card: does any fact added since its run started belong in its answer? (`chat/prompts/card-new-facts.md`, wording awaiting review) | 0.3 or more: the card is queued for `facts_added`. One line per request in `cards/_new_facts.jsonl`; never breaks the run (`chat/card_new_facts.py`, DECISIONS 10.17) |
| Write-up PLAN and WRITE | The chat's `summarise` tool | PLAN: sections, claims citing facts and changes, pictures and tables to show. WRITE: the checked plan as prose | Between them code drops claims whose figures are not in their facts and recomputes table comparisons (`summaries/writeup.py`) |
| TABLE (logged as WIDGET_TABLE) | The chat's `table` tool: one row for each item asked for, in the table's columns, for each batch of 60 facts (batches run at once) | Code checks each row like a write-up claim (every figure in its cells is in the facts and changes it cites), drops rows that fail, orders the rest by the facts, and lists the facts no row cites. Stored in `chat/tables/t_<hash>.json` (`summaries/table.py`, `chat/tools_table.py`, `summaries/prompts/widget-table.md`) |
| An Overview card | After a read, a card added, accepted or stale (`chat/card_runner.py`), or `fact-extractor cards run` | One headless chat turn with the card's prompt as the message and the read and output tools only (`chat/headless.py`); no plan waits for a yes | The answer's cited facts and unchecked figures are worked out (`chat/card_cites.py`), its staleness hash made (`summaries/answer_hash.py`), and the result stored in `widgets.json` (`summaries/card_results.py`) |
| A conflict run | The customer's answer to a conflict that carries changes (`POST .../conflicts/{id}/answer`) | One headless turn with the conflict-decision prompt and the read tools plus `edit_fact`, `add_fact`, `delete_fact`, `set_value`; it never resolves a conflict | Its changes are tagged with the run and taken back with the answer; record and log in `ledger/conflict-runs/` (`chat/conflict_runner.py`) |
| Matrix BLOCKS, CROSSWALK, PLACE | Draft the matrix (Compliance matrix page) | BLOCKS: the kind and place of each block of a buyer document (asked once more when its answer has lines code could not use). CROSSWALK: the proposal outline across documents. PLACE: where each remaining requirement row goes | Rows and the team's decisions are code; every answer is stored in `answers/matrix.json` and not asked twice (`matrix/service.py`) |
| OUTLINE_FIND | The chat's `outline` tool, only when the reading named no prescribed parts (step `1b-find`, once more `1b-find-again`) | Does the buyer prescribe the parts of the response, and which, citing lines | Every cite must be a line of the buyer's documents; asked again once with the faults, else the run goes on with no prescribed outline (`outline/prescribed.py`, `prompts/find-system.md`) |
| OUTLINE_STRUCTURE | `outline` (step `2-structure`, once more `2-structure-again`) | JSON: the parts in order with kind, source, limit and purpose; the attachments sent back or only read; files parts are returned as; prescribed items that are not parts; groups | Strict checks (every P label once, purposes, attachments, no part named that it did not make); asked again once with the faults; a second failure stops the run and nothing is stored (`outline/shaping.py`, `prompts/structure-system.md`) |
| OUTLINE_PLACE, OUTLINE_PLACE_AGAIN | `outline`: requirements and pass/fail conditions in batches of 50 (`3-place-batch<n>`), evaluation statements in their own batches (`3-place-criteria<n>`); the faulty labels once more (`3-place-again-<batch>`) | JSON: for each item its places and main place, or no place with a status (sending, left out, no response; not a criterion for a statement) and a reason | Each placement checked; faults asked again once, what is still wrong stays unplaced and counted (`outline/placing.py`, `prompts/place-system.md`) |
| OUTLINE_REVIEW | `outline`: the whole outline once (`4b-review-V1`) and each part that holds items (`4b-review-<part>`, six at a time) | Findings: two parts that are one, a part that is another's file; an item missing a place, or in the wrong one, with the buyer's words | Each finding validated (parts and items exist, the quote is in the documents); a bad one is dropped and logged (`outline/repair.py`, `prompts/review-all-system.md`, `review-part-system.md`) |
| OUTLINE_REPAIR | `outline`, while a finding is open (`4b-repair-<turn>`, at most 6 turns); then, when the outline is made again, once for each of the customer's instructions not withdrawn, oldest first (`4b-again-<id>-<turn>`, at most 6 turns each) | JSON: tool calls that settle the findings (edit tools, `ask_customer`, `done`, `no_change`, `read_section`; `set_guidance` is not offered since 2026-12-11) | Each call validated and applied in order, or refused with the reason for the next turn; an option of a question is tried on a copy first; questions tried again after the last turn. An instruction handed back ends applied, or not applied with the reason (`outline/edits.py`, `outline/repair.py` `apply_again`, `prompts/repair-system.md`) |
| OUTLINE_PLAN, OUTLINE_PLAN_AGAIN | **Not called since 2026-12-11** (the outline is the proposal outline only, DECISIONS 9.57); the code is kept for the content-outline tool. Was: `outline`, one call per part, six at a time (`5-plan-<part>`, once more `5-plan-again-<part>`); after an answer, a change in words or a withdrawal, only the parts that changed | JSON: what the part is, what it must show, what to say for each item answered or mentioned there, risks, whether to divide it | Every item once, no evaluation statement as an item, nothing lost in a split; asked again once, what is still wrong is kept as the part's `plan_faults` (`outline/planning.py`, `prompts/plan-system.md`) |
| OUTLINE_ANSWER | `answer_outline` with the customer's own words (`7-answer-<turn>`, at most 6 turns); an option is applied by code with no call | The same repair prompt and tools, with the customer's answer shown | The finding must end fixed or left; only `no_change` stores nothing and closes the question (`outline/answer.py`) |
| OUTLINE_EDIT | `edit_outline` with the customer's words (`8-edit-<turn>`, at most 6 turns); a withdrawal makes no repair call | The same repair prompt and tools, with the customer's instruction shown as a finding of check I and every item listed | The finding must end fixed (`done`) or left (`no_change`); when no change was made nothing is stored; asked or still open is refused and nothing is stored. Not yet run on a model (`outline/edit.py`, DECISIONS 9.49) |
| Speaker suggestion | Intake, call speakers step | WHO, as above | |
| `eval label-annotate` | The command | A second model labels sampled units | Helps a person fill the label file (`eval/annotate.py`) |
| `eval chat`, `eval conflicts` | The commands (not with `--list`) | Chat cases; or a customer's answers to conflicts through the conflict run | Scores, never stored in a bid; each case runs on its own copy (`eval/chat_eval.py`, `eval/conflict_eval.py`) |

## 5. The chat agent

The one agent that chooses its own steps. It plans every message (look up with read-only tools, propose a plan listing its
changes), waits for a yes when the plan is risky, carries it out with tools that write to the ledger, and writes the reply in a
separate compose call. A Decisions API judge reads the reply to a waiting plan. Two more calls run before the plan on a new question: a question breakdown (one call splits it into the parts its answer is made of, and each part is searched; off with `FACT_EXTRACTOR_CHAT_BREAKDOWN=off`; `chat/breakdown.py`) and winners (when a lookup returns a replaced fact, one call asks what the fact that replaced it means for the answer, and those lookups run first; `chat/winners.py`). Code guards every step. All of it is in
[CHAT.md](CHAT.md).

## 6. The harness API

`fact_extractor.api` (`api/facade.py`) lets another agent harness label units it already has, with its own model client
(anything with `async complete(request, on_text) -> Response`) and its own IDs. It runs the same unit-labelling pipeline as `fact-extractor extract`
and returns facts that cite the caller's keys, and `failed_calls`; it imports no PDF or model library. Its names and signatures are fixed by
`tests/architecture/test_harness_contract.py`. The harness and this repo stay separate: storage, chat, the API and the web app
stay here (decided 2026-11-30). Example in the README.

## 7. Ayar, the diagnostic bot (for developers)

A Claude Code skill in `.claude/skills/ayar/`, not part of the app. When a developer writes "Ayar, ..." or brings a support
ticket from a bid manager or writer, Claude loads it (`CLAUDE.md`). Ayar walks the evidence on disk to a verdict (APP, NOT APP,
BY DESIGN, UNCLEAR) and a handoff to paste into the ticket.

| File | Holds |
| --- | --- |
| `SKILL.md` | Who Ayar is, the opening, safety rules (read only; ask before spending tokens or changing a bid; work on a copy of the runs folder) and the walk |
| `TICKETS.md` | One decision tree per ticket class, T1 to T11 |
| `EXPECTED.md` | E1 to E30: behaviour that is by design, each with its source |
| `EVIDENCE.md`, `env.sh`, `state.py` | The commands that read each artifact |
| `HANDOFF.md` | The handoff template |
| `tickets/` | Made-up tickets K01 to K12 with setup scripts and expected verdicts, for testing the skill |

The design and its reasoning are in [archive/diagnostic-bot-proposal.md](archive/diagnostic-bot-proposal.md). When the chat, the ledger or the
pipeline change behaviour on purpose, update `EXPECTED.md` (and the `file:line` sources there) with it.
