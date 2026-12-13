# The response outline: how it works, its tools, and what is missing

Written 2026-12-06, when the trial was ported into the app. Rewritten 2026-12-07 for the redesign of that day: one main place
for each item, evaluation statements placed like items, full questions that carry their changes, a purpose for every form and
file, conflict links, and the due date the bid team set. Updated the same day for changing the outline in words and the
outline page (sections 8.3 and 8.5). This page describes the outline as it stands: the pipeline in
`src/fact_extractor/outline/`, made by the chat's `outline` tool. Where the code and this page differ, the code is right and this
page is out of date.

**Updated 2026-12-11: the outline is the proposal outline only** (DECISIONS 9.57; [outline-proposal-only-spec.md](outline-proposal-only-spec.md)).
Step 5, "plan each part", is no longer run, by the owner's decision: what a section must say, its subsections, its key message
and proof are the writer's content outline, made after kickoff. Where this page describes the plan, a part's "must show",
"what to say", risks or guidance, that code is **kept for the content-outline tool and not called** (steps 5, 8.3 and 8.5 are
marked). The record is version 3: parts carry no `plan`, `plan_faults` or `guidance`; versions 1 and 2 still load, are shown as
version 3, and their stored plans are ignored.

The plan it grew from is archived: [outline-tool-plan.html](archive/outline-tool-plan.html). It is older than this page.
Sample outputs, both from before the redesign: [outline-durham-trial.html](outline-durham-trial.html) and
[outline-caldera-trial.html](outline-caldera-trial.html) (an early run, before the check and repair stage).

## 1. What it is

The outline turns a bid's stored facts into the proposal outline of the response (Shipley: the proposal manager's outline,
before kickoff): the parts of the response in order, where each requirement and pass/fail condition is answered, which
criteria score each part, and what was left out and why. It is for the bid manager, who hands parts to writers. What a part
must say is not here: it is the writer's content outline, made after kickoff.

Rules the owner set, which every step follows:

- **Writing instructions, and how to send them.** What a writer must write goes in the parts. How the response is packaged
  and sent (files and their names, format, size, portal, copies, the due date) is not a part: it is listed for the bid
  manager under "Packaging and sending". The due date is the bid's current value, never a model's.
- **Each item has one main place.** A requirement or pass/fail condition is answered in full in one part. It may also be
  mentioned in other parts; a mention is one line that points to the main place, not a second answer.
- **Conduct rules may be left out** (no contact with evaluators, no lobbying), with a reason. A condition on what the
  response must say or prove is never left out.
- **Limits and scoring criteria stay at the level of a main part.** They are not pushed down into subsections.
- **Nothing disappears silently.** Every requirement and pass/fail condition is placed in a part, placed at the whole
  response or a group of parts, marked "sending" (packaging and sending), "left out" (conduct) or "no response" (it asks
  nothing), each with a reason. Every evaluation statement scores some parts, scores the whole response, or is marked
  "not a criterion" with a reason. Left-out items are shown in their own section for the customer to decide.
- **Code gathers, checks, counts and applies. The model makes every judgement.** Code never quietly repairs a model
  answer: a wrong answer is refused with what was wrong and what to send instead.
- **Our own notes stay out.** Deal notes and call transcripts are internal. No prompt of the outline contains them, and
  code checks that before every model call.

## 2. Where things stand

| Piece | Where | State |
| --- | --- | --- |
| The lists, the model steps (find, structure, place), the check and repair stage, the text of the outline, the record | `src/fact_extractor/outline/` (`run.py` runs it: `make_outline`) | In the app, tested offline. Prompts are markdown files with snapshots. DECISIONS 9.44 (lists), 9.46, 9.47. Not yet run on a model since the 2026-12-07 redesign (section 9.1). |
| Answering a question, and closing one with no change | `outline/answer.py`, `outline/stored.py` | In the app, tested offline (section 8.2). |
| Changing the outline in words, withdrawing an instruction, and applying the instructions again when the outline is made again | `outline/edit.py`, `outline/instructions.py`, `outline/resume.py`, `outline/repair.py` | In the app, tested offline with a scripted model only. **Never run on a real model** (section 8.3, DECISIONS 9.49). |
| Conflict links | `outline/conflicts.py` | In the app, tested offline (section 8.4). |
| Chat tools `outline`, `get_outline`, `answer_outline`, `edit_outline`; the `[[outline:ID]]` block; the routes that read a stored outline; the click on a question's button; the download | `chat/tools_outline.py`, `api/outlines.py`, `api/chat.py` (the click), `api/wire.py` | In the app (section 8.5). |
| The outline card in the chat | `web/src/chat/OutlineBlock.tsx`, `web/src/lib/outlineView.ts` | In the app (section 8.5). |
| The outline page, `/bids/:bid/outline` | `web/src/outline/`, `web/src/lib/outlinePageView.ts`; the route `GET /api/bids/{bid}/outline` in `api/outlines.py` | In the app, with Playwright tests against a scripted server (section 8.5). Two panes, with must-show headlines, one-line items, live drafting in the same panes and the stored repair record (reshaped 2026-12-08, DECISIONS 14.17). |
| Answer keys | `evals/outline/durham.yaml`, `evals/outline/caldera.yaml` | Drafted by a model from the RFPs. **Not yet checked by a person** (`checked_by` is empty). |
| Scorer | `src/fact_extractor/eval/outline_score.py`, run as `fact-extractor eval outline` | Offline. Reads a record the app stored (`--record FILE`, or the bid's latest with `--bid ID`), of either version. The trial scripts it once also read are gone (git history keeps them). |
| Tests | `tests/outline/`, `tests/chat/test_chat_outline.py`, `test_chat_outline_answer.py`, `test_chat_outline_answer_joined.py`, `test_chat_outline_edit.py`, `test_chat_outline_marker.py`, `tests/api/test_api_outlines.py`, `test_api_outline_answer.py`, `test_api_outline_page.py`; `web/e2e/outline.spec.ts`, `outline-page.spec.ts`, `outline-live.spec.ts` | Offline, with a scripted model. |

The work was merged into main on 2026-12-06 (it was on the branch `outline-tool` until then). On the same day the trial's
steps were ported into the app; every prompt of the structure and placing steps of both recorded runs was reproduced byte
for byte by the port. The redesign of 2026-12-07 changed those prompts, so that check no longer applies.

## 3. What it reads

All of it comes from the bid's stored reading. The outline never reads a file itself.

| Input | From | Used for |
| --- | --- | --- |
| Requirements (label `R…`) | Every compliance-matrix row, plus every current buyer fact of category R or S that no shown or excluded row holds. Category S is how the response is laid out and submitted: a writer or the bid manager needs those too, so a loose layout fact is an item | The things a writer must answer, and how the response must be laid out and sent |
| Pass/fail conditions (`G…`) | Every current buyer fact of category G or X | Conditions that lose the bid when missed |
| Evaluation statements (`C…`) | Every current buyer fact of category E, in the bid's order. Only when the bid has none: the criteria the compliance matrix names for its parts, once each, without the matrix's pairing to parts | What scores each part, or the whole response |
| The buyer's prescribed parts (`P1, P2, …`) | The parts the reading names when it cuts a buyer document into blocks (the BLOCKS step) | The skeleton of the outline |
| The buyer's words for each prescribed part | The cited line and the lines under it, up to the next list item, heading or table row | So each step reads what the buyer says goes in a part |
| Headings and tables of the buyer's documents | Stored units | Context for the structure step; the rows of a form; `read_section` in the repair stage |
| Layout facts | Current buyer facts of category S | Context for the structure step |
| The due date | The bid's current value of `proposal.due` (the value the Overview shows) and where it comes from | The "Due" line of "Packaging and sending" |
| The compliance matrix's place for a requirement | The matrix view | A hint shown next to the item ("compliance matrix says: …") |
| The open conflicts | The bid's conflicts, read when an outline is shown, not when it is made | Conflict links (section 8.4) |
| The customer's instructions | The bid's latest outline, when the outline is made again | Applied again after the repair stage (section 8.3) |

"Current buyer fact" means: not deleted, level 1 (a buyer document), not replaced by a later document, and not marked as
an example. **An example is never an item**: a worked example or sample answer in the buyer's documents (a fact flagged
`example`) shows what an answer could look like; it asks nothing.

