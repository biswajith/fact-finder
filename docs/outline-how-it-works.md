# The response outline: how it works, its tools, and what is missing

Written 2026-12-06, updated the same day when the trial was ported into the app. This describes the outline as it stands: the pipeline in `src/fact_extractor/outline/` (made by the chat's `outline` tool) and the frozen trial script in `poc/outline/` it was ported from.
The plan it grew from is [outline-tool-plan.html](outline-tool-plan.html), which is older than this page: where the two
differ, this page is right. Sample outputs: [outline-durham-trial.html](outline-durham-trial.html) (latest run) and
[outline-caldera-trial.html](outline-caldera-trial.html) (an early run, before the check and repair stage).

## 1. What it is

The outline turns a bid's stored facts into writing instructions for the response: the parts of the response in order,
what goes in each part, what each part must show, and what was left out and why. It is for the bid manager, who hands
parts to writers, and for the writer, who needs to know what a part must say.

Rules the owner set, which every step follows:

- **Writing instructions, and how to send them.** What a writer must write goes in the parts. How the response is packaged and
  sent (files and names, format, size, portal, copies, the due date) is not a part: it is listed for the bid manager under
  "Packaging and sending". The due date comes from the buyer's facts, never from a model.
- **Conduct rules may be left out** (no contact with evaluators, no lobbying), with a reason. A condition on what the response must
  say or prove is never left out.
- **Limits and scoring criteria stay at the level of a main part.** They are not pushed down into subsections.
- **Nothing disappears silently.** Every requirement and pass/fail condition is placed in a part, placed at the whole
  response, left out (conduct) with a reason, marked "sending" (packaging and sending) with a reason, or marked "needs no response" with a
  reason. Left-out items are shown in their own section for the customer to decide.
- **Code gathers, checks, counts and applies. The model makes every judgement.** Code never quietly repairs a model
  answer: a wrong answer is refused with what was wrong and what to send instead.
- **Our own notes stay out.** Deal notes and call transcripts are internal. No prompt of the outline contains them, and
  code asserts that before every model call.

## 2. Where things stand

| Piece | Where | State |
| --- | --- | --- |
| The lists, the steps that use a model (find, structure, place, plan), the check and repair stage, the text of the outline, the stored record | `src/fact_extractor/outline/` (`run.py` runs it: `make_outline`) | In the app, tested offline. Prompts are markdown files with snapshots. DECISIONS 9.44 (lists), 9.46. |
| Chat tools `outline` and `get_outline`, the `[[outline:ID]]` block, the routes that read a stored outline, the web card and the download | `chat/tools_outline.py`, `api/chat.py`, `web/src/chat/OutlineBlock.tsx` | In the app. |
| Trial script and page of a run | `poc/outline/outline_trial.py`, `render_outline.py` | Kept as the record the port was checked against. Frozen: do not change it. |
| Answer keys | `evals/outline/durham.yaml`, `evals/outline/caldera.yaml` | Drafted by a model from the RFPs. **Not yet checked by a person** (`checked_by` is empty). |
| Scorer | `poc/outline/score_outline.py` | Offline. It reads a trial run folder, or the app's stored record (`--record`). |
| Every edit tool with good and bad input | `poc/outline/repair_harness.py`, `tests/outline/test_outline_edits.py` | Offline. |

The saved runs (prompts, answers, outlines before and after repair) are in the scratch folder
`/tmp/claude-1000/s/934055397088/scratchpad/`. It is temporary: a reboot can clear it. The scripts were copied into
`poc/outline/` on 2026-12-06 so they are not lost; the runs were not, because `poc/` keeps scripts only.

The work was merged into main on 2026-12-06 (it was on the branch `outline-tool` until then). On the same day the trial's steps were ported into the app with the three repair fixes of section 7; every prompt of the structure and placing steps of both recorded runs is reproduced byte for byte by the port, and so is the text of the outline.

## 3. What it reads

All of it comes from the bid's stored reading. The outline never reads a file itself.

| Input | From | Used for |
| --- | --- | --- |
| Requirements (label `R…`) | Every compliance-matrix row, plus every current buyer fact of category R or S (how the response is laid out and submitted) that no shown or excluded row holds | The things a writer must answer, and how it must be laid out and sent |
| Pass/fail conditions (`G…`) | Every current buyer fact of category G or X | Conditions that lose the bid when missed |
| Scoring criteria (`C…`) | The criteria the reading attached to the proposal parts; when there are none, every evaluation fact | What each part is scored under |
| The buyer's prescribed parts (`P1, P2, …`) | The parts the reading names when it cuts a buyer document into blocks (the BLOCKS step, which since x-8 runs when a buyer's base document is read) | The skeleton of the outline |
| The buyer's words for each prescribed part | The cited line and the lines under it, up to the next list item, heading or table row | So each step reads what the buyer says goes in a part |
| Headings and tables of the buyer's documents | Stored units | Context for the structure step; `read_section` in the repair stage |
| Layout and evaluation facts | Current buyer facts of category S and E | Context for the structure step (an S fact no row holds is also a requirement) |
| The due date | The current buyer fact with the key `proposal.due`, settled as the Overview settles a key (the latest document wins) | The "Due" line of "Packaging and sending" |
| The compliance matrix's place for a requirement | The matrix view | A hint shown next to the item ("compliance matrix says: …") |

