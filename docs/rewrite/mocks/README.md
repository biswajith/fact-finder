# UI mocks for approval (phase 6a)

Run them with `npm --prefix web run mock` (port 5199), or `npm --prefix web run mock -- --port 5181`.
Every route works; nothing persists, and nothing calls a server or a model. The screenshots are 1440 x 900 and come
from `docs/rewrite/mocks/screenshots.mjs`.

**The data is real.** `scripts/capture_mock_data.py` converts the golden Durham bid, builds it, runs the new API in a test
client and saves the responses to `web/mock/data/durham/*.json` (about 1.2 MB). The pages are typed with the generated
`api.gen.ts` types. The changes, the chat session and the chat plan card come from real calls to `PATCH /facts`, `DELETE`,
`PUT /values/{key}`, `POST /conflicts/.../resolve` and `POST /chat` (scripted model). The intake estimate comes from
`POST /plan` on a second bid (Transit Hub CCTV) made from the sample files in `web/mock/public/samples`.
Where the API gives nothing, the mock leaves the thing out (see "Would need API" at the end).

| Route | Mock |
|---|---|
| `/` | 1 bids list |
| `/bids/transit-hub-cctv` | 1 bid home before the first read |
| `/bids/durham` | 1 bid home after the read: opens on Overview |
| `/bids/transit-hub-cctv/intake` | 2 intake (five steps) |
| `/bids/durham/facts`, `?fact=f_...`, `&chat=1` | 3 facts and fact detail (layout B; layout A was dropped on approval) |
| `/bids/durham/overview` | 4 overview |
| `/bids/durham/values` | 5 values |
| `/bids/durham/conflicts` | 6 conflicts |
| `/bids/durham/changes`, `/bids/durham/dev?tab=report\|costs\|chat` | 7 changes, developer |

Code: one `tokens.css`, one CSS module per component, no `style=` attributes. The intake screens kept from the first intake
mock keep their old stylesheet, `intake.css` (their classes are global); their inline styles are gone. Spectrum's own layout
props (`width`, `marginTop`) are still used.

## Approved (2026-11-25)

The user approved the mocks with these answers to the open questions below. Phase 6b builds from them.

| # | Answer |
|---|---|
| 1 | Results pages of an unread bid stay in the nav, greyed out |
| 2 | "Documents" stays in the nav after the first read |
| 3 | Team members stay free text |
| 4 | The review step re-asks `POST /plan` when a setting changes (cheap, no model call) |
| 5 | **Layout B**: the fact opens in the main column, the chat docks on the right. Layout A is dropped |
| 6 | Moot (A dropped) |
| 7 | Chat resizes 340 to 960 px, with 320 px left for the page (DECISIONS 14.7) |
| 8 | Overview opens Key dates, Submission and Go/no-go; the other cards start folded |
| 9 | The All / Bid / After award filter stays on Overview too (it changes the tiles and links) |
| 10 | Values grouped by thing |
| 11 | The reason in "Set value" is optional |
| 12 | The server words what each conflict option changes and what each origin means (new API fields); the UI and the chat show the same words |
| 13 | Resolved conflicts: the status filter is enough |
| 14 | Developer stays a folded nav item |

Added on approval:
- **Short document labels.** Each document gets a short label ("RFP", "Addendum 1", "Call 24 Jul"), defaulted by the
  server from the file name and kind, editable at intake (`PATCH …/documents/{no}`). Conflict titles, option text,
  citations and Values use the label, not the full title.

---

## 1. Shell, bids list, bid home

![Bids list](01-bids-list.png)
![Bid home before the first read](01-bid-home-intake.png)

**What changed**
- One left nav inside a bid: Overview, Facts, Conflicts, Values, Changes. Developer is folded under a disclosure at the bottom
  (PLAN §5, "one shell"; the Developer fold is spec step 07, mock 1).