**Twins.** A pass/fail condition and a requirement can be the same thing: "Bidders must hold ISO 27001" is both a
requirement row and a pass/fail fact. When a requirement and a pass/fail condition rest on exactly the same facts, they are
twins. The pass/fail condition is placed and shown once, as "G1 (pass/fail; also R2)", and the requirement takes its place.
Each still counts in its own list.

When the reading named no parts (an old reading, or a failed BLOCKS call), a fallback step asks the model to find the
prescribed outline by reading every line of the buyer's documents. On Durham that fallback over-collected (29 "parts",
half of them the RFP's own section headings). It is kept only as a fallback.

## 4. The steps

One run, in order. Every call is made at medium effort with a cap of 32,000 tokens (thinking included). Every model
answer is checked by code. A wrong answer is asked for again once, with its earlier answer and exactly what was wrong.

### Step 1: gather (code)

Builds the three lists and gives each item a label. Finds the buyer heading each item comes from, pairs the twins,
finds the due date, and collects the prescribed parts with the buyer's words. Also lists the facts and documents that are
internal, so that no prompt can contain them. No model.

### Step 1b: find the prescribed parts (only as a fallback)

Normally the parts come from the reading. Only when it has none is the model asked to find them (one call, one ask-again).

### Step 2: structure (one model call, one ask-again)

**Given:** the prescribed parts with the buyer's words, the headings, every table row, the layout facts, the requirements
and pass/fail conditions, and the evaluation statements (only to understand what is scored; they are placed later).

**Sends back:**

- `source` and `why`: whether the parts are the buyer's, the customer's or proposed, and why.
- `parts`: the parts of the response in order (`S1, S2, …`). Each has a title, a kind (section, form, attachment or
  table), whether it is proposed, the prescribed items it comes from (`from: [P3]`), its limit in the buyer's words, where it
  comes from (`cite`), a note, and a **purpose**. The purpose is one sentence, needed for every form, attachment and
  table: what it is for and what kind of requirement is answered in it rather than in the written parts. For example:
  "Prices every line of the service; the prices asked for are answered here, not in the written parts." A section may
  leave it empty.
- `attachments`: every attachment, appendix, form and table of the buyer's documents, each "send back" or "read only",
  with a reason, and for one that is sent back, which part it is.
- `returned_as`: a prescribed item that is a form, template or file by which other parts are answered. It is then not a
  part of its own, and it names the parts it answers, the buyer's words that say so, and its own purpose.
- `not_parts`: a prescribed item that is the response as a whole, not a part of it, with a reason.
- `groups`: groups of parts (volumes), when the buyer has them.

**Code checks:** part keys unique and well formed; every `P` label answered exactly once (a part, a returned file, or
"not a part"); groups consistent; a purpose for every form, attachment, table and returned file; every attachment a list
entry with "send back" or "read only" and a part that exists. **When the buyer prescribes an outline it is the outline (§9.51): a proposed part titled as a heading of the buyer's documents is refused, and so is a `returned_as` entry that names proposed parts (a form or template the buyer asks for stays a part, and what it records is answered in it). A proposed form, attachment or table is exempt from the heading rule: an appendix the buyer only names under an H or T ref is a part of its own, proposed, with an empty `from`; `returned_as` takes P labels only.** **An answer that names a part it did not make is refused.**
If a note or reason says "return the redline separately as S15" and there is no S15, the answer is sent back with "names
S15, which is not one of your parts". A structure that still fails after the ask-again stops the run; nothing is stored.

### Step 3: place (model, 50 items a call, one ask-again)

**Given:** the parts (title, kind, limit, purpose, what it is returned as, the buyer's words, and for a form the rows of
its table, up to 40), and a batch of items, each with its heading and the matrix hint. A pass/fail condition with a twin
is shown as "gate, also requirement R5". Requirements and pass/fail conditions go in batches of 50; evaluation statements
go in batches of their own.

**Decides,** for a requirement or pass/fail condition:

- its **main place**: the one part where it is answered in full;
- any other places where it is **also mentioned**, only when the buyer's words say it is also answered, confirmed or
  recorded there, or the item is about that part;
- or the whole response, or a group of parts;
- or no place, with one of three statuses and a reason: "sending" (how the finished response is packaged and sent),
  "left out" (conduct during the bid) or "no response" (it asks nothing of the response).

A rule that is partly about sending and asks for something a writer produces is placed at the part that produces it. A
rule for how pages are written or laid out is placed, not "sending".

