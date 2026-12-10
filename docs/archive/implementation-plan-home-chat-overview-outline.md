Archived 2026-12-10: built 2026-12-08; the current description is in DECISIONS 9.50, 10.11, 10.12, 14.15 to 14.18 and docs/WEB_UI.md.

# Implementation plan: home and Bids list, the Bids-page chat, the Overview the assistant lays out, the outline page

> **Built 2026-12-08**: commits 3a4205c (backend: P1, P2, P3, P5, P6) and 2312913 (frontend: P4, P7, P8, P9, P10); P11 (integration specs, docs) followed. See DECISIONS 9.50, 10.11, 10.12, 14.15 to 14.18. Done differently: no "What matters today" bullets and no "Not found in what was read" lines (not built); the briefing is built by code; the Bids-page chat is read only in every case; no owner, "Mine" or scope. Prompt wording is wired in and awaits review.

2026-12-08. Builds what `docs/archive/home-chat-and-agent-overview-plan.md` proposes and the mock in `web/mock` shows. Merged
from three planning passes over the code.

## Decided by the user (2026-12-08)

- Build all of it now, new prompts included; their wording is reviewed afterwards (all new prompt files are listed at the
  end). This sets aside, for this work, the rule that prompt wording is approved before it is wired in, and the Java-port
  freeze; both are recorded in DECISIONS.
- The Bids-page chat is **read only** in every case, and keeps **its own conversation**.
- No test or check calls a model (`OPENAI_API_KEY=` empty). Evals run only after the user says so.

## What does not change

- The bid's own chat: `turn.py`, `rounds.py`, `explore.py`, `prompt.py`, `planprompts.py`, `system.md`, the plan prompts.
  The one exception is the two new Overview tools (below), which add two entries to the tool list.
- Built-in Overview cards: their prompts, rows and `summaries.json`. A bid with no assistant layout reads, stores and
  shows exactly as before (its chat can now change its Overview).
- No fake data: there are no users, so no owner, "Mine" or "Shared with me" on the Bids list.

## The parts

### 1. Home and Bids list (frontend, small server additions)
- `/` is the home: greeting, the chat composer, **Since your last visit** (built by code from stored data: documents read,
  dates an addendum moved, new open conflicts, due soon, still being read; `GET /api/briefing?since=`), and **Needs you**
  (at most 6 bids: pinned, then due within 30 days, then recently changed).
- `/bids` is the full list: search, status and due filters, saved views, sort, grouping by due window, pin star,
  multi-select "Ask about these".
- Header tabs outside a bid: Home · Bids (count) · Widget library.
- Server: `BidSummary` gains `open_conflicts`, `state` (`documents|reading|ready`), `reading` (done/of), `status_line`
  (code-built), `pinned` (stored in the bid manifest, set with the existing PATCH).

### 2. The Bids-page chat (read only, own conversation)
- Kept in `_chats/home/` beside `_bids/`; each message stores the bids in context; only turns with the same context are
  sent to the model.
- 0 bids: a small loop with one read-only tool, `list_bids` (bid-level data and standard keyed values), then an answer.
- 1–5 bids: for each bid, today's EXPLORE lookups (writes are refused there by construction), then one combining
  answer; cites name their bid (`[[source:durham/f_…]]`); a change request is answered with `[[open:durham]]`.
- New package `chat/home/`; none of the bid chat's modules or prompts are edited. New prompts: `home-system.md`,
  `home-portfolio.md`, `home-tools.md`, `home-combine.md`, `home-bid-note.md`.
- API: `POST/GET/DELETE /api/chat`; 400 for an empty message or more than 5 bids, 404 unknown bid, 409 still being read.
- UI: the docked assistant on non-bid pages, the context bar with chips, "+ Add narrative proposal", `@` picker, cites
  that open a fact in its bid; inside a bid a locked chip (display only).

### 3. The Overview the assistant lays out
- After a **new** bid's first read (no document had a result when the job started), inside the existing summaries step:
  keep or leave off each built-in card by a code-decided status (a row is usable when it cites facts; a card is left off
  only when it was written and nothing on it cites a fact); Gates, Submission and Key dates always kept; add cards by
  document type (what the buyer told us, competitors and next steps, what changed, forms to complete); one small model
  call may pick up to 3 library widgets (ids only, re-checked by code); order by role (bid manager default); write
  `overview.json` and a sidecar `overview-plan.json` (role, arranged, standard, why lines, left off, declined).
- "Why" lines are code templates, never model text. Suggestions are derived on read, never stored.
- Once the reader moves or hides a card by hand, the planner only suggests.
- The chat changes the Overview with two new tools, `get_overview` and `change_overview` (add a widget from a
  description, add from the library, hide, show, move); each change is a ledger entry `overview`, shown on the Changes
  page with Undo (the inverse applied to the current layout; a move that no longer applies is refused with 409).
- UI: arrangement bar (laid out by the assistant, Read as, Why these cards, Show the standard Overview, arranged banner,
  suggestions), badges, the always-shown lock on planned bids, the overview row on the Changes page.
- New prompts: `summaries/prompts/planned-cards.md`, `overview-pick.md`; two entries in `chat/prompts/tools.md`.