- One bid switcher in the header. The run picker is gone: single runs are bids (PLAN §4, "Single runs fold into bids").
- "Bids" for the list, "Documents" for the intake step and its nav item (spec step 07, mock 1).
- The bid home before the first read shows the intake steps; after it, `/bids/:bid` opens on the results (Overview).
  The results items are greyed in the nav until then.
- The old list had Stage, Owner and "updated 2 days ago". The API gives name, customer, due, documents, facts and modified, so
  those are the columns. Status is only "Documents" (no facts yet) or "Read".
- The old header had search, notifications, help and a user avatar. None has an API behind it, so they are gone (DECISIONS 14.2).

**Open choices**
1. Results items in the nav of an unread bid: greyed (shown) or hidden?
2. After the first read, should "Documents" stay in the nav (it does, for adding an addendum) or move to a bid menu?

---

## 2. Intake

![Documents step](02-intake-documents.png)
![Call speakers step](02-intake-speakers.png)
![Review and start](02-intake-review.png)

**What changed** (the five steps are kept; the cuts are DECISIONS 14.2 to 14.4)
- The review step shows the `POST /plan` estimate: model calls, dollars, and input (cached) and output tokens. The time
  estimate, the monthly budget meter and "Email me when it is done" are gone.
- "Issue order decides which document wins, not upload order" is on the reading-order card (14.4).
- The model's confidence bar is gone. A document shows "Suggested by the model" or "Suggested by the rules". "Why the model
  says so" and the "first lines" preview are gone. The inspector shows page 1 as an image for a PDF instead.
- "Accept N suggestions" and "Use all suggestions" show only when the suggestions came from the model (14.3). A proposal whose
  date or number was not found in the document says "check it".
- The running screen lost elapsed time and time left; the finished screen shows the number of facts and documents, not four numbers.
- The customer and the team are plain text fields: there is no directory of customers or people behind the API, and the bid
  has no owner.

**Open choices**
3. Team members are free text (name and role) now. Is that enough, or do you want a directory later?
4. The estimate is for the accuracy chosen. Should the review step re-ask `POST /plan` on every change of the accuracy (one
   request each), or only once on opening the step?

---

## 3. Facts and fact detail: two layouts (layout A was dropped on approval; the mock and its screenshots keep B)

**A: wide right panel, chat as a drawer over it.** Opening a fact narrows the list; opening the chat slides a drawer over the panel.
![A: list](03-facts-a-list.png)
![A: fact open](03-facts-a-detail.png)
![A: fact open and chat drawer](03-facts-a-detail-chat.png)

**B: the fact replaces the list in the main column, with a back link; the chat stays docked on the right.**
![B: fact open](03-facts-b-detail.png)
![B: list with the chat docked](03-facts-b-list-chat.png)

The mock showed both with a bar at the top of the page (`?v=a`, `?v=b`); the bar and layout A are gone. The open fact is in the URL (`?fact=`), and so are the
filters and the open chat.

**What changed**
- The fact detail and the chat no longer fight for the right edge (the spec's proposal). The chat keeps its plan card with
  numbered steps, "Yes, proceed" and "No, change the plan", and the assumed line.
- Level chips L1 to L4, internal citations marked, replaced facts dimmed with "Hide replaced" on by default (it is 0 in Durham),
  the 60-row limit with "Show 60 more", and two CSV exports (team, external) (DECISIONS 14.5, 14.10).
- Filters sit in one bar: search, View (All, Bid, After award), document, flag, category toggles.
- The detail shows what the API has: text, key and value, citations with the quote, the reading votes, "stated elsewhere"
  (relations), conflicts, and edit, delete and "Ask in chat".

**Open choices**
5. Layout A or B? A keeps the list visible while you read a fact; B gives the fact the whole width and is simpler on a small screen.
6. In A, the chat drawer hides the panel while open. Is that fine, or should the panel move left?
7. In the mock the chat is resizable only in the build (340 to 960 px, 320 px left for the page: DECISIONS 14.7); the mock has fixed widths.

---

## 4. Overview

![Overview](04-overview.png)

**What changed**
- Summary cards show a fixed set of rows (the rows each summary section has) and end in one "Show the facts" link into Facts,
  filtered by the categories of that card. That replaces the three expanders per card (PLAN §5, item 3).
- Key dates is a timeline. Dates with no day ("TBD") are counted under it, not drawn.
- Four tiles link to Conflicts and to Facts filtered by flag. "Out of date" shows on a card whose section is stale.
- All / Bid / After award is a filter (top right). It changes the tiles and the links, not the cards (see "Would need API").

**Open choices**
8. Rule 10 says the Overview opens only key dates, submission and go/no-go. The mock shows all seven cards; should the rest start collapsed?
9. Keep the view filter on the Overview, or only on Facts?

---

## 5. Values (new)

![Values](05-values.png)

One row per key: the current value with its status and the rule's reason in words, the source (document, level, the fact's text
as a link), the other stated values with why they lost (disagrees, placeholder), and a conflict badge that opens the conflict.
Rows are grouped by the first part of the key (the "thing"). "Set value" asks for a value and a reason (`PUT /values/{key}`).
Filters: search and "with other stated values / open conflict / needing review".

