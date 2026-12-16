# Spec: the outline is the proposal outline only

Written 2026-12-11. Rewritten twice the same day: first after reading the stored Durham outline, then after the owner's
review of the mock ("it still looks like content planning happened"). Status: **approved 2026-12-11 ("go ahead, build this"); every open question below is taken at its recommended answer.**  **Built 2026-12-11:** 2a3565f (Part A), e9e1657 (Part B), ed28706 (Plan page), 696b6b3 (live build). Not yet run on a model. The page and the chat are in [outline-ui-spec.md](outline-ui-spec.md); the mock is
[outline-ui-mock.html](outline-ui-mock.html).

## 1. The problem

Users say the outline, on its page and in the chat, does two jobs when it should do one.

In the Shipley process there are two outlines:

- **The proposal outline**, by the proposal manager, before kickoff. It follows the buyer's required format, maps each
  requirement to one section, says what scores each section, and gives each section an owner, a page budget and a due
  date. It is the bid's project plan: the bid manager hands it out at kickoff and tracks it until the drafts are in.
- **The content outline**, by each writer, after kickoff, for one section: our key message, our points and their order,
  our proof, our graphics.

Our outline is made in six steps. Steps 1 to 4 are the proposal outline: find the buyer's sections, build the structure in
the buyer's order, place every requirement and evaluation criterion, then check and repair. **Step 5, "plan each part", is
content planning.** On the Durham run (2026-12-09, 17 sections, 18 of the run's 49 model calls), it added four things,
all of them the writer's job:

1. **Subsections the model made up.** Every Durham subsection was the model's own. Section 5 was split into 9 ("Discovery
   and Requirements Analysis", "Data Migration", "Training Testing and Acceptance"…). That is how a writer organises an
   answer.
2. **Writing advice.** "What to say" for each requirement, "Must show" paragraphs, and "risks" that are mostly tips:
   "explain how the listed components fit together", "the response needs to demonstrate that alignment", "make the
   assumptions explicit".
3. **Which requirement earns which criterion's points.** "Must show: Show relevant ERP competence (C2, R82)". Planning how
   to score is the writer's job. The proposal outline only says which criteria score a section.
4. **"Nothing to write"** judgements on requirements.

What the proposal outline needs from a section (its criteria, its requirements, its mentions) is already decided by step 3,
before any plan is made. Step 5 adds nothing the proposal manager needs.

## 2. What changes

### Part A: the outline stops at the proposal outline

**A1. Step 5 is no longer run.** Making the outline ends after the check and repair stage. The record has no plan, no
subsections, no "must show", no "what to say", no risks.

**A2. A section shows only what the buyer said and what the outline decided by placing.** For each section:

- its number, title, kind (section, form, attachment), page limit, what it is returned as;
- the buyer's words for it;
- **scored by**: the criteria placed at it (step 3), in the buyer's words;
- **requirements answered here**: the buyer's words, grouped under the buyer's heading each one came from (for example
  "1.1 Purpose", "4.2 Project Objective"). These are where the buyer asked, not headings for the response, and the page
  says so;
- **also mentioned here**: with the section where each is answered in full;
- **checked**: facts code finds without a model. No criterion scores it. No page limit given. The buyer's format does not
  name it (the outline added it). A template the buyer names is not uploaded. Open conflicts on its requirements, with a
  link.

Example, Durham section 1, before and after:

> Before: **Must show** · Show relevant ERP competence: "Make the ERP offering and relevant competence clear, including
> evidence of successful Oracle ERP implementations in local government…" (C2, R82). **What to say** for R82: "State
> experience successfully implementing…". **Risks**: "No criterion is scored specifically under this part, so its direct
> scoring target is not stated."

> After: **Requirements answered here** · under the buyer's "4.2 Project Objective": R82 "The ideal proponent should
> have experience successfully implementing Oracle ERP in a local government environment." **Checked**: no criterion
> scores this section on its own; the buyer gives no page limit.

**A3. Forms and attachments that no criterion scores show as a checklist** of what to fill in or attach. It's the same
data shown differently, with no model call.

**A4. Writing instructions are not taken.** "In pricing, lead with the 12-month total" is about how a section is written.
The chat says it belongs to the content outline and changes nothing. Today the repair agent stores it as "guidance" for a
section's plan; with no plan, it is not offered that tool.

**A5. Sections the outline adds stay.** When the buyer's format has no section for some requirements, the structure step
adds one (Durham: 4, such as "Support services and ongoing training"). Placing requirements in a section is proposal-outline
work, so they stay, marked "added: the buyer's format does not name it".

### Part B: the planning fields the bid manager hands out and tracks

The owner's manager (second review, 2026-12-11): the outline's main purpose is project planning, reviewed in one table. So
each section gets five fields, all set by people and all code-only (no model call), kept when the outline is made again
(matched by section title):

**B1. Owner.** A name, set on the page or in the chat ("give section 8 to Morgan").

**B2. Pages.** Where the buyer gives a limit for one section, that is the ceiling. Where the buyer gives one limit for
several sections or the whole response, the user divides it, and code checks the total and says by how much it is over.
With no buyer limit, pages are optional and nothing is checked.

**B3. Draft due.** A date, on the page or in the chat ("section 6 draft due 30 May"). The table shows how many sections
have one; a date after the bid's due date is flagged.

**B4. Reviewer.** A name, on the page or in the chat ("make Jordan Lee reviewer of sections 3, 6, 10"). When it is the
section's owner, the page and chat warn; they do not refuse.

**B5. Status.** Not started, Writing, In review or Done, set on the page. The app never sets it.

Any field can be set on many sections at once (tick boxes and a bulk bar on the page, a list of sections in the chat),
with Undo for the last change.

Whole response and Packaging and sending get an owner too. The page shows all of it in one table (UI spec 3.1), and the
download has a CSV of it.

### What does not change

- How the structure is built from the buyer's format, how items are placed, the check and repair stage, its questions and
  answering them.
- Changing the outline in words: moving items, merging sections, withdrawing an instruction.
- Whole response, packaging and sending with the due date, left out, what to return, conflicts, the download's other
  sections.
- Our own notes stay out.

### Kept for later (owner's decision, 2026-12-11)

**Update 2026-12-16: the kept planning code was deleted with the owner's yes (DECISIONS 9.57); this paragraph and the "Kept, not called" lines below are history.** The section-planning code is not deleted: the plan prompt, its input and checks, planning a section and planning again,
the guidance part of instructions, and the page's brief pieces ("Must show", "What it is", risks). The outline stops
calling them. Each gets a one-line note: kept for the content-outline tool. This is an exception to "remove what a change
makes obsolete", by the owner's choice.

## 3. Questions for the owner

1. **Grouping by the buyer's headings:** a requirement shows under the heading of the buyer's document it came from. Is
   that useful to a proposal manager, or should requirements be one plain list in the buyer's order?
2. **Old outlines** (made with plans): show them as proposal outlines and ignore the stored plans (recommended), or keep
   showing the plans with a "made before" note?
3. **Instructions already stored as guidance** (for example "lead with the 12-month total"): when the outline is made
   again, mark them "not applied: this belongs to the content outline" and keep them for later (recommended), or drop them?
4. **Owner:** a free name (recommended for now), or picked from a team list the app does not have yet?
5. **Wording:** taking the guidance tool out of the repair prompt, and the plan out of the outline tool texts and chat rule
   22, changes prompt wording. Approving this spec counts as the yes for those lines only.
6. **Order:** Part A first, then Part B (recommended), or both together?

## 4. Not in this change

- The content outline itself: per section, by the writer, with key message, points, proof, graphics. It gets its own spec,
  reusing the kept code.
- Colour-team reviews, and reminders or notices when a date passes.
- Any model run. Checks run offline. One real run on one bid comes after, with a yes.

## 5. Done means

- Making an outline makes no plan call. The record's sections have no plan, subsections or advice.
- A section shows only the buyer's words, the criteria placed at it, the requirements by buyer heading, mentions and checked
  facts. An unscored form or attachment shows a checklist.
- A writing instruction in the chat changes nothing and says where it belongs.
- Owner, reviewer, pages, draft due and status can be set, one section or many, and stay when the outline is made again; pages over the buyer's limit are
  shown with the amount.
- Version-2 outlines still open (question 2).
- The kept planning code still passes its own tests.
- Offline tests updated for the run, answers, edits, making again, the record and the chat card; the page per the UI spec.
- `docs/outline-how-it-works.md` and `docs/DECISIONS.md` say the outline is the proposal outline only, and why.

## 6. Details (for the builder)

- **Run:** `outline/run.py` `make_outline` stops calling `plan_parts`. `part_record` stops writing `plan`, `plan_faults`,
  `guidance`. `resume.plan_changed` and the answer and edit paths no longer plan again. Kept, not called, with a note:
  `outline/planning.py`, `prompts/plan-system.md`, `plan_part`, `plan_parts`, `plan_view`, `plan_changed`.
- **Record:** version 3: parts lose `plan`, `plan_faults`, `guidance`; gain `owner`, `reviewer`, `budget`, `due`, `status`; the
  record gains an owner for the whole response and for packaging and sending. Each item already has
  `heading` (the buyer heading it came from). Versions 1 and 2 are read and shown as version 3 (question 2).
- **Live build (UI spec 3.5):** no run change. `watch.build` already streams the read counts, prescribed titles, parts,
  placed items and findings; the page draws them in the Plan table. With step 5 off, no `written` events are sent.
- **Checked facts:** computed when the outline is shown, as conflict links are (`outline/conflicts.py`), never stored.
- **Repair:** `set_guidance` off the repair tool list and out of `prompts/repair-system.md`. The guidance code in
  `instructions.py` and `edits.py` stays.
- **Planning fields:** code-only edits through `edit_outline` and a route for the page; kept by section title in
  `resume.py`, as instructions are.
- **Text:** `render.py` drops `_plan_lines` and per-section instructions; adds the five planning fields and buyer-heading groups; the CSV of the plan table.
- **Chat:** OUTLINE, GET_OUTLINE, EDIT_OUTLINE tool texts and chat rule 22 (question 5); `get_outline` for one section
  returns no plan.
- **Scorer:** `eval/outline_score.py` scores places; check it reads nothing from `plan`.