### 4. The outline page and live drafting
- Two panes: the outline's nav on the left (Needs you, Summary, Your instructions, the parts numbered, forms, attachments,
  whole response, packaging and sending, left out), the selected view on the right; item drawer; All items table.
- Must-show **headlines**: the outline's plan step writes a short `headline` per must-show point (prompt change in
  `outline/prompts/plan-system.md` and its parsing); the page falls back to the first clause when there is none.
- One-line items, full text on click; nothing the old page shows is dropped.
- Live drafting folds the build events into the same nav and content: parts waiting → placing → writing → ready, a
  "Drafting now" view, each finding narrated (what was wrong, what was done, fixed or asked), and after the run "What I
  fixed / What I left for you" and a note on each changed part. The finding event gains the parts it names; the page
  data gains the stored repair record, so the notes show without a run.

## Work packages and order

Packages in one wave touch disjoint files and run in parallel. Each is built by a Sonnet subagent; the main session
reviews each diff, runs the checks and commits.

| Wave | Package | Owns |
| --- | --- | --- |
| 1 | **P1 Server contracts** | `api/wire.py` (all new wire models: BidSummary fields, outline `headline` and `repair`, home chat in/out views, widget `planned` + changes shape fields), `api/bids.py`, new `api/briefing.py`, `api/outlines.py`, `outline/building.py` (finding parts), outline plan headline (`outline/prompts/plan-system.md`, the plan parsing and its view), `bid/manifest.py` (pinned), regenerated `web/src/api/api.gen.ts` + `types.ts`, their tests |
| 1 | **P2 Home chat core** | `store/layout.py` (`_chats/home`, `BidPaths.overview_plan`), new `chat/home/*`, `chat/prompts/home-*.md`, tests |
| 1 | **P3 Overview core** | `summaries/widgets.py`, `widget_service.py`, new `summaries/{status,profiles,arrange_ops,arrangement,planner}.py`, `summaries/prompts/{planned-cards,overview-pick}.md`, tests (uses `BidPaths.overview_plan` from P2 by that name) |
| 1 | **P4 Outline page** | `web/src/outline/*` except live drafting files, `web/src/lib/outlinePageView.ts` + test, `web/e2e/outline-page.spec.ts`, `outline.spec.ts` |
| 2 | **P5 Ledger op + Overview chat tools** | `ledger/entries.py`, `ledger/service.py`, `api/changes.py`, new `chat/tools_overview.py`, `chat/{args,tools,tooltext,ctx,agent,turn}.py`, `chat/prompts/tools.md`, `api/chat.py`, golden and snapshot updates, tests |
| 2 | **P6 API wiring** | new `api/home_chat.py`, `api/arrangement.py`, `api/wire_overview.py`, `api/app.py`, `api/jobs.py` (planner hook), `api/summaries.py`, tests |
| 2 | **P7 Home chat UI** | new `web/src/homechat/*`, `web/src/api/homeChatQueries.ts`, `lib/homeBlocks.ts`, `lib/homeChatView.ts` + tests, `chat/ChatDock.tsx`, `chat/ChatPanel.tsx`, `shell/BidFrame.tsx`, new `shell/useChatOpen.ts` |
| 2 | **P8 Live drafting** | `web/src/outline/{DraftingView,useLiveOutline}`, delete `OutlineLive.*`, `lib/outlineBuild.ts`, `lib/outlineProgress.ts` + tests, new `web/e2e/outline-live.spec.ts` |
| 3 | **P9 Home, list, shell** | `App.tsx`, `tokens.css`, `shell/{Header,PlainFrame}.tsx`, `Shell.module.css`, new `web/src/home/*`, `pages/BidsPage.tsx` + css, `lib/bidsView.ts` + test, `api/queries.ts` |
| 3 | **P10 Overview UI + Changes** | `web/src/overview/*`, new `api/arrangementQueries.ts`, `lib/arrangementView.ts` + test, `lib/overviewLayout.ts`, `changes/ChangeBody.tsx`, `lib/changesView.ts`, `chat/ReportBlock.tsx` |
| 4 | **P11 Integration** | `web/e2e/server.py`, `helpers.ts`, new specs (`home`, `home-chat`, `overview-agent`, `overview-chat`), docs (`CHAT.md`, `WEB_UI.md`, `DECISIONS.md`) |

## Checks (done means)

- `OPENAI_API_KEY= uv run pytest -q`, `uv run mypy`, `npm --prefix web run typecheck`, `npm --prefix web run lint`,
  `npm --prefix web test`, `npm --prefix web run build`.
- Playwright per `CLAUDE.md`: new specs with `--repeat-each=3`, the affected existing specs once, and a break in the app
  that turns each new test red.
- The bid chat's scripted-turn golden and prompt snapshot change only by the two Overview tools and the new prompt files.

## New prompt wording to review

`chat/prompts/home-system.md`, `home-portfolio.md`, `home-tools.md`, `home-combine.md`, `home-bid-note.md`;
`chat/prompts/tools.md` entries `get_overview`, `change_overview`; `summaries/prompts/planned-cards.md`,
`overview-pick.md`; the headline instruction in `outline/prompts/plan-system.md`.
