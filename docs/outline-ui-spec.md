# Spec: the outline page and chat as a proposal outline

Written 2026-12-11, rewritten the same day after the owner's review of the mock. Status: **approved 2026-12-11 ("go ahead, build this"); every open question is taken at its recommended answer.**  **Built 2026-12-11:** 2a3565f (Part A), e9e1657 (Part B), ed28706 (Plan page), 696b6b3 (live build). Not yet run on a model. It goes with [outline-proposal-only-spec.md](outline-proposal-only-spec.md) (the "outline
spec"): Part A takes the section plan out, Part B adds the planning fields (owner, reviewer, pages, draft due, status). Mock:
[outline-ui-mock.html](outline-ui-mock.html).

**Second review (2026-12-11):** the owner's manager sees the outline's main purpose as **project planning**: the bid manager
must be able to review every detail in one table. So the default view is now **"Plan"**, one table holding every section
and every requirement, with owner, reviewer, pages, draft due and status (3.1). It replaces the "Sections" view of the
first draft. **Third review (same day):** reviewers and bulk actions added (3.1), and the page fills in live while the
agent builds the outline (3.5).

**Rule for the whole page and chat: nothing on it plans what to write.** Every line is the buyer's words, where the outline
placed something, or a fact code checked. If a line tells a writer what to say, how to organise or how to score, it does
not belong here.

## 1. Who uses the page, and for what

The **proposal manager**, before kickoff. They need five answers, in this order:

1. **Is anything blocking?** Open questions, conflicts, sections with no owner, items left out or not placed.
2. **What is the plan?** In one table, in the buyer's order: each section, what scores it, every requirement it must
   answer, its page limit, and who writes it, in how many pages, by when, and how far along it is.
3. **Where did every requirement go?** One section each, or the whole response, packaging and sending, left out.
4. **What does one section hold?** The buyer's words, what scores it, the requirements answered there, the mentions.
5. **Is it ready to hand out, and is it on track?** Every section has an owner and a draft due date, the pages fit, and
   the status shows what is still not started.

The **writer** opens one section to see what they must answer and what scores it. Planning what to write is the content
outline, later, elsewhere.

## 2. What stays from today's page

The list-and-detail layout, "Needs you", "Summary", "All items", the item drawer, the run screen, "Whole response",
"Packaging and sending", "Left out", "Your instructions", and the docked chat.

## 3. What changes

### 3.1 New default view: "Plan", the whole outline in one table

The bid manager reviews everything in one place: every section, and under it every requirement it must answer. This is
the proposal outline as a project plan, what the bid manager hands out at kickoff and tracks until the drafts are in.

**A section row** (shaded), in the buyer's order:

| ☐ | # | Section · requirement | Scored by | Req. | Page limit | Pages | Owner | Reviewer | Draft due | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ☐ | 1 | Executive Summary of the ERP offering | — | 3 | none | 2 | Priya Shah | Morgan Reid | 5 Jun | Not started |
| ☐ | 5 | An overview of the solution and components | C8, C10, C25, C31 | 65 | none | 14 | Priya Shah | Morgan Reid | 29 May | Writing |
| ☐ | 10 | Workforce Diversity Questionnaire · checklist | — | 5 | none | — | Sam Ortiz | no reviewer | — | Not started |

**Under it, one row per requirement**, stretched across the empty columns: its label, "pass/fail" when it is one, the
buyer's heading it came from (for example "buyer's 4.2 Project Objective"), and the buyer's words cut to two lines (the
label opens the full text in the drawer). Then one line of mentions: "Also mention in one line: R45 (answered in 1)".

After the sections, three group rows: Whole response (with an owner), Packaging and sending (with an owner), Left out
(each with its reason).

(Durham run; owners, pages, dates and status made up.)

- **Edited in the row:** owner, reviewer, pages, draft due and status. An empty owner shows "unassigned" and an empty
  reviewer "no reviewer", both in amber. A reviewer who is also the section's owner shows in amber ("reviews their own").
- **Status** is one of: Not started, Writing, In review, Done. It is set by people, never by the app.
- **At the top:** "11/17 owned · 7/17 have a reviewer · 1 reviews their own · 7/17 have a draft due date · 45 pages ·
  164 requirements, 3 pass/fail · Not started 13 · Writing 2 · In review 1 · Done 1 · bid due 2024-06-10".
- **Bulk actions:** a tick box on each section row and one in the header (every section shown). Quick picks: all, no owner,
  no reviewer, not started. With any ticked, a bar appears: "6 sections selected · Set [Owner ▾] to [Jordan Lee] · Apply
  to 6 · Clear selection". The field is any of owner, reviewer, pages, draft due, status; an empty name clears it. After
  Apply, one line says what changed, with **Undo** (the last bulk change only).
- **Tools:** filter by owner (or "No owner"), "Pass/fail only", "Find a requirement", "Expand all" and "Collapse all", and an
  arrow on each section (and group) to open or close it alone. The table starts collapsed: one row per section. While a search
  or "Pass/fail only" is on, every section with a match shows its matches whatever its fold state; clearing it brings the folds back.
