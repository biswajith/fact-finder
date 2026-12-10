Archived 2026-12-10: built 2026-12-08; the current description is in DECISIONS 9.50, 10.11, 10.12, 14.15 to 14.18 and docs/WEB_UI.md.

# Chat on the Bids page, and an Overview the agent lays out: plan

> **Built 2026-12-08** (commits 3a4205c backend, 2312913 frontend; DECISIONS 9.50, 10.11, 10.12, 14.15 to 14.18). Where the build differs from this plan: the Bids-page chat is **read only in every case** (the "one bid may change facts" option was not taken); there is **no owner or scope** (no users); the briefing is **built by code** from stored data, and the "What matters today" bullets are **not built**; the card statuses are the narrow "usable" rule of 10.12, and the "Not found in what was read" lines, the must-know checklist and the closed stated field are **not built**; the chat's name for a bid is "narrative proposal". Wording of the new prompts awaits review.

First version, 2026-12-08, then built the same day (see the note above). The mock below is still the design reference.

**Clickable mock** (no server, no model): `web/mock`, run with the `intake-mock` launch config (port 5199). It shows the
assistant-first home page (`/`), the Bids list for 50 bids (`/bids`), the context chips ("narrative proposal" in the chat),
Durham's Overview laid out by the assistant (`/bids/durham/planned`), and a reworked Response outline
(`/bids/durham/outline`): a list of parts on the left and the selected part on the right, headlines with the full text one
click away, and a replay of live drafting that tells each fix as it happens. The outline's Must-show headlines are written by
hand in the mock (`web/mock/outline/headlines.ts`); in the app they would need a short `headline` per must-show point from
the outline's plan step, a prompt change that needs approval.

Two asks:

1. **A chat on the Bids page** where the reader puts one or more bids into the chat's context and asks about them. Inside
   a bid, the chat sets that bid as its context by itself, the way Claude Code takes the folder it was opened in.
2. **An Overview the agent drives**: which cards a bid shows, in what order, and new cards made by asking.

## What is there already

- The chat works on one bid only. It opens with "Assistant" in the header, which shows only inside a bid. The Bids page
  has no chat.
- The bid is the chat's context without the reader seeing it: every tool reads and changes that bid's facts, and every
  change lands on that bid's Changes page with Undo.
- The Overview shows the eight built-in cards, plus widgets the reader adds (from a description, from the library, or
  pinned from a chat answer). The reader moves and hides cards by hand.
- Two earlier proposals touch the second ask: the widgets design (first slice built, DECISIONS 14.12) and "sections chosen
  by the bid" (revised 2026-12-05, not built). Both said **the model does not rearrange the Overview on its own**
  (DECISIONS 10.1: the same shape for every RFP). Asking for an agent-driven Overview reverses that, so it needs a
  recorded decision (below).

---

## Part 1: the chat on the Bids page

### What the reader sees

- The Bids page gets the same "Assistant" button and the same docked chat as a bid.
- Above the message box sits a **context bar**: one chip per bid in the chat's context.
  - On the Bids page it starts empty. "+ Add bid" opens a picker; typing `@` in the message box offers bids by name. A
    chip has an ✕ to take it out.
  - Inside a bid, the chip for that bid is put there by itself and has no ✕: like the folder in Claude Code, it is where
    you are. Other bids can be added next to it (Part 1, step 3).
  - Each row of the Bids table also gets "Ask about this bid", which opens the chat with that chip set.