"Current buyer fact" means: not deleted, level 1 (a buyer document), not replaced by a later document.

When the reading named no parts (an old reading, or a failed BLOCKS call), a fallback step asks the model to find the
prescribed outline by reading every line of the buyer's documents. On Durham that fallback over-collected (29 "parts",
half of them the RFP's own section headings). It is kept only as a fallback.

## 4. The steps

One run, in order. The model is `gpt-6-luna` at medium effort for every call.

### Step 1: gather (code)

Builds the three lists, gives each item a label, finds the buyer heading each item comes from, finds the due date, and
collects the prescribed parts with the buyer's words. No model.

### Step 2: structure (one model call, one ask-again)

**Given:** the prescribed parts with the buyer's words, headings, tables, layout facts, everything that has to be
answered, and the evaluation statements.

**Decides:**

- the parts of the response in order (`S1, S2, …`), each a section, form, attachment or table, each either from a
  prescribed item (`from: [P3]`) or proposed by the planner;
- which prescribed items are a form, template or file by which other parts are answered (`returned_as`): such a file
  is not a part of its own, and one file may serve several parts;
- which prescribed items are the response as a whole and so not a part (`not_parts`);
- groups of parts (volumes), when the buyer has them;
- for every evaluation statement, exactly one of: it scores these parts, it scores the whole response, or it is not a
  scoring criterion (with a reason);
- for every attachment and table of the buyer's documents: sent back or only read.

**Code checks:** part keys unique and well formed; every `P` label answered exactly once (a part, a returned file, or
"not a part"); every criterion answered exactly once; groups consistent. A fault is sent back once with the exact
message. A structure that still fails stops the run; a criteria fault alone does not.

### Steps 3 and 4: place (model, 50 items a call, one ask-again)

**Given:** the parts (title, kind, limit, what it is returned as, the buyer's words) and a batch of requirements and
pass/fail conditions, each with its heading and the matrix hint.

**Decides,** for each item: the part or parts it is answered in (an item may sit in several), or the whole response,
or a group; or no place, with status "sending" (how the finished response is packaged and sent), "left out" (conduct
during the bid) or "no response" (the buyer only states a fact) and a reason. Any other status is refused with a message
naming the three. A rule that is partly about sending and asks for something a writer produces is placed at the part that
produces it; a rule for how pages are written or laid out is placed, not "sending".

**Code checks:** every item answered once; places exist; an item with no place has a status and a reason.

### Step 4b: check and repair (model with tools; section 5)

Runs only when the structure was accepted. Everything after it uses the repaired outline.

### Step 5: plan each part (one model call per part, six at a time)

**Given:** the part, its limit, what it is returned as, the buyer's words for it, the criteria it is scored under, and
the items placed in it.

**Decides:** what the part is; what it must show; for each item what to say, or "nothing to write" (only for a plain
statement of fact); risks; and whether to divide the part into subsections (a form may be divided when it collects
answers on several topics; an attachment or table never).

**Code checks:** every item of the part appears once; a criterion is never given as an item; no item is lost in a
split. A plan with faults (or no answer) is asked again once, with its earlier answer and the faults; the second answer is
the one kept, and what is still wrong stays in the part's `plan_faults`.

### Step 6: write (code)

The text of the outline (`outline.md` in the trial, `markdown` in the record) has, after the coverage lines (which count "N packaging and sending"), the
checks, the pass/fail conditions and "What to return", a block "Packaging and sending": the line `Due: <value> (<document>)` when the bid has a due date, then one bullet per
item marked "sending" with its reason. "Left out" holds only the conduct items. The frozen trial in `poc/outline/` still has the two older statuses; its scorer
accepts "sending" (a key written before it expects `left-out` for packaging, and a "sending" item still counts as right there).

`outline.md`, `items.md` (every item and where it went), `report.json` (counts, faults, calls, the repair record),
`draft-before.json` and `draft-after.json` (the outline before and after repair), and every prompt and answer under
`steps/`.

The app keeps the same in one stored record (`chat/outlines/<id>.json`), and since 2026-12-06 it keeps what the scorer
needs: each part has `from` (the prescribed items, P labels, it comes from); the top level has `returned_as` (the files, as
the draft holds them after repair: label, name, parts, why); `prescribed.found` is the list of prescribed parts with their P
labels; `repair.before` and `repair.after` are the outline before the review and at the end (parts, returned_as, not_parts,
groups, criteria_whole, placements). The record's `items` and `questions` complete it. `due` is `{"value", "fact_id", "doc"}` (the buyer's `proposal.due` and the name of
its document) or `null`. `totals` hold a `sending` count per list; a record made before it existed has none, and it reads as 0.