**Open choices**
10. Group by thing (shown) or a flat sortable table?
11. Should the reason in "Set value" be required? The API takes it as optional.

---

## 6. Conflicts inbox

![Conflicts, level origin](06-conflicts.png)
![Conflicts, value origin](06-conflicts-key.png)

One list for all eight origins (check, xref, relate, ladder, pair, key, consistency, raised), filterable by origin and status.
Each card gives the reason in words, the facts involved (links), and each option with a line saying what choosing it changes
("Sets ... to ...", "Marks the other fact as replaced", "Changes nothing. The conflict stays open as a question"), plus a box to
answer in your own words (the API's `text`). The Overview tile and the chat link here, and the Values badge opens one card (`?id=`).

**Open choices**
12. The "what it changes" lines and the one-line meaning of each origin are written in the UI from the change records. Keep them
    there, or have the server word them (it already words the Changes feed)?
13. Resolved conflicts show in the same list under the "Resolved" status. Is that enough, or do you want a separate tab?

---

## 7. Changes and Developer

![Changes](07-changes.png)
![Developer, run report](07-developer.png)

Changes is the activity feed with word diffs, the reason, a link to the fact, and Undo. Developer is one page with three tabs:
run report (per document: facts, readings, agreement, calls, time), costs (tokens per document and the summaries cost) and the
chat log (sessions and the events of one). The page is folded in the nav.

**Open choices**
14. Should the Developer fold be a nav disclosure (shown) or a link in a bid menu?

---

## Would need API

Cut from the mocks because the API gives nothing to show:
- The model's confidence per proposal, and the evidence it read ("why the model says so"); the first lines of a document.
- A time estimate, a monthly budget and "email me" for the intake review. Only calls, tokens and dollars exist.
- A bid owner, a stage (draft, reading, ready, submitted) and the "updated" text of the old list. Only `modified` and whether it has facts.
- A directory of customers and people to suggest in the bid details.
- Counts by flag (risk, mandatory, unclear) once the temporary `/overview` route goes. The fact list only has `by_category`.
- Summary sections per view. The summaries are written for all facts, so the Overview's All / Bid / After award changes the tiles
  and the links but not the card text.
- A resolved conflict and a chat-made change in the captured data: all 18 Durham conflicts are open and the changes were made in the UI.
  The mock shows the "Resolved" state and the "Undone" state from local clicks only. Durham also only has the check, ladder and key origins.
- Page images for Durham: its documents are text and the PDF is not in the fixture, so a fact shows no page. The intake PDF shows page 1.
- A cost in dollars after a read. Developer shows tokens (`/report`); dollars exist only in the `POST /plan` estimate.
- Wording from the server for what a conflict option changes and what each origin means (the UI words them now).
- Progress inside one step: `GET /jobs/{id}` gives a status per step, so the running screen shows finished steps over expected steps (DECISIONS 14.9) and no percentage per step.

An API oddity the UI hides: a citation of a document with no pages has `page_label` "0".