- **Download CSV:** one line per requirement with its section's number, title, kind, scored by, page limit, pages, owner,
  reviewer, draft due and status, then the label, pass/fail, the buyer's words and heading. It opens in Excel for the kickoff pack.
- Under the table, one line on pages: the total, and against the buyer's limit when there is one ("sections 1–6 use 22 of
  20 pages, 2 too many", in red).
- A section's title opens the section view (3.2). A section the buyer's format does not name is marked "added".
- The page opens on "Plan" when nothing needs the user; otherwise on "Needs you".
- The table needs the width, so the chat starts folded on this view; the Chat button opens it.

### 3.2 A section

Top to bottom:

1. **Header:** number, title, kind, owner, reviewer, pages, draft due, status, page limit, what it is returned as.
2. **The buyer's words** for it.
3. **Scored by:** the criteria placed at it, in the buyer's words. With none: "No criterion scores this section on its own",
   with a link to the criteria that score the whole response.
4. **Requirements answered here:** the buyer's words, pass/fail conditions first, grouped under the buyer's heading each came
   from ("Buyer's 4.2 Project Objective"). A line above says these are where the buyer asked, not headings for the response.
5. **Also mentioned here:** each with the section where it is answered in full.
6. **Checked:** facts code finds: no criterion scores it, no page limit given, added by the outline, a template named but not
   uploaded, open conflicts on its requirements (with a link).
7. Previous / next section.

Not on the page any more: "What it is", "Must show", "What to say", subsections, risks, "nothing to write", plan faults,
"Your instructions for it".

### 3.3 A form or attachment no criterion scores: a checklist

Header, the buyer's words, **Fill in or attach** (its requirements as a checklist), mentions, checked facts. The boxes show
what must be done; they do not record progress.

### 3.4 Item drawer

The requirement's words, **where the buyer asks for it** (the heading), where it is answered in full, where it is mentioned.
For a criterion: the sections it scores. Conflicts, facts, the reason it sits there and "ask about it" as today. No "what to
say", no "answers the criterion".

### 3.5 While the agent builds the outline: the page fills in live

There is no separate run screen. When the outline is being made (from the chat or the page), the page opens on "Plan" and
fills in step by step. A strip above the table replaces the summary line: the four steps with the current one in bold, one
line on what is happening with a live count, and a progress bar. The chat shows the same four steps.

| Step | Strip says | The table | The rest of the page |
| --- | --- | --- | --- |
| 1. Reading what the buyer prescribes | "…the response format, page limits, forms to return, the scoring. 96 requirements and criteria found so far." | Empty: "Sections appear here as the agent finds them in the buyer's format." | No sections in the list yet. "Needs you": "after the check". |
| 2. Finding the buyer's sections | "7 of 17 so far. A section can get its owner, reviewer, pages and date as soon as it appears." | Section rows appear one by one in the buyer's order, the newest flashing. "Scored by" and "Req." show "…". | The left list grows with them. |
| 3. Placing every item | "101 of 226 placed. Counts and 'scored by' grow as items land." | Requirements land under their sections; counts show "3+" until a section is complete; "added" tags and the whole response, packaging and left-out rows appear. | Outside-the-sections counts grow. |
| 4. Checking and fixing | "Every requirement in exactly one place, every criterion placed… a fix shows as a move; a choice only you can make goes to 'Needs you'." | Complete. A fix moves a row to its new section. | — |
| Ready | (the summary line comes back) | Filters, tick boxes, bulk bar and CSV come back. | "Needs you" shows the open question. The chat posts its card. |

- The planning fields can be set from step 2 on. When the outline is made again, they stay on any section whose title is
  unchanged, so a re-run does not wipe the plan.
- Filters, bulk actions and the CSV are off until the check is done, because rows still move.
- There is no "writing the plan" step.
- These steps are the real pipeline's (gather, find the buyer's parts and structure, place, check and repair). The run
  already streams each one's result as build events (counts read, the buyer's prescribed titles, the sections, placed
  items, findings and their fixes); today's run screen draws them. This change draws the same events in the Plan table
  instead. No new events are needed; only the plan-writing event goes unused.

### 3.6 The chat

Docked beside the page, as today. It shows what is on screen ("On screen: section 5…"), so "this section" means the open
one. Every change to the outline still goes through it, and the page updates live.

1. **Making it:** progress lines for the four steps, then the card.
2. **The card:** "Proposal outline · 17 sections", a counts line (placed in sections, whole response, packaging and sending,
   left out, sections owned), one row per section with its requirement count and owner, the open questions with their
   buttons, "Open the plan".