## 5. The check and repair stage

The idea: the first draft is frozen. Checks find problems, an agent settles each one with a small, targeted change
through tools that code validates, and what the documents cannot settle becomes a question for the customer.

### 5.1 Findings

A finding names the check, the parts and items it is about, and the buyer's words it rests on. Its state is open,
fixed, asked, or left (with a reason).

| Check | Found by | What it reports |
| --- | --- | --- |
| K1 | code | A proposed part sits between the buyer's parts |
| K2 | code | A proposed part has nothing placed in it |
| K3 | code | The buyer's words for a part name a section ("Section 4"), but items from that section sit only in other parts |
| K4 | code | Something the buyer wants sent back has no part and is no returned file |
| M1 | model, whole outline | Two parts are the same thing (the buyer names one section, form or file twice) |
| M2 | model, whole outline | A part is a form, template or file that the buyer says is how another part is answered |
| M3 | model, one part at a time | An item is missing a place: the buyer's words say it is also answered in another part |
| M4 | model, one part at a time | An item does not belong in this part, with the buyer's exact words as proof |

The code checks run before the first repair turn and again after every turn that changed something. The model checks
run once, before the first turn. Each model finding is validated by code (the parts and items exist, the item sits
where the finding says, a quote is really in the buyer's documents); one that fails is dropped and logged, never
repaired.

The per-part checker (M3, M4) is shown what the placing step was shown, plus the result: each item with its heading,
its matrix hint and every place it sits now. It is told an item may rightly sit in several parts (where it is
confirmed, where it is explained, and the form where it is recorded).

### 5.2 The tools

Every call names the finding it acts on and gives a reason. Every tool is strict: nothing is cut or repaired, and a
refusal says what was wrong and what to send instead.

| Tool | What it does | What it needs | What it refuses |
| --- | --- | --- | --- |
| `merge_parts` | Makes two parts one: the dropped part's sources, criteria and items go to the kept part | `keep`, `drop` | The same part twice; parts in different groups |
| `move_part` | Changes a part's position | `part`, `after` (a part key or "start") | A move into or out of a group; a move that changes nothing |
| `add_place` | Places items in one more part; they stay where they are | `labels`, `to` | An item already there; "whole" for an item that has other places |
| `remove_place` | Takes items out of one part; they keep their other places | `labels`, `from`, `buyer_words` | An item with no other place; a quote that is not in the buyer's documents |
| `move_items` | Takes items out of one part and places them in another | `labels`, `from`, `to`, `buyer_words` | A missing or unverified quote; an item not at `from`; a target part that is returned as a file whose content was not given |
| `set_returned_as` | Turns a form, attachment or table part into the file that other parts are returned as | `file_part`, `parts`, `name`, `why`, `items_to` | A proposed part; a part that is a section |
| `add_part` | Adds a proposed part | `title`, `kind`, `after` | A title that exists; a place inside a group |
| `remove_part` | Removes a proposed part | `part`, `items_to` when it holds items | One of the buyer's parts |
| `ask_customer` | Records a question with a card of choices | `question`, `kind` ("part"), `options` (2 to 12 part keys) | A question that names an option, has no "?", or is outside 10 to 200 characters; more than one question per finding |
| `no_change` | Leaves a finding as it is | the reason | |
| `read_section` | Returns the lines of one section of the buyer's documents on the next turn | `heading` | A heading ref that was not given |

Three guarantees that are code, not wording:

1. **Nothing leaves a part without proof.** `move_items` and `remove_place` need the buyer's exact words. Code checks
   the quote is at least 12 characters and sits in one line of a buyer document (case, spacing and quote marks aside).
   Code checks that the words exist, not that they justify the change: that is the model's judgement.
2. **Nothing is moved into a file nobody has seen.** When a part is returned as a template or form that was not
   uploaded, items cannot be taken out of a written part into it. They can be placed there as well, or the customer is
   asked.
3. **The outline stays whole.** After every change code checks that each item's places exist, each prescribed item is
   answered exactly once, and no part key repeats. A break here is a bug in the tool and stops the run.

`ask_customer` follows the contract of the chat's tool of the same name (DECISIONS 9.40): one question, a card with
one button per option, labels written by code from the stored part, plus "None of these". The chat's tool offers
values or facts; the outline adds a third kind, parts. In the trial the card is only shown on the page: nothing is
clickable and an answer is not applied.

### 5.3 The loop

At most 6 turns. Each turn the agent sees the parts, the open findings, the items the findings name (with every place
and the matrix hint), the headings it can read, and the results of its last turn: each change applied, each refusal
with its message, each section it asked to read. It answers with a list of tool calls. Code applies them in order,
runs the code checks again, and loops. The loop ends when no finding is open, when the agent sends no calls, or when
the turns run out. A finding still open at the end is shown as "not settled".

### 5.4 What it did on the test bids (2026-12-06, one run each)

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

The scorer compares a run's outline before and after repair with the key, offline, in seconds.

Latest scores (one run each, so noisy; and the keys are not person-checked yet):

| | Durham, first draft | Durham, after repair | Caldera, first draft | Caldera, after repair |
| --- | --- | --- | --- | --- |
| Buyer's parts found | 11 of 12 | 11 of 12 | 15 of 15 | 15 of 15 |
| Files marked "returned as" | 3 of 3 | 3 of 3 | none expected | none expected |
| Items in the right part | 130 of 142 (91%) | 131 of 142 (92%) | 151 of 161 (93%) | 151 of 161 (93%) |
| Items that belong in two parts | 1 of 1 | 1 of 1 | 11 of 12 | 11 of 12 |
| Open rule ended in a question | 0 of 1 | 0 of 1 | 0 of 1 | 0 of 1 |

The run before the checker was rebuilt shows why the key matters: that repair took the mandatory requirements out of
Caldera's cover letter (11 of 12 fell to 1 of 12) and nothing but the score showed it.

Cost of one run: Durham 48 model calls in about 150 seconds, Caldera 42 calls in about 160 seconds. About half the
calls are the check and repair stage.

## 7. Known faults

| # | Fault | Seen on | Planned fix |
| --- | --- | --- | --- |
| 1 | The item tools moved a scoring criterion into a part | Durham | **Fixed 2026-12-06 (in the app).** Item tools refuse criteria; the per-part checker is not shown criteria as items |
| 2 | K4 raised a false alarm (a workbook whose two forms are already parts) and the agent spent all 6 turns on it | Caldera | **Fixed 2026-12-06.** K4 counts a document as covered when a part comes from it; the loop gives up on a finding it failed to settle twice running and lists it as not settled |
| 3 | The first draft proposes a varying number of parts (3 one run, 7 the next), some overlapping | Durham | **Fixed 2026-12-06 (K5).** A new check for two proposed parts that draw on the same buyer sections; the agent merges or leaves with a reason |
| 4 | The doubled EBOP form is still two parts | Durham | None: the RFP contradicts itself, so it is now a question for the customer |
| 5 | The first draft varies between runs (Durham: 16, 18, 19, 20 parts with the same wording) | Durham | Not planned: the structure step is frozen and the repair stage is meant to absorb this. Not yet measured. |
| 6 | K3 matches the words "Section N" literally. It cannot tell a section of the buyer's document from a section of the response | Caldera | Open |
| 7 | A structure answer came back empty twice: the app caps a completion at 8,000 tokens, thinking included, and Durham's input is large | Durham | **Fixed for the outline's own calls:** every outline call asks for 32,000 tokens (`outline/texts.MAX_TOKENS`). The rest of the app keeps the 8,000 default; a cap per kind of call is still open. |
| 8 | Planning now and then loses an item in a split, or lists a criterion as an item (0 to 3 parts a run) | both | **Fixed 2026-12-06.** Planning asks again once, as the structure step does: same input, its earlier answer and the faults (step `5-plan-again-<part>`). A first-pass fault is recorded as `first pass: ...`; what is still wrong after the second answer stays in the part's `plan_faults` |
| 9 | The old 20-page limit is still handed over beside the addendum's 22 | Caldera | A reading bug, not the outline's: `chat_improvement_todo.md` C7 |
| 10 | Neither open rule of the keys ended in a question | both | See 8.2 below |
| 11 | Two findings about the same pair of parts each ended in `ask_customer` with the same options, so the customer got one question twice in different words | Durham (the app run) | **Fixed 2026-12-06.** `ask_customer` refuses a choice between the same set of parts (order ignored) that is already asked in this draft, names that finding, and tells the agent to call `no_change` for this one |

## 8. What is missing

### 8.1 Not in the app at all

Done 2026-12-06: the chat tools `outline` and `get_outline`, the stored record, the routes that read it, the card on the page
and a Markdown download; the model steps and the repair stage as markdown prompt files with snapshots; offline tests, and a
replay of both recorded runs. What is still not there:

- **No recorded answers for the Java port.** The recorded runs are in the scratch folder, which is temporary.
- **The edit tools are not offered to the customer.** Only the repair agent calls them.
- **No change of the outline in the customer's words** (8.3). A question the outline asks can be answered (8.2).
- **The cost is not shown before the run.** `outline` takes several minutes and about 45 model calls; the customer sees only
  its progress lines.

### 8.2 The question comes back

Built 2026-12-07 (`outline/answer.py`):

- `ask_customer` records a question; the customer's answer (an option's key, or their own words) is applied by the same repair
  agent, with the same tools and prompt, on the draft rebuilt from the stored record. The answered finding ends `fixed` or `left`;
  if it cannot be settled nothing is stored. Only the parts that changed are planned again. The result is a new outline
  (`answered_from`, `answers`); the old one stays. Refused with a precise message: an outline made before answers were
  supported, a finding with no open question, a bad option or words, a bid that changed since the outline was made.