- When the context changes in the middle of a conversation, a line says so in the transcript ("Now about Durham and
  Caldera"), so an answer is never read against the wrong bid.

Example: on the Bids page, the reader adds Durham and asks "When are clarification questions due and who do I send them
to?". The answer is the same answer the chat inside Durham gives, with the same fact links; a link opens the fact in
Durham.

### How it answers, by how many bids are in context

| Bids in context | What answers | Can it change facts? |
| --- | --- | --- |
| **One** | Today's chat, unchanged: the same prompts, tools, plans and approvals, over that bid | Yes, exactly as inside the bid. The change shows on that bid's Changes page with Undo |
| **None** | A small "portfolio" answer over the list of bids: name, customer, due date, status, documents, facts, open conflicts, and a few standard values (proposal due, questions due, contract value) | No |
| **Two or more** | Each bid is looked up on its own with today's read-only lookups, then one answer is written from all of them, every cite naming its bid | No. It says "Open Durham to change this" with a link |

Why this shape:

- **One bid reuses the chat as it is.** Its prompts and tool wording are measured and pinned, and the Java port copies
  them. Nothing in them changes, so parity holds and nothing needs measuring again.
- **Several bids look up each bid separately** instead of giving every tool a "which bid" argument. Adding that argument
  would change every tool's wording, which is pinned and measured. The new parts are only the combining step and its prompt.
- **Changes stay one bid at a time.** A plan that changes two bids at once would need an Undo across bids, which the
  ledger does not have. With one bid in context, changing facts works as it does now.

### Where the conversation is kept

- Inside a bid, the conversation stays the bid's own chat, as today.
- On the Bids page, there is **one Bids-page conversation**, kept in the workspace beside the bids, with its own "Clear".
  Each message remembers which bids were in context. Only the earlier turns with the **same** context are sent to the
  model, so a question about Caldera never sees half a conversation about Durham.
- Simpler alternative I considered: with one bid in context, the Bids page just opens that bid's own chat. That is
  almost free, but switching bids on the Bids page would jump between conversations, and it does not extend to two bids.
  I'd take the separate conversation.

### Limits

- At most **5 bids** in context at once. Each added bid adds its own lookups, so a 5-bid question costs about 5 times a
  one-bid look-up plus one answer. The chat says this when the fifth bid is added.
- A bid still being read can't be added ("Durham is still being read").
- Deleting a bid takes it out of every context; old turns about it keep their text, and its links say the bid is gone.

### Build steps

1. **Context bar and the one-bid chat on the Bids page.** The chip inside a bid; "+ Add bid", `@` and "Ask about this
   bid" on the Bids page; the Bids-page conversation and its store; one bid in context runs today's chat. No new prompt.
2. **No bid in context.** One read-only tool listing the bids and their standard values, one short prompt. Questions
   like "What's due in the next two weeks?" or "Which bids still have open conflicts?".
3. **Two or more bids.** Per-bid lookups, then one combining answer with bid-named cites; changes refused with a link.
   Also inside a bid: add another bid next to the locked one ("compare with Caldera").

Each step gets scripted-model tests and Playwright specs. Steps 2 and 3 add prompts, so their wording comes to you for
approval first, and a small eval set (Durham + Caldera questions) runs once per side, only after you say yes.

---

## Part 2: an Overview the agent drives

"Agent driven" here means two things. Both keep the rule that already holds: **the model chooses and writes content; it
never draws UI and never skips the figure check.** Every card is still one of the shapes we own.

### A. The reader changes the Overview by asking

In the chat (inside a bid, or on the Bids page with one bid in context):

- "Add a card listing every insurance level we must hold" → the chat makes a widget the same way the Add widget dialog
  does (describe, pick the facts, write, check), and puts it on the Overview.
- "Hide Scoring", "Put the key dates first", "Show Clarifications again" → the chat moves or hides cards.
- "Add the 'Risks for the writer' card from the library" → added from the library.

These go through the plan like any other change: the chat says what it will do, waits for a yes where the setting asks
for one, and every move shows on the Changes page with Undo. Example: "Changed: Overview, Scoring hidden · Undo".

This is the cheap half. Widgets, the library and the layout already exist; the chat gets a few tools that call them.

### B. The agent lays out a new bid's Overview

When a bid's first reading finishes, one agent step plans its Overview from what the bid holds:

- **What was uploaded**: deal notes or a call transcript → "What the buyer told us" and "Competitors and next steps"; an
  addendum → "What changed"; a fill-in template → "Forms to complete" (as in the "sections chosen by the bid" proposal).
- **What was found**: a card with nothing usable on it is left off (a private RFP with no scoring facts gets no Scoring
  card).
- **Who reads it**: bid manager or bid writer, picked by the reader (a profile), not guessed. The order follows it.
- **Library widgets** that fit this bid ("this bid has 40 insurance facts") are added.

Each card the agent adds or leaves off gets one line under "Why these cards" ("Scoring left off: no scoring method in
what was read"). One button, "Show the standard Overview", puts back the eight cards in the usual order.

Rules the code enforces, whatever the agent says:

- **Go/no-go gates, Submission and Key dates are always shown.** Missing a gate costs the most.
- **A card is left off only when nothing on it is stated or unverified** (the 2026-12-05 rule), checked by code, not by
  the model's word.
- **Once the reader moves or hides a card by hand, the agent never rearranges that bid again.** It may only suggest
  ("New addendum read: add What changed?"), and the reader accepts or not. That keeps a layout from moving under
  someone who arranged it.
- The agent picks from built-in cards, library widgets and new widgets. It never invents a card that skips the figure
  check.

Why this stays safe for the Java port: what each built-in card **says** does not change. Only which cards show, and in
what order, changes, and the layout is kept apart from the bid's data (DECISIONS 14.11). So the parity replay of the
summaries still holds; the port gets the layout step as a new, separate decision.

### Build steps

1. **Overview from the chat** (A). Tools to add a widget, add from the library, hide, show and move cards; undoable.
2. **Card statuses and gaps**: step 1 of the "sections chosen by the bid" proposal: the closed stated / not stated per
   row, code checks, the "Not found in what was read" line (built: only the "usable" rule, DECISIONS 10.12; the rest deferred). B needs this to know "nothing usable" without trusting the model.
   Its row wording needs your approval.
3. **Profiles**: bid manager and bid writer orders.
4. **The agent lays out a new bid** (B), with "Why these cards", the always-shown three, and "Show the standard Overview".
5. **Suggestions after the reader has arranged**: new documents or facts can suggest a card; never a silent move.

---

## Decisions I need from you

Answered 2026-12-08: (1) yes, recorded as DECISIONS 10.11; (2) read only on the Bids page, always (14.15); (3) one separate conversation (14.15); (4) all of it built in one pass.

1. **Agent-driven Overview reverses DECISIONS 10.1** ("the same shape for every RFP") and the widget design's "the model
   does not rearrange the Overview". OK to record the reversal, limited to a new bid's first layout, with the three
   always-shown cards and "Show the standard Overview"?
2. **Bids-page chat changing facts**: allowed with exactly one bid in context (my pick), or read-only on the Bids page
   always?
3. **Bids-page conversation**: one separate conversation (my pick), or open the bid's own chat when one bid is chosen?
4. **Order**: my pick is Part 1 steps 1–2, then Part 2 A, then Part 1 step 3 and Part 2 B. A and Part 1 step 1 need no
   new prompt and give the most for the least. B waits on the card statuses, which are the largest and most uncertain piece.

## What I would not do yet

- Several bids changed by one plan (needs an Undo across bids).
- The agent re-laying out a bid the reader has arranged.
- A "which bid" argument on every chat tool (changes measured wording the port copies).
- Topic cards made up per bid (deferred in the earlier proposal for good reason: cards would change name from bid to bid).

---

## Details

- Chat today: `web/src/shell/BidFrame.tsx` (`PageChat`, `useChatOpen`), `web/src/shell/Header.tsx` (Assistant button
  only with `bidId`), `web/src/chat/ChatDock.tsx`, `ChatPanel.tsx`, `ChatStreamContext.tsx`; API `api/chat.py`
  (`/api/bids/{bid}/chat`); engine `chat/agent.py` (`Agent` over one `Ledger`), `chat/ctx.py`, `chat/sessions.py`
  (`ChatStore(bid)`).
- Part 1 step 1: a workspace chat store (`_chats/home.json` beside `_bids/`), each user message stores `context:
  [bid_ids]`; history filtered by equal context (`chat/history.py`). Route `POST /api/chat` with `context` in the body;
  one bid builds today's `Agent` over that bid's ledger and runs `turn.chat` unchanged, storing into the workspace store
  instead of the bid's. The prompt snapshot and `test_scripted_chat_turn_matches` must not change. Chat on the Bids page:
  a frame for `/` like `BidFrame` that docks `ChatDock` with a context prop; `ChatStreamProvider` keyed by conversation,
  not bid.
- Part 1 step 2: tool `list_bids` (bid summaries + `STANDARD_KEYS` values from each bid's keyed values), new prompt
  files under `chat/prompts/`.
- Part 1 step 3: per bid, `explore.py` lookups in read-only phase (`guards.check_phase`), then a new compose prompt;
  cite markers carry the bid (`[[source:bid/f_...]]`), so `blocks.py` and `CiteChip.tsx` learn the bid prefix.
- Part 2 A: chat tools over `api/widgets.py` services (`summaries/widgets.py`, `define.py`, `widget_service.py`) and
  `summaries/layout.py`; layout changes become ledger entries so the Changes page and Undo cover them (today the layout
  is saved outside the ledger, DECISIONS 14.11: decide whether a layout move is an undoable change or stays a view
  preference with its own undo).
- Part 2 B: a step after the bid steps (`bid/steps.py`), writing `overview.json` with a `planned_by: agent` marker and a
  `why` per card; the reader's first hand edit sets `arranged_by_reader`, after which only suggestions are made.
- Tests: scripted models only (`OPENAI_API_KEY=`); Playwright per `CLAUDE.md`; eval runs only with your OK, once per side.