3. **Owner, reviewer, pages and draft due in words, for one section or many:** "Give sections 11-13 to Morgan Reid",
   "Make Jordan Lee reviewer of sections 3, 6, 10", "Section 6 draft due 30 May". Set by code at once: no model call, no
   plan to approve. The reply says what changed and warns when someone now reviews their own section. "Undo" puts the
   last change back.
4. **"Who still has no owner?"**: the sections with none, as links, the sections with no reviewer, and who owns what.
5. **Content questions get a boundary, not coaching.** "What should our key message be for section 5?" gets one short
   answer: that's the content outline, made by the writer after kickoff; the proposal outline doesn't plan what to write.
   Then a link to open the section. No list of what to stress.
6. **Writing instructions are not taken.** "In pricing, lead with the 12-month total" gets the same boundary: it belongs to
   the content outline, and nothing changed.
7. **Unchanged:** moving items, merging sections, answering a question by its buttons or in words, withdrawing an
   instruction, the download.

### 3.7 Words

| Today | After |
| --- | --- |
| Response outline | Proposal outline |
| Part | Section |
| Writer's brief | (no name: it is the section) |
| Must show | (gone) |
| Risks | Checked (code's facts only) |
| Proposed (part) | Added |

"Part" becomes "Section" wherever the user reads it: nav, headings, chat card and replies, download. Code names may stay.

## 4. Questions for the owner

1. **Reviewer:** one per section (as in the mock), or several? And should "owner reviews their own" only warn (recommended)
   or be refused?
2. **Bulk Undo:** only the last bulk change (recommended), or a history?
3. **Rows:** every requirement shown under its section by default (recommended, it is "all the details in one go"), or
   folded to one row per section?
4. **Setting fields during the build:** allow owner, reviewer, pages and date as soon as a section appears (as in the
   mock), or only once the run is done? Recommended: allow it; they are kept by section title anyway.
5. **Owner, reviewer, pages, date from the chat without a plan or a yes** (recommended: no buyer fact changes, no model
   call), or through the usual plan?
6. **Requirements grouped by the buyer's heading** in the section view, or one plain list? (Also the outline spec's
   question 1.)

## 5. Done means

- The page opens on "Plan" when nothing needs the user: every section with criteria, count, limit, pages, owner, draft due
  and status, and every requirement under it; the filters, folding and CSV work.
- No line on the page or in the chat tells a writer what to say, how to organise, or how to score.
- An unscored form shows a checklist.
- Owner, reviewer, pages, draft due and status can be set on the page, one section or many at once with Undo (all but
  status also in the chat), stay after a reload and after the outline is made again; pages over the buyer's limit show
  red with the amount; self-review shows amber.
- While the outline is made, the page shows each step's result as it comes (sections, then placed items), and filters,
  bulk and CSV are off until the check ends.
- A content question or writing instruction in the chat gets the boundary and changes nothing.
- Playwright: `npm run build`; new specs for the Plan table (filters, folding, CSV), editing the five fields, bulk set and undo, the live build, a section, the form checklist and
  the chat boundary, with `--repeat-each=3`; the outline specs the change touches, once; and a break in the app that turns
  each new test red.

## 6. Details (for the builder)

- New view `{ t: 'plan' }` in `web/src/lib/outlinePageView.ts`; `web/src/outline/PlanTable.tsx` (one row model shared by the
  table and the CSV); a nav row in `Tree.tsx`; the default in `useView` (`OutlinePage.tsx`). The CSV is built in the browser
  from the same rows, or by `render.py` if the download should match it (builder's choice, one place only).
- `Brief.tsx`: stop rendering `MustShow`, "What it is", `SplitLine`, `Risks`, `Faults`, `Guidance`; add `ScoredBy`,
  requirements by buyer heading, `Checked`, `Checklist`. `Points.tsx` and the removed pieces stayed, unused, until they were deleted on 2026-12-16.
- `Tree.tsx`, `AllItems.tsx`: no subsection rows or columns.
- `RunParts.tsx`, `RunTrack.tsx`: no `writing` stage; the run screen is replaced by the Plan view during the run (3.5).
  The Plan table draws from the live state the run screen uses today (`liveFrom` in `web/src/lib/outlineLive.ts`, fed by
  the `read`, `prescribed`, `parts`, `items` and `finding` events in `outlineBuild.ts`). The `written` event and the
  `writing` part state go unused.
- Bulk: selection is page state only; Apply sends one request for many sections, and Undo sends the previous values back.
- `ItemRow.tsx`, `Drawer.tsx`: no `say`; add the buyer heading.
- `web/src/chat/OutlineBlock.tsx`: the card as in 3.6.
- Chat: owner, reviewer, pages and draft due as code-only `edit_outline` changes taking a list of sections (status stays
  on the page); the boundary for writing requests in the outline tool texts
  and chat rule 22 (outline spec question 5).
- Owner, reviewer, pages, draft due, status: one route (many sections per call) in `api/outlines.py`, one mutation in `web/src/api/outlineQueries.ts`.
- Version-2 records shown as version 3 in `web/src/lib/outlineLive.ts`.