- "None of these" is not an answer: the page only puts the cursor in the message box; the customer then answers in words.
- The chat's `ask_customer` has no kind "part" yet.
- The agent is not made to ask when the documents do not settle something. On Durham it added the Section 4 items to
  the template part as well, which is safe, but the key says the right outcome is a question.

### 8.3 What the customer cannot do yet

- Change the outline in their own words ("move partnerships into the overview", "drop that part").
- Give their own sections in place of the buyer's. Phase 1 supports it; the trial always passes "none".
- Ask for one volume only. Phase 1 supports it; the trial always does the whole response.
- Put a left-out item back in.
- Export the outline (Word, or a document per part).
- See where an item came from: the page shows the buyer's words but does not link to the page of the document.

### 8.4 What the outline does not know

- **The content of a template that was not uploaded.** Durham's two Excel templates are named by the RFP and not in
  the bid, so nobody knows which requirements their tabs cover.
- **Our own material.** Win themes, pricing position and commitments from the calls and deal notes are kept out on
  purpose. An outline for our writers could use them; one that may reach the buyer must not. No such switch exists.
- **A page budget.** A limit is copied to its part. Nothing divides "22 pages for Sections 2 to 6" between them.
- **Whether a requirement is already met** by our product or by an answer in the library.

### 8.5 Measurement