For an evaluation statement it decides which parts it scores, or the whole response, or that it scores nothing ("not a
criterion", for example a statement about who evaluates). An evaluation statement has no main place.

**Code checks:** every label answered once; the places exist; "whole" stands alone; a requirement or pass/fail condition
with places names a main place that is one of them; an evaluation statement names none; an item with no place has a
status allowed for its list and a reason.

### Step 4: check and repair (model with tools; section 5)

Runs only when the structure was accepted. Everything after it uses the repaired outline. When the outline is made again
and the latest one holds instructions of the customer, this step ends by applying them again, one at a time (section 8.3).

### Step 5: plan each part (NOT RUN: kept for the content-outline tool)

The outline no longer calls this step (`plan_parts`, `plan_part`, `plan_view`, `resume.plan_changed`, the plan prompt and its
checks stay in the code, each marked "Kept for the content-outline tool; the proposal outline does not call it"). A run has
five stages and its record has no plan. The rest of this step describes the kept code.

**Given:**

- the part, its limit, what it is for, what it is returned as (with the file's purpose), the buyer's words for it, and for
  a form the rows of its table;
- the evaluation statements it is scored under, and, for context, those that score the whole response;
- the items **answered here in full**;
- the items **only mentioned here**, each with the part where it is answered in full;
- the buyer's headings, and the rules of its group;
- only when the customer gave some, their instructions for this part, in their own words ("I2 | lead with the 12-month
  total"). The plan follows them in what the part leads with and stresses, as far as the buyer's items allow; where one
  goes against what the buyer asks, the plan follows the buyer and says so under risks. A part with no instruction gets
  exactly the input it had before instructions existed.

**Decides:** what the part is; what it must show; for each item answered here what to say, or "nothing to write" (only
for a plain statement of fact); for each item only mentioned here, one line that points to its main place; risks; and
whether to divide the part into subsections (a form may be divided when it collects answers on several topics; an
attachment or table never).

**Code checks:** every item answered or mentioned here appears once; an evaluation statement is never given as an item;
a statement that scores the whole response is cited only in "must show"; no item is lost in a split. A plan with faults
(or no answer) is asked again once with its earlier answer and the faults; the second answer is kept, and what is still
wrong stays in the part's `plan_faults`.

### Step 5 (was 6): write (code)

The text of the outline (the record's `markdown`, downloaded as `outline.md`), in this order:

1. what the buyer prescribes, where the structure came from, and a coverage line per list ("…, 5 packaging and sending,
   2 need no response, …");
2. what was checked and changed: the parts before and after, each change with its finding and reason, the open
   questions in full (section 5.3), the answered questions, "Your instructions" (each with its ID, the customer's words,
   its state and what it changed; only when there are some), and the findings left as they are;
3. the pass/fail conditions and where each is answered ("main S3; also S5");
4. "What to return": the forms, attachments, tables and returned files;
5. **"Packaging and sending"**: the due date, then each item marked "sending" with its reason. The due line says where
   the date comes from: `Due: 10 March 2027 at noon (RFP)` from a document, `(set by the team on 2026-12-07)` when the
   bid team set it, or `(from our own records)` when it comes from a call or deal notes, which are never named;
6. the attachments only to be read;
7. each part: its limit, what scores it, what it is for, where it comes from, what it is returned as, then the items answered
   here in full and those only mentioned here (with where each is answered in full); no plan and no instructions for the part;
8. what applies to the whole response, what is scored across the whole response, the statements that are not
   scoring criteria, what was left out, what needs no response, and what was not placed.

When the outline is downloaded, the open conflicts are added at the end (section 8.4).

## 5. The check and repair stage

The idea: the first draft is frozen. Checks find problems, an agent settles each one with a small, targeted change
through tools that code validates, and what the documents cannot settle becomes a question for the customer.

### 5.1 Findings

A finding names the check, the parts and items it is about, and what it rests on (the buyer's words for the code checks
and M3 and M4; the reviewer's words for M1 and M2). Its state is open,
fixed, asked, left (with a reason), or not settled.

| Check | Found by | What it reports |
| --- | --- | --- |
| K1 | code | A proposed part sits between the buyer's parts |
| K2 | code | A proposed part has nothing placed in it |
| K3 | code | The buyer's words for a part name a section ("Section 4"), but items from that section sit only in other parts (evaluation statements are not counted: the item tools do not move them) |
| K4 | code | Something the buyer wants sent back has no part and is no returned file |
| K5 | code | Two proposed parts (sections; a proposed form, attachment or table is skipped) draw on the same buyer sections. Settled by merging or moving the items into the buyer's part, or by asking; `no_change` is refused |
| K6 | code | A proposed part whose items all come from sections that a buyer's part's words (or a buyer's form's purpose) point to. Settled like K5 |
| M1 | model, whole outline | Two parts are the same thing (the buyer names one section, form or file twice). Between two proposed parts it is settled like K5 |
| M2 | model, whole outline | A part is a form, template or file that the buyer says is how another part is answered |
| M3 | model, one part at a time | An item is missing a place: the buyer's words say it is also answered in another part |
| M4 | model, one part at a time | An item does not belong in this part, with the buyer's exact words as proof |
| I | the customer | An instruction of the customer, in their words: a change asked in the chat or on the outline page, or one handed back when the outline is made again (section 8.3). Its ID is the instruction's (I1, I2, …) |

The code checks run before the first repair turn and again after every turn that changed something. The model checks
run once, before the first turn. Each model finding is validated by code (the parts and items exist, the item sits
where the finding says, a quote is really in the buyer's documents); one that fails is dropped and logged, never
repaired.

The per-part checker (M3, M4) is shown what the placing step was shown, plus the result: each requirement and pass/fail
condition placed in the part, with its heading, its matrix hint and every place it sits now, its main place first. It is
told an item has one main place and may rightly be mentioned elsewhere as well (where it is confirmed, where it is
explained, and the form where it is recorded). It is not shown evaluation statements as items.

### 5.2 The tools

Every call names the finding it acts on and gives a reason. Every tool is strict: nothing is cut or repaired, and a
refusal says what was wrong and what to send instead. No item tool acts on an evaluation statement.

Where the table says "the buyer's words", a call on a finding that carries the customer's words (an instruction of check
I, or a question they answered in words) may leave them out: the customer's words are then the proof, and the change
entry keeps them (`customer_words`) where it would keep the buyer's.

| Tool | What it does | What it needs | What it refuses |
| --- | --- | --- | --- |
| `merge_parts` | Makes two parts one: the dropped part's sources and items go to the kept part; an item whose main place was the dropped part now has the kept part as its main place | `keep`, `drop` | The same part twice; parts in different groups |
| `move_part` | Changes a part's position | `part`, `after` (a part key or "start") | A move into or out of a group; a move that changes nothing |
| `add_place` | Mentions items in one more part; their main place stays. With `main: true` and the buyer's words, that part becomes their main place and the old main place keeps a mention. On a finding of check I, an item that sits nowhere (left out, sending, no response, not placed) is placed at `to`, which becomes its main place | `labels`, `to` (a part or group); `main` and `buyer_words` together | "whole" (use `move_items`); an item already there (or already its main place, with `main`); `main` that is not `true`; `main` without the buyer's words, or the words without `main`; an item that sits at "whole"; an item that sits nowhere, except on a finding of check I; a requirement whose pass/fail twin is the item placed ("send G1") |
| `remove_place` | Takes items out of a part where they are only mentioned | `labels`, `from`, `buyer_words` | The item's main place ("move the main place with move_items and the buyer's words, or leave it"); a quote that is not in the buyer's documents |
| `move_items` | Takes items out of one place and puts them in another; when `from` was their main place, `to` becomes it | `labels`, `from`, `to` (a part, a group or "whole"), `buyer_words` | A missing or unverified quote; an item not at `from`; a target part that is returned as a file whose content was not given |
| `set_returned_as` | Turns a form, attachment or table part into the file that other parts are returned as; its items, main places included, go to one of those parts | `file_part`, `parts`, `name`, `why`, `items_to` | A proposed part; a part that is a section |
| `add_part` | Adds a proposed part | `title`, `kind`, `after` | A title that exists; a place inside a group |
| `remove_part` | Removes a proposed part; its items, main places included, go to `items_to` | `part`, `items_to` when it holds items | One of the buyer's parts |
| `ask_customer` | Records a question for the customer (section 5.3) | `question`, `found`, `buyer_words`, `why_open`, `options` | See section 5.3 |
| ~~`set_guidance`~~ | **Not a repair tool since 2026-12-11** (not in the tool list or the repair prompt). The function stays in `edits.py`, kept for the content-outline tool: the customer's words became guidance for the plan of a part, of every part of a group, or of every part ("whole") | `part` (a part key, a group key or "whole") | A finding that is not of check I; a part that already follows this instruction |
| `done` | Closes an instruction of the customer as carried out (its finding is "fixed") | the reason | A finding that is not of check I; an instruction with no change applied for it yet (except one handed back when the outline is made again, which may already hold) |
| `no_change` | Leaves a finding as it is. For an instruction of the customer, the reason says what stops it and what they could ask for instead | the reason | |
| `read_section` | Returns the lines of one section of the buyer's documents on the next turn | `heading` | A heading ref that was not given |

Three guarantees that are code, not wording:

1. **Nothing leaves a part, and no main place moves, without proof.** `move_items`, `remove_place` and `add_place` with
   `main` need the buyer's exact words, or the customer's own words on a finding that carries them. Code checks the quote is at least 12 characters and sits whole in one line of a
   buyer document, one heading, or one part's buyer's words as the parts list shows them (code joins those from the
   buyer's lines for the items the part answers); case, spacing and the shape of quote marks and dashes aside. Where it was
   found is kept: the line's ref, the heading's H ref, or the part key. Words sent with quotation marks around them are
   refused with a message that says to send them without the marks. Code checks that the words exist, not that they
   justify the change: that is the model's judgement.
2. **Nothing is moved into a file nobody has seen.** When a part is returned as a template or form that was not
   uploaded, items cannot be taken out of a written part into it. They can be mentioned there as well, or the customer is
   asked.
3. **The outline stays whole.** After every change code checks that each item's places exist, its main place is one of
   its places, an evaluation statement has no main place, each prescribed item is answered exactly once, and no part key
   repeats. A break here is a bug in a tool and stops the run.

### 5.3 Questions for the customer

When the buyer's documents do not settle a finding, the agent asks the customer. A question carries everything the
customer needs to answer it without opening the documents:

- **the question**, 10 to 200 characters, ending in "?";
- **what was found**, 10 to 400 characters ("The management part and the price form both describe the monthly service.");
- **the buyer's words on each side**: 1 to 4 quotes, each checked the same way as the tools' quotes (5.2), with where it
  was found;
- **why it is open**: why the documents do not settle it, 10 to 400 characters;
- **2 to 4 options.** Each has its own text, saying what choosing it means ("Answer the management part inside the price
  form"), and the one change choosing it makes, written as a call to one of the edit tools
  (`{"tool": "merge_parts", "keep": "S3", "drop": "S2"}`), or no change at all for "keep the outline as it is".

Code checks every option before the question is stored:

- at most one option keeps the outline as it is, and no two options make the same change;
- each change is an edit tool, carries no finding or reason of its own, and acts on a part or item of the finding;
- each change is **tried on a copy of the outline**: one that the tool would refuse, or that would change nothing, is
  refused with the reason. What it did is stored with the option ("Merged S2 into S3; 1 item now placed at S3");
- the same choice is asked only once: when another finding's question offers the same changes, the agent is told to
  leave this finding with `no_change`;
- one question per finding.

After the last repair turn, every option of every question is **tried again** on the final outline, because a later
change can make an earlier option wrong. A question with an option that no longer applies is taken back, and its finding
is "not settled" with the reason. Options that still apply have what they do brought up to date.

Options are numbered "1" to "4". The text of the outline shows each question with what was found, the buyer's words, why
it is open, each option with what it changes, and "None of these".

### 5.4 The loop

At most 6 turns. Each turn the agent sees the parts (with their purpose, how many items are answered in each in full and
how many only mentioned), the open findings, the items the findings name (with every place, main first, and the matrix
hint), the headings it can read, and the results of its last turn: each change applied, each refusal with its message,
each section it asked to read. It answers with a list of tool calls. Code applies them in order, runs the code checks
again, and loops. The loop ends when no finding is open, when the agent sends no calls, or when the turns run out. A
finding still open at the end, or named by calls in two turns running and still open, is "not settled". A turn in which
every call on a finding was a question refused for a new fault (not the one refused the turn before) does not count:
the agent is putting the question right, and the customer can only be asked once it passes every check. A turn in which
a change was applied for an instruction of the customer does not count either: the agent is still carrying it out.

While an instruction of the customer is open, the agent also sees their words ("THE CUSTOMER'S WORDS") and every
requirement and pass/fail condition with every place it sits now ("ALL ITEMS"), because the words may name any item. With
no such finding open, the message is exactly as it was before instructions existed.

### 5.5 What it did on the test bids (2026-12-06, one run each, before the redesign)

| | Durham | Caldera |
| --- | --- | --- |
| Findings | 13: 10 fixed, 1 asked, 2 left | 11: 9 fixed, 1 left, 1 not settled |
| Places added | 71 | 14 |
| Places removed | 0 | 0 |
| Items moved | 1 | 1 |
| Refused calls, then put right | 1 | 4 |
| Turns | 2 | 6 |

On Durham it kept the 68 Section 4 requirements in the written parts and also placed them at "5. Functional
Requirements" (returned as the Excel template, which was not uploaded), moved the proposed parts after the buyer's,
and asked: "Does the completed Attachment A - EBOP Instruction and Fillable Form answer the Workforce Diversity form
requirement?" The RFP swaps the letters A and B between its two lists, so that is a real question.

## 6. How it is scored

An answer key per bid says, with the buyer's line for each entry:

- the buyer's parts in order, and which prescribed items are the same part;
- the files that parts are returned as, and the items that are the whole response;
- where the requirements under each buyer heading belong (several homes are allowed where a bid manager could fairly
  choose);
- "open" rules, where the documents do not settle it and the right outcome is a question;
- items that must sit in two parts (Caldera: each mandatory requirement in the cover letter and in Attachment A).

The scorer compares the outline before and after repair with the key, offline, in seconds. It reads both kinds of
record (section 8.1):

- **Version 2:** an item counts as right when its **main place** is one of the key's homes; mentions are counted apart
  ("N placed items also carry mentions"). A requirement with a pass/fail twin is scored with the twin's placement. A
  question counts as asked about a part when one of its options' changes names that part.
- **Version 1:** an item counts as right when any of its places is a home, and a question's option is the part it names.
- An item marked "sending" also counts as right where a key written before that status expects "left-out".
- An item under a heading the key has no rule for is listed as "not in the key" and not scored.

Latest scores (one run each, so noisy; and the keys are not person-checked yet). These are trial runs from before the
redesign:

| | Durham, first draft | Durham, after repair | Caldera, first draft | Caldera, after repair |
| --- | --- | --- | --- | --- |
| Buyer's parts found | 11 of 12 | 11 of 12 | 15 of 15 | 15 of 15 |
| Files marked "returned as" | 3 of 3 | 3 of 3 | none expected | none expected |
| Items in the right part | 130 of 142 (91%) | 131 of 142 (92%) | 151 of 161 (93%) | 151 of 161 (93%) |
| Items that belong in two parts | 1 of 1 | 1 of 1 | 11 of 12 | 11 of 12 |
| Open rule ended in a question | 0 of 1 | 0 of 1 | 0 of 1 | 0 of 1 |

The app's own Caldera run of 2026-12-07 (also before the redesign), scored from its record: parts 15 of 15 and 14 of 15
after repair (the repair made the redline a file returned for the exceptions part, where the key keeps it a part of
its own); items 159 of 176 (90%) and 158 of 176 (89%); both
parts 11 of 12; the open rule was not asked.

The run before the checker was rebuilt shows why the key matters: that repair took the mandatory requirements out of
Caldera's cover letter (11 of 12 fell to 1 of 12) and nothing but the score showed it.

Cost of one run before the redesign: Durham 48 model calls in about 150 seconds, Caldera 42 calls in about 160 seconds.
About half the calls are the check and repair stage. The redesign adds the placing calls for the evaluation statements
(one per 50).

## 7. Known faults

| # | Fault | Seen on | Planned fix |
| --- | --- | --- | --- |
| 1 | The item tools moved a scoring criterion into a part | Durham | **Fixed 2026-12-06 (in the app).** Item tools refuse evaluation statements; the per-part checker is not shown them as items |
| 2 | K4 raised a false alarm (a workbook whose two forms are already parts) and the agent spent all 6 turns on it | Caldera | **Fixed 2026-12-06.** K4 counts a document as covered when a part comes from it; the loop gives up on a finding it failed to settle twice running and lists it as not settled |
| 3 | The first draft proposes a varying number of parts (3 one run, 7 the next), some overlapping | Durham | **Fixed 2026-12-06 (K5).** A new check for two proposed parts that draw on the same buyer sections; the agent merges or leaves with a reason |
| 4 | The doubled EBOP form is still two parts | Durham | None: the RFP contradicts itself, so it is now a question for the customer |
| 5 | The first draft varies between runs (Durham: 16, 18, 19, 20 parts with the same wording) | Durham | Not planned: the structure step is frozen and the repair stage is meant to absorb this. Not yet measured. |
| 6 | K3 matches the words "Section N" literally. It cannot tell a section of the buyer's document from a section of the response | Caldera | Open |
| 7 | A structure answer came back empty twice: the app caps a completion at 8,000 tokens, thinking included, and Durham's input is large | Durham | **Fixed for the outline's own calls:** every outline call asks for 32,000 tokens (`outline/texts.MAX_TOKENS`). The rest of the app keeps the 8,000 default; a cap per kind of call is still open. |
| 8 | Planning now and then loses an item in a split, or lists a criterion as an item (0 to 3 parts a run) | both | **Fixed 2026-12-06.** Planning asks again once, as the structure step does: same input, its earlier answer and the faults (step `5-plan-again-<part>`). A first-pass fault is recorded as `first pass: ...`; what is still wrong after the second answer stays in the part's `plan_faults` |
| 9 | The old 20-page limit was handed over beside the addendum's 22 | Caldera | **Fixed 2026-12-07** in the reading, not the outline: a plain value is replaced by a later statement whose value is under another key (`tests/bid/test_ladder.py`) |
| 10 | Neither open rule of the keys ended in a question | both | See section 9.2 |
| 11 | Two findings about the same pair of parts each ended in `ask_customer` with the same options, so the customer got one question twice in different words | Durham (the app run) | **Fixed 2026-12-06, changed 2026-12-07.** `ask_customer` refuses a question whose options make the same changes as a question already asked in this draft, names that finding, and tells the agent to call `no_change` for this one |
| 12 | Items sat in 2 to 6 parts with no say where each is answered in full (Caldera: 34 of 190) | Caldera | **Built 2026-12-07, not yet run on a model:** one main place per item; the others are mentions |
| 13 | An attachment note said "return a redline separately as S15", and there was no S15 | Caldera | **Built 2026-12-07:** the structure step refuses an answer that names a part it did not make |
| 14 | 31 evaluation facts were in no item | Caldera | **Built 2026-12-07:** every evaluation fact is an evaluation statement and is placed |
| 15 | An answer to a question changed nothing, and a near-identical outline was stored anyway | Durham | **Fixed 2026-12-07:** an answer that changes nothing stores no outline and closes the question (section 8.2) |

## 8. After the outline is made

### 8.1 The record

The app keeps each outline as one stored record, `chat/outlines/<id>.json`. The ID is `o_` and ten hex digits worked out
from the record, so the same outline stored twice is one file. A record made since 2026-12-07 has `"version": 2`; a record
with no version is version 1.

The outline:

- `id`, `version`, `about`, `created`, `model`;
- `built_from`: a fingerprint of the bid's items, their places, the buyer's parts and the due date (its value, where it
  comes from, and the day the team set it). When the bid's fingerprint no longer matches, the outline is out of date;
- `parts`, `groups`, `not_parts`, `returned_as` (the files, as the repair left them: label, name, parts, why, purpose);
- `items`, `due`, `totals`, `questions`, `answers`, `answered_from` (the outline this one was changed from by an answer,
  an instruction or a withdrawal; empty for one made from scratch);
- `instructions`: every instruction the customer gave on the way to this outline, withdrawn ones included (below);
- `repair`: the turns, findings, changes, refusals, questions, the findings the review dropped, the counts of parts and of
  places added, removed and moved, and `before` and `after`, the outline before the review and at the end (parts,
  returned files, not parts, groups, and every placement with its main place);
- `faults` and `calls` (by step);
- `timings`: one entry per model call made in this run (`step`, `started` and `seconds` to a tenth, `ok`), to see which step is slow;
- `prescribed`: the answer, the number of parts, the problems, and `found`, the prescribed parts with their P labels;
- `resume`: what answering a question needs besides `repair.after` (the attachments, why the parts were found, the
  structure's source, why and problems, the items the repair moved, and the parts it removed into another);
- `markdown`: the text of the outline.

A part: `key`, `title`, `kind`, `proposed`, `limit`, `from` (P labels), `group`, `buyer_words`, `purpose`, `tables` (the T
refs of the buyer's tables it is sent back as), `returned_as` (file names) and `returned_purpose` (one purpose per name),
`items` (answered here in full), `also` (only mentioned here), `criteria` (the evaluation statements that score it),
`rules` (the items placed at its group). A record of version 1 or 2 also has `guidance`, `plan` and `plan_faults`; version 3 has
none of them, and an older record's are ignored when it is shown.

An item: `label`, `key`, `list`, `text`, `fact_ids`, `heading`, `places`, `main`, `status`, `reason`, `where` (the bucket it
was counted in), `same_as` (its twin's label, or empty). A requirement with a twin carries its twin's places and status.

`due`: `value`, `source` ("document", "team" or "internal"), `doc` (the buyer document's name; empty for the team and for
our own records), `fact_id`, `set_on` (the day the team set it). `null` when the bid has no due date.

`totals`: per list, the total and how many went to parts, a group, the whole response, left out, no response, sending,
not a criterion, and not placed. They must add up, or the run fails. Twins count in both lists.

A question: `finding`, `question`, `found`, `buyer_words` (each `words` and `found_in`), `why_open`, `options` (each `key`
"1" to "4", `text`, `change` or `null`, `did`), `reason`.

An answer: `finding`, `question`, `option` (its key, or empty for words), `answer` (the option's text or the customer's
words), `state` ("fixed" or "left"), `did` (what each change did), `changed`.

An instruction keeps only this:

- `id` (I1, I2, … in the order given), `source` ("words", or "answer" for an answer that changed the outline);
- `words`: the customer's exact words. For an answer, code writes them: `asked "Which part answers the price
  schedule?", they answered: Answer it in Form P`;
- `at`: when it was given;
- `state`: "applied", "not applied" or "withdrawn", and `reason` (why it is not applied);
- `did`: the change lines of the last time it changed the outline ("Moved 1 item(s) (R12) from S2 (3 Technical) to S4
  (4 Management)…");
- `guidance`: what `set_guidance` named for it (only an instruction stored before 2026-12-11 has any; nothing sets it now);
- `withdrawn_at`: when it was withdrawn.

A development record from the first build of this feature, removed the same day (DECISIONS 9.49), may carry other fields
on an instruction; they are ignored.

**The closed questions.** An answer that changes nothing stores no new outline. It is kept beside the record, in
`o_<id>.closed.json`: for each finding, the option, the answer and when. Every reader of the record reads that file with
it: a closed question is no longer open, and it is listed among the answers with "the outline was left as it is".

**Old records.** A version-1 record is still shown: an option's label is used as its text, and what was found, the
buyer's words and why it is open are empty; parts have no mentions, statements or purpose. It cannot be answered: "outline
o_… was made before questions carried their changes: make the outline again". Nor can it be changed in words: "outline o_…
was made before it could be changed in words: make the outline again". A record made before answers existed at all is
refused with "was made before answers were supported".

#### The planning fields

Each part of a record has `owner`, `reviewer` (free-text names, at most 80 characters), `budget` (pages, a whole number from 0 to
9999, or empty), `due` (the draft's due date, `YYYY-MM-DD`, or empty) and `status` (Not started, Writing, In review or Done; Not
started when never set). The record has `owners`: `{"whole": ..., "sending": ...}`, the owner of the whole response and of
packaging and sending. People set them, never a model, and never as a run: `fields.set_planning` checks the values and the
sections (all or nothing) and the stored record is written over itself under the same ID. Two doors lead to it: the page's route
(`POST /api/bids/{bid}/outline/planning`, body `{"parts": ["S1", "whole"], "set": {"owner": "..."}}`) and the chat's `plan_outline`
tool (sections by number or key, with the earlier values in its result for an undo and a warning when a section's owner is its
reviewer). When the outline is made again, answered or changed in words, each part keeps its fields by its title; a part whose
title changed loses them, by design. A record made before the fields shows each part with none set. The download lists them in a
Planning table. DECISIONS 9.58.

### 8.2 Answering a question

The customer answers one open question of the bid's latest outline, by a button on the card or in the chat, with an
option or in their own words. The outline is not made again.

- **An option with a change.** Code applies the change the option carries, exactly as stored, with the option's text as
  the reason. No repair call is made. The finding is "fixed", the code checks run again, the other questions are tried
  again (section 5.3). No part is planned. A new outline is stored; the old one
  stays. If the change is now refused, nothing is stored: "the change of option 1 could not be applied: …; make the
  outline again".
- **An option with no change** ("keep the outline as it is"). Nothing is stored and no model is called. The question is
  closed (section 8.1) and the reply says: "Your answer leaves the outline as it is, so no new outline was stored."
- **Words.** The repair agent settles the finding by the customer's words, with the same tools and prompt, in up to 6
  turns. If it only leaves the finding as it is, nothing is stored and the question is closed, as above. If it changes
  something, a new outline is stored as for an option.

Refused, each with what to send instead: an outline of version 1 or older; a question already closed ("finding … was
already answered (…)"); a finding with no open question (the open ones are listed); both or neither of an option and
words; an option that is not one of the question's ("send one of: 1 (…); 2 (…)"); words that are not 1 to 500 characters;
an outline that is not the bid's latest; and a bid that changed since the outline was made (checked before anything
else, an option with no change included).

An answer that changes the outline is also kept as one of the customer's instructions (section 8.3), so it is applied
again when the outline is made again. An answer that changes nothing is not kept.

### 8.3 Changing the outline in words

**What the bid manager does.** They say what they want changed, in their own words, in one of two places: the chat, or
the box "Change the outline" at the top of the outline page. For example:

- "Move R12 to Section 4."
- "Merge the two pricing parts."
- "Put R40 back in, in the technical part." (R40 had been left out)
- "In the executive summary, lead with the go-live date."
- "Withdraw my instruction I3."

**What they see.** The chat runs it (the page's box sends the words to the chat as "Change the outline: …" and opens
it). It takes a minute or two, with progress lines ("Changing the outline (turn 1 of 6)", "Putting the outline
together"). Then the chat shows the new outline's card and says exactly what changed, for example "Moved R12 from S2
(3 Technical) to S4 (4 Management)". When part of the request was refused, it says why and what they could say instead.
The old outline stays stored; the new one is the bid's latest, and the outline page shows it.

Each change becomes an **instruction** with an ID: I1, I2, … The outline page lists them under "Your instructions": the
words, whether each is applied, not applied (with the reason) or withdrawn, what it changed, and a Withdraw button for
each one not withdrawn. The downloaded outline lists them too.

**What can be asked.** Anything the repair stage's tools can do (section 5.2), with the customer's words as the proof
where a tool would ask for the buyer's:

| They say | What happens |
| --- | --- |
| "Answer R12 in Section 4" | The item moves there; Section 4 becomes its main place |
| "Also mention R3 in the price form" | R3 is mentioned there too; its main place stays |
| "Take R3 out of the management part" | A mention is taken out (its main place stays: move it instead) |
| "Merge the two pricing parts", "Put the risk part after the method" | Two parts become one; a part changes position |
| "Add a part for case studies after Section 5", "Drop the case studies part" | A proposed part is added, or removed |
| "Put R40 in the technical part" | An item left out, for sending, needing no response or not placed is placed there, and that part is its main place |
| "In the executive summary, lead with the go-live date" | Nothing: how to write a section is the writer's content outline, made after kickoff. The chat says so and the outline is not changed (the agent has no tool for it and ends with "no change") |

**What cannot be asked yet.** Splitting a part in two; removing one of the buyer's parts (it can be merged into another,
or made the file another part is returned as); an exact undo of an earlier change (say how it should be instead). The
agent answers these with "no change" and the reason, and nothing is stored.

**Nothing changed.** When the agent cannot do what was asked, or finds the outline already does it, no new outline is
stored, no instruction is kept, and the chat says why ("Nothing in the outline was changed, so no new outline was
stored."). For example, "split the technical part in two" ends with "no tool can split a part; …".

**Withdrawing an instruction.** "Withdraw my instruction I3", or the Withdraw button on the page. I3 stays in the list as
"withdrawn". From then on:

- it is not applied again when the outline is made again;
- what it changed **stays** in this outline. Withdrawing is not an undo. The chat says so: "What it changed stays in this
  outline until the outline is made again or you say how it should be instead."

A withdrawal makes no repair call. A new outline is always stored.

**Answers are instructions too.** An answer to one of the outline's questions that changed the outline (section 8.2) is
kept as an instruction, with the question and the answer as its words (`asked "Which part answers the price schedule?",
they answered: Answer it in Form P`). It is listed, applied again and withdrawn like any other.

**When the outline is made again.** A change in words is refused once the bid has changed since the outline was made:
"the bid changed since outline o_… was made: make the outline again (the customer's instructions are applied again),
then change it". Making it again runs every step from scratch (section 4). Then:

1. the outline settles its own findings first, in the normal repair stage;
2. then each instruction not withdrawn is handed back to the repair agent, **oldest first, one short pass each** (up to 6
   turns). The agent sees the customer's words and what the instruction did last time (in the old outline's keys, which
   may now name other parts). It applies it again with the tools, calls `done` when the new outline already does what it asks,
   or calls `no_change` with the reason. An instruction that was only guidance for a plan (stored before 2026-12-11, it
   changed nothing in the outline) is not handed back: it is marked "not applied: this belongs to the content outline" and
   kept, so it is never lost without a word;
3. the instruction's state follows: "applied", or "not applied" with the reason. When the agent asked the customer
   about it instead, the reason is "the outline asks you about it: <the question>"; when no call settled it, "it could
   not be applied again: <the last refusal>".

No instruction is dropped silently. The chat names each one not applied, with why, and says the customer can withdraw it
or say what they want now. For example: I3 "answer R7 in the price form too", after R7's fact was deleted, becomes "not
applied" with the agent's reason.

Why this order: the outline's own repair runs first, so it can never undo what the customer asked; a newer instruction
runs after an older one, so it has the last word; one pass per instruction makes that order certain (one pass for all
would leave the order to the model).

**How a change in words works.** The outline is not made again.

1. Checks before anything is asked: the outline is the bid's latest, of version 2 or 3, and the bid has not changed since;
   exactly one of words (1 to 500 characters) and an instruction to withdraw; an instruction to withdraw exists ("they
   are: I1 (…), I2 (…)") and is not already withdrawn ("instruction I2 was already withdrawn on 2026-12-07"); and the
   words do not quote one of our own facts from a call or deal notes, or name such a document, because they would reach
   the outline's model ("say it again without the quote").
2. The draft is rebuilt from the record as the repair left it, exactly as for an answer (section 8.2).
3. The words become an open finding of check I, with the next instruction ID. Part keys and item labels the words name
   ("S4", "R12") are listed with it.
4. The repair agent settles it with the tools, in up to 6 turns (section 5.4), and ends with `done`, or `no_change` and
   the reason.
5. When a change for the customer opens a new finding of the code checks about what it touched (for example K1, a
   proposed part now sits between the buyer's parts, because they asked for it there), that finding is left with the
   reason "the customer's instruction I2 asks for this: "…"". The agent may fix other findings the checks raise in the
   same turns; the chat reports those as "also changed".
6. No part is planned again.
7. A new outline is stored, with the instruction: its words, its state and what it did. It is
   "applied" only when the agent ended with `done`. When the agent changed something and then ended with `no_change`
   (it could not do the rest), the change is kept and the instruction is "not applied" with the agent's reason; the chat
   is told both what was done (`did`) and what was not and why (`why_not`).

The edit is refused, and nothing is stored, when the instruction is still open after the turns ("the instruction could
not be carried out: finding I4 is open after the turns; …; nothing was changed"), or when the agent asked the customer a
question about it instead of carrying it out ("the outline's repair step asked a question instead of carrying out the
instruction (it asked: "…"), so nothing was changed: say the change more exactly, naming the part or item and where it
should go, and send it again").

**What it costs.** A change in words: one repair call a turn (usually one or two). A withdrawal: none. Making the outline again: the usual run (about 30 calls), plus
at least one repair call for each instruction not withdrawn.

**Open points the builders reported.**

- At the moment of an edit, nothing stops a new instruction from undoing an older one: the agent does not see the older
  instructions while it carries out the new one. Only the order on a remake protects them (the newer one wins).
- When the outline's own repair runs out of turns, the findings it left open are still visible while the instructions
  are applied again, and the agent may act on them in those passes.
- A "not applied" instruction keeps the change lines of the last time it applied, in that older outline's keys. The page
  and the download show them under "not applied", which can read as if they were done again.
- An edit is refused when the repair agent would have to ask the customer a question in the middle of it (see "How a
  change in words works"). The customer has to say it more exactly.

Found in review and fixed the same day (2026-12-07): guidance could be lost without a word on a remake; a partly done edit
was stored as "applied"; the refusal when the agent asked a question named no question; the page showed "Withdrawn" with no
date (the API now sends `withdrawn_at`).

### 8.4 Conflict links

When an outline is shown, code looks up the bid's open conflicts and links each one that holds a fact of an outline item:
the items, and the parts that hold them (answered in full, mentioned or scored there, plus a group or the whole response).
This is done when the outline is shown, not when it is made: a conflict settled on the Conflicts page drops its link at
once, and the outline is not made again. No prompt changes.

The links are shown in the chat's summary of an outline, on each item when the chat reads one part, in the API, and at the
end of the downloaded `outline.md`:

```
## Open conflicts

- R1 (S1, S2): in an open conflict: Two reporting intervals: 30 seconds or 60 seconds (k_9b1fbde9)
- R4, G2 (S3, whole): in an open conflict (k_5c02aa71)
```

The second line is a conflict that involves a call or deal notes: in the download it is shown by its ID only, with no
title or wording, because the file may reach the buyer. The chat and the API carry its title, marked as internal. An item that sits in no part (left out, sending) is listed with no
parts in brackets.

### 8.5 The chat tools and the pages

| Tool | What it does |
| --- | --- |
| `plan_outline` | Sets owner, reviewer, pages, draft due date and status on sections of the latest outline, in code (no model, no new outline); see "The planning fields" in 8.1. |
| `outline` | Makes the outline and stores it. When the bid has an outline already, its instructions are applied again (section 8.3). Returns its ID, the parts (key, title, kind, proposed, files returned as, how many items are answered in it in full, how many mentioned, how many statements score it), the counts left out, sending and not placed, the open questions in full, the answers, the customer's instructions (each with its ID, words, source, state and reason), the open conflicts, the number of faults and the `[[outline:ID]]` marker. Takes several minutes. Its progress lines: each of its five steps opens with a head of the exact form `Step k of 5: <name>` (`asking.step_line`; the page groups the lines after it under it), followed by what the step found in numbers: the items and rules read, the parts the buyer sets out and each part's title (`Part k of n: <title>`), the items placed, kept out and not placed, the things the check found and how they were settled, while it repairs, one line for each change as it is applied, the line the tool returned with each part key replaced by the part's title (`building.in_words`). An edit or answer says no heads, only its turn lines, and its change lines. Beside its lines it shows the outline as it is built (`outline_build` events, below) |
| `get_outline` | Reads a stored outline: the latest or one by ID, with the same summary plus `stale` (the bid has changed since it was made); or one part in full (no plan), with every item answered, mentioned or scored in it, each with its twin and the open conflicts it is in |
| `answer_outline` | The customer's answer to one open question (section 8.2). An answer that changes the outline stores the new one, keeps the answer as an instruction and returns its summary; one that changes nothing returns the same outline with `changed: false` and the sentence above |
| `edit_outline` | A change to the bid's latest outline in the customer's words (`words`, 1 to 500 characters), or the withdrawal of one of their instructions (`withdraw`, its ID); exactly one of them (section 8.3). Returns the summary of the outline it stored, with `edited`: for words, the instruction's ID, the words, its state, what was done (`did`), what was refused and why (`refused`, `why_not`) and what the checks changed after it (`also_changed`); for a withdrawal, `withdrawn`, the words and what stays in this outline (`stays`), with a sentence saying so. When nothing changed, the same outline with `changed: false` and "Nothing in the outline was changed, so no new outline was stored." Refused for an outline that is not the bid's latest ("outline X was replaced by Y: change that one") |

**An outline is made only as a step of the plan.** `outline`, `answer_outline` and `edit_outline` store an outline and
cost model calls, so they count as changes: they are refused while the chat is exploring, and run only as a step of the
plan the customer sees. Each must be called alone in its reply. None changes a fact.

The API serves a stored outline (`GET /api/bids/{bid}/chat/outlines/{id}`) with the parts and their counts, the open
questions with what was found, the buyer's words, why it is open and each option's text, whether it changes the outline
and what it does, the answers (with whether each changed the outline), `answerable`, `latest` (whether it is the bid's
latest), the customer's instructions, the open conflicts, and the totals. The `items` count on each part is the items
answered there in full. The total `items` count adds up the totals of the three lists, so twins count twice and
evaluation statements are included. These routes and the page's are in `api/outlines.py`.

The card in the chat (`OutlineBlock`) shows the parts with their kind, item count and mentions, the counts line, the open
questions in full with a button for each option and what it changes, the answered questions, the open conflicts, a
download link and a link to the outline page. It does not show the instructions.

**The outline page** (`/bids/:bid/outline`, "Response outline" in the bid's menu) shows the bid's latest outline in **two panes**
(since 2026-12-08, DECISIONS 14.17), from `GET /api/bids/{bid}/outline`. The left pane is the outline's nav: **Needs you** (open
questions, open conflicts, items left out or not placed), **Summary** (when it was made, its counts, a notice when the bid changed
since, the box "Change the outline"), **Your instructions** (with Withdraw), the parts numbered under their volumes, forms and
attachments, **Whole response**, **Packaging and sending** (with the due date) and **Left out** (left out, needs no response, not
criteria, not placed). The right pane shows the selected view, which is in the URL (`?view=`, `?view=part:S3`, `?view=leftout&tab=`),
and **All items** is one table of every item. A part's view lists its must-show headlines **only when a plan is stored**; since 2026-12-11 none is (the page's code for it is
kept for the content-outline tool, the page redesign comes later). Items are one line each;
the full text, the facts and the twin open in a drawer. Nothing the earlier page showed was dropped. The page never changes the
outline itself: the box, Withdraw and the question buttons send a chat message and open the chat, which does the work. With no
outline it offers "Make the outline". `editable` says why the outline cannot be changed in words (empty when it can): a version-1
record, or a bid changed since. (Versions 1 and 2 are shown as version 3.) Each item the page shows carries `fact_ids`, its facts in the record's order (empty for a label
the record does not list), so its label can link to the fact. `DELETE /api/bids/{bid}/outline` (204, also when there is nothing)
removes every stored outline of the bid with the questions closed on each (`stored.clear_outlines`): the page then shows none, the
customer's instructions go with them, and an `[[outline:ID]]` card of an earlier message answers 404 ("This outline is not
available."). [WEB_UI.md](WEB_UI.md) has the details.

**Live drafting is in the same panes** (`web/src/outline/useLiveOutline.ts`, `DraftingView.tsx`; the earlier separate live component
`OutlineLive` is gone). The `outline_build` events below fill the nav and the views as they arrive: each part moves from waiting to
placing and ready, and a "Drafting now" view shows the run's steps and lines. Each finding is told as it moves (found,
fixing, fixed or asking) and names the parts it touches (the `finding` event gains `parts`, part keys the page reads as titles).
When the run ends, **What I fixed** and **What I left for you** list what the repair did, and each changed part carries a note.
**The page also shows these without a run**: the page data carries the stored repair record (`repair`: each finding with its state, the
parts it names and what was done, the items moved, and the parts before and after), so they are there when the page is opened later. The record made is the same whether or not anyone
watches.

**The outline as it is built** (`outline/building.py`). While `outline`, `answer_outline` or `edit_outline` runs, the chat
streams `{"type": "outline_build", "name": <tool>, "event": {...}}` events in order with the progress lines (pending reply only,
never stored), so the page can draw the outline while it is made. Buyer's words only: an event that holds an internal fact or
names an internal document stops the run (`Asker.show`), like a prompt. The kinds:

| Kind | When | What |
| --- | --- | --- |
| `read` | after gathering | `counts`: requirements, gates, criteria, rules (numbers only) |
| `prescribed` | after the find step | `titles` of the parts the buyer sets out, in their order |
| `parts` | after the structure step, and again after every change that alters them | every part in order: key, title, group (its volume's title or ""), added (not the buyer's), purpose |
| `items` | as each placing batch finishes; once after placing for an item left unplaced; after every change that moves one | upserted by label: label, text, list, main (the part answering it in full), also (parts only mentioning it), where (part, whole, left_out, no_response, sending, not_criteria, not_placed). An item placed at a volume shows as whole; a statement scoring parts has no main, its parts in also |
| `finding` | when the check finds it, and whenever its state or what was done changes | upserted by id: text, state (open, fixed, question, left, not_settled), `parts` (the part keys it names, for the page to show as titles), did (the lines of the changes made for it); part keys read as titles |
| `written` | **not sent since 2026-12-11** (was: as each part's plan finishes) | part, and plan in the page's shape (`plan_shown`: must-show points with `headline`, `text`, `labels`) |

An edit, an answer or a withdrawal opens with a `parts` and an `items` event of the outline as it stood; its earlier
findings are not sent again, only the ones it opens or changes. The record made is the same whether or not anyone is told.

## 9. What is not done yet

### 9.1 What only a real model run can prove

The redesign of 2026-12-07 is tested offline with a scripted model only. Not yet shown on a real run:

- that the purposes the structure step writes for forms and files are useful;
- that the main places are right (the keys' two homes; Caldera's cover letter and Attachment A, 11 of 12 before);
- where the 31 Caldera evaluation statements are placed;
- that a part's plan gives a mentioned item a pointer line and not a second full answer;
- that the agent writes valid option changes, and how many refused calls that costs;
- that the Durham EBOP question now matches what was found.

**Nothing of changing the outline in words (section 8.3) has run on a real model.** All of it was tested with a scripted
model, which sends the calls the test wrote. Not yet shown:

- that the agent turns the customer's words into the right calls ("merge the two pricing parts" finds the right two),
  and how many turns and refused calls that costs;
- that it calls `no_change` with a useful reason when it cannot do what was asked, and does not do something else instead;
- that guidance changes the plan the way the customer meant, and that the plan says under risks when it goes against the
  buyer;
- that on a remake the agent applies each instruction again correctly in the new outline's keys, calls `done` only when
  the new outline really does what was asked, and gives a useful reason when it does not;
- what a remake with several instructions costs in calls and time.

Risks: the new structure checks add a way for the run to stop on a second failure; a question may go unasked when a later
change makes one of its options wrong; one more placing call per 50 statements; every outline made before the redesign now
reads as out of date (statements, twins and the due date are in the fingerprint); statements no longer get the
compliance matrix's hint; and applying the instructions again is the model's judgement each time, so an instruction
applied on one outline may be "not applied" on the next.

### 9.2 Small gaps the builders left

- The rows of a form are shown to the placing, review and planning steps, but not printed in the outline's text.
- A finding that names no part and no item (for example K4 about an attachment that has no part) cannot be asked with
  an option that changes the outline: every change must act on the finding's parts or items.
- `answerable` stays true when no question is open, for example after the last one was closed with no change.
- The `outline` tool's description still says each part has "how many items it holds"; it does not name the new counts.
- The agent is not made to ask when the documents do not settle something. On Durham it added the Section 4 items to the
  template part as well, which is safe, but the key says the right outcome is a question.
- The open points of changing the outline in words are at the end of section 8.3.

Closed on 2026-12-07: when a merge renames an item's main place, a part that only mentions the item is now planned again,
so its "answered in full at" line names the new part.

### 9.3 What the customer cannot do yet

- Change the outline in their own words in three ways: split a part in two; remove one of the buyer's parts (merge it
  into another, or make it the file another part is returned as); undo an earlier change exactly (withdrawing an
  instruction does not undo it: say how it should be instead). Everything else the repair tools can do, they can ask
  for (section 8.3).
- Give their own sections in place of the buyer's: the structure step is always told the customer has none.
- Ask for one volume only: the outline is always of the whole response.
- Export the outline other than as Markdown (Word, or a document per part).
- See where an item came from: the page shows the buyer's words but does not link to the page of the document.
- See the cost before the run: `outline` takes several minutes and about 30 model calls, more for each instruction
  applied again; the customer sees only its progress lines.

### 9.4 What the outline does not know

- **The content of a template that was not uploaded.** Durham's two Excel templates are named by the RFP and not in
  the bid, so nobody knows which requirements their tabs cover.
- **Our own material.** Win themes, pricing position and commitments from the calls and deal notes are kept out on
  purpose. An outline for our writers could use them; one that may reach the buyer must not. No such switch exists.
- **A page budget.** A limit is copied to its part. Nothing divides "22 pages for Sections 2 to 6" between them.
- **Whether a requirement is already met** by our product or by an answer in the library.

### 9.5 Measurement

- The answer keys are a model's draft. Until a person checks them, a score is an opinion. Some entries now need a
  decision: rules that expect "left-out" for items the outline now marks "sending", and items under a heading the key has
  no rule for.
- One run per bid. The spread between runs is not measured, so a one-point change means nothing.
- Two bids, and both prescribe an outline. A bid whose buyer prescribes nothing has not been tried.
- The scorer and the keys are not wired to `fact-extractor eval`.
- No recorded answers for the Java port: the recorded runs were never saved in the repository.

## 10. Proposed, in the order I would do it

1. **The owner checks the two answer keys.** Each has a short "check first" block at the top. Without this nothing
   below can be judged.
2. **One real run per bid of the redesigned outline**, scored, to check section 9.1, then one change in words, one
   withdrawal and one remake with instructions on one bid. This costs model calls, so it needs a yes.
3. **Measure the spread.** Three runs per bid, scored, to learn how much the first draft varies and whether the repair
   narrows it. Also needs a yes.
4. **Done 2026-12-07:** the card in the chat shows the full question, what each option changes, mentions and conflicts.
5. **Make "ask when the documents do not settle it" a code rule where it can be one.** For example: a K3 finding whose
   part is returned as a file that was not uploaded cannot be closed by `add_place` alone; it also needs a question or
   an upload.
6. **Done 2026-12-07, not yet run on a model:** the edit tools in the chat, so the customer changes the outline in words
   and the same strict checks apply (section 8.3).
7. **The page.** Built 2026-12-07 (section 8.5): parts in order, the box to change it in words, the instructions, the
   questions. Still missing: the "what was checked and changed" block, and each item linked to its line in the document.
8. **Templates as documents.** Prompt the customer to upload a template the buyer names and the bid lacks; once it is
   read as a fill-in form, the "returned as" part gets its real content.
9. **Later:** a completion cap per kind of call for the rest of the app; a page budget per part; an internal view that
   adds our own notes, clearly marked and never exportable to the buyer; export to Word; a third test bid whose buyer
   prescribes no outline.

Done since the first version of this page: the trial scripts kept in `poc/outline/` (2026-12-06; removed 2026-12-10, they imported deleted code; git history keeps them); faults 1 to 3 fixed
(2026-12-06); the model steps as prompt files with snapshots, the stored record, the chat tools (2026-12-06); questions
that can be answered (2026-12-07); the redesign (2026-12-07); changing the outline in words and the outline page
(2026-12-07).

## 11. Decisions that are the owner's

- Are the two answer keys right? (section 10, item 1)
- Should the repair stage ever change the outline without asking, or should every change above some size be a
  question? Today it changes freely within the three guarantees of section 5.2.
- Is "also mention it in the template part" the right answer for Durham's Section 4, or must it be a question?
  (section 10, item 5)
- May the outline use our own notes for an internal view? (section 10, item 9)
- Changing the outline in words: six choices the coordinator made and reported, not yet confirmed (DECISIONS 9.49): an
  answer that changes the outline is kept as an instruction; withdrawing an instruction does not undo what it changed;
  the customer's words are enough to move an item without the buyer's; an instruction may place an item that was left
  out; a buyer's part can never be removed; the download lists the instructions and the guidance.
- The new wording of the repair prompt, the plan prompt, the `EDIT_OUTLINE` tool text and chat rule 22 awaits approval.

## 12. Where the files are

| What | Path |
| --- | --- |
| The pipeline | `src/fact_extractor/outline/`: `run.py` (`make_outline`, the record), `state.py`, `render.py` (the text); steps `gather.py`, `lists.py`, `prescribed.py`, `shaping.py`, `placing.py`, `planning.py`; check and repair `findings.py`, `repair.py` (also `apply_again`, the instructions applied again on a remake), `draft.py`, `edits.py`; `answer.py` (answering a question), `edit.py` (changing it in words, withdrawing an instruction), `instructions.py` (the instructions), `resume.py` (what answering and editing share: the draft rebuilt from a record, the parts planned again), `shown.py` (a record as the chat and the page show it), `conflicts.py` (conflict links), `stored.py` (the records and the closed questions); `asking.py` (one model call), `texts.py` and `prompts/` (the seven system prompts), `model.py` (`Item`), `errors.py` |
| The chat tools | `src/fact_extractor/chat/tools_outline.py` (`outline`, `get_outline`, `answer_outline`, `edit_outline`); their texts in `chat/prompts/tools.md` |
| The routes | `src/fact_extractor/api/outlines.py` (a stored outline, its download, the latest outline in full for the page), `api/chat.py` (the click on a question's button), `api/wire.py` (`OutlineOut`, `OutlinePageOut`) |
| The card | `web/src/chat/OutlineBlock.tsx`, `web/src/lib/outlineView.ts` |
| The page | `web/src/outline/` (`OutlinePage.tsx`, `Tree.tsx` the nav, `ChangeBox.tsx`, `DraftingView.tsx`, `useLiveOutline.ts`), `web/src/lib/outlinePageView.ts`, `web/src/api/outlineQueries.ts` |
| Tests | `tests/outline/`, `tests/chat/test_chat_outline*.py`, `tests/api/test_api_outline*.py`, `web/e2e/outline*.spec.ts` |
| Why it is the way it is | [DECISIONS.md](DECISIONS.md) 9.44 (the lists), 9.46, 9.47, 9.48, 9.49 (changing it in words) |
| Answer keys | `evals/outline/durham.yaml`, `evals/outline/caldera.yaml` |
| Score a stored outline | `OPENAI_API_KEY= uv run fact-extractor eval outline evals/outline/<bid>.yaml (--record <o_id.json> \| --bid <bid> [--store DIR])`, a record of either version |