- The answer keys are a model's draft. Until a person checks them, a score is an opinion.
- One run per bid. The spread between runs is not measured, so a one-point change means nothing.
- Two bids, and both prescribe an outline. A bid whose buyer prescribes nothing has not been tried.
- The scorer and the keys are not wired to `fact-extractor eval`.

## 9. Proposed, in the order I would do it

1. **Keep the trial safe.** Done 2026-12-06: the scripts are in `poc/outline/`.
2. **The owner checks the two answer keys.** Each has a short "check first" block at the top. Without this nothing
   below can be judged.
3. **Fix faults 1 to 3** (section 7) and score again. Code only, no wording.
4. **Measure the spread.** Three runs per bid, scored, to learn how much the first draft varies and whether the repair
   narrows it. This costs model calls, so it needs a yes.
5. **Close the question loop.** Done 2026-12-07 (`outline/answer.py`, chat tool `answer_outline`, buttons on the outline card):
   the customer's pick or words are applied by the repair agent as tool calls (merge, place, or leave) on the stored
   outline, and the result is a new outline. Still open: the chat's `ask_customer` has no kind "part".
6. **Make "ask when the documents do not settle it" a code rule where it can be one.** For example: a K3 finding whose
   part is returned as a file that was not uploaded cannot be closed by `add_place` alone; it also needs a question or
   an upload.
7. **Move it into the app, a phase at a time**, each with offline tests and recorded answers:
   - the model steps as `OUTLINE` steps with markdown prompt files and prompt snapshots (done 2026-12-06);
   - the outline stored with the changes, questions and findings in it (done 2026-12-06; the phase 1 record was removed);
   - a completion cap per kind of call (fault 7; done for the outline's calls only);
   - the edit tools behind one code path, used by both the repair agent and the chat.
8. **Chat tools.** `outline` and `get_outline` are done (2026-12-06). Still to do: the edit tools, so the customer changes the outline in words and
   the same strict checks apply. Follows the rule for every chat tool in `chat_improvement_todo.md`.
9. **The page.** Parts in order, the "what was checked and changed" block, questions as cards, left-out items with a
   "put back" action, each item linked to its line in the document.
10. **Templates as documents.** Prompt the customer to upload a template the buyer names and the bid lacks; once it is
    read as a fill-in form, the "returned as" part gets its real content.
11. **Later:** a page budget per part; an internal view that adds our own notes, clearly marked and never exportable
    to the buyer; export to Word; a third test bid whose buyer prescribes no outline.

## 10. Decisions that are the owner's

- Are the two answer keys right? (9.2)
- Should the repair stage ever change the outline without asking, or should every change above some size be a
  question? Today it changes freely within the three guarantees of 5.2.
- Is "also place it in the template part" the right answer for Durham's Section 4, or must it be a question? (9.6)
- May the outline use our own notes for an internal view? (9.11)

## 11. Where the files are

| What | Path |
| --- | --- |
| The pipeline | `src/fact_extractor/outline/`: `run.py` (`make_outline`), `render.py` (the text), `state.py`; steps `gather.py`, `prescribed.py`, `shaping.py`, `placing.py`, `planning.py`; check and repair `repair.py`, `draft.py`, `findings.py`, `edits.py`; `asking.py` (one model call), `texts.py` and `prompts/` (the seven system prompts), `lists.py`, `model.py` (`Item`), `stored.py`, `errors.py` |
| The chat tools | `src/fact_extractor/chat/tools_outline.py` (`outline`, `get_outline`) |
| Tests | `tests/outline/`, `tests/chat/test_chat_outline.py`, `tests/api/test_api_outline.py` |
| Why it is the way it is | [DECISIONS.md](DECISIONS.md) 9.44 (the lists), 9.46 |
| Answer keys | `evals/outline/durham.yaml`, `evals/outline/caldera.yaml` |
| Trial script, renderer, scorer, tool harness | `poc/outline/outline_trial.py`, `render_outline.py`, `score_outline.py`, `repair_harness.py` |
| Latest recorded runs (the port was checked against them) | `/tmp/claude-1000/s/934055397088/scratchpad/trial-durham13`, `trial-caldera12` (temporary) |
| Run the trial offline | `OPENAI_API_KEY= uv run python poc/outline/outline_trial.py <copy of runs> <bid> <out> --fake` |
| Score a run | `python3 poc/outline/score_outline.py evals/outline/<bid>.yaml <run folder>` or `... --record <o_id.json>` for a stored record |
| Page of a run | `python3 poc/outline/render_outline.py <run folder> <out.html> "<title>"` |
