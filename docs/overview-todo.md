# To-do: the Overview

## O1. System widgets plus AI-suggested widgets, no prompt-driven static cards (asked 2026-12-08)

**Now:** built on the other machine as F6 to F8 in [fact-finder-changes-todo.md](fact-finder-changes-todo.md): the 8
sections become widgets written by the chat's own turn, streamed in. Follow that design; the rest of this item is the
earlier proposal, kept for its open questions.

**What the owner wants:** the Overview is made of two kinds of card only:

1. **System widgets**: drawn by code from what is stored (facts, keyed values, conflicts, documents, the outline). No
   model writes them, so they are always current and never "Not verified".
2. **AI-suggested widgets**: the assistant suggests cards that fit this bid (from the library, or new ones it defines);
   the reader adds or declines them. Their content is checked against the facts, as widgets are today (DECISIONS 14.12).

No card whose content is a fixed prompt run on every bid.

**What it is today:** the eight built-in cards (Buyer information, Submission instructions, Go/no-go gates, Scoring
criteria, Clarifications, Contract terms and risks, Requirements, Key dates) are summary sections. Each is written by a
fixed prompt (`summaries/prompts/sections.md`, `rows-system.md`, `dates-system.md`) after every read (DECISIONS 10.10), and
the first layout is planned on top of them (10.11). Widgets the reader adds, library widgets and planned cards sit beside
them. Only "what changed" is already code-built (the `changes` shape).

**Proposed shape (to agree before building):**

- System widgets, each from stored data:
  - Key dates: the dated keyed values (`proposal.due`, `questions.due`, ...) with their facts, as a list or timeline.
  - Gates: every current buyer fact of category G or X.
  - Submission: category S facts, and the outline's "Packaging and sending" block when there is one.
  - Open items: open conflicts, values to review, open outline questions.
  - Documents: what was read, issue numbers and dates, what failed.
  - What changed: as today.
- AI-suggested widgets: the planner's suggestions (10.11, "Once the reader arranges") become the only way the assistant
  adds content cards: Scoring, Contract risks, Buyer, Clarifications and Requirements become library widgets it suggests
  when the bid has the facts for them, not fixed cards.
- The layout rules stay: code decides what is kept, the reader arranges, nothing moves on its own after that.

**How an AI card is made: the chat's architecture** (the owner, 2026-12-09):

- A card is a **simple external prompt**: a short markdown file in words, such as "the scoring criteria with their
  weights and how each is judged". No card-specific pipeline, rows format or fixed sections.
- After the documents are read and injected (the contents page and the bid's state, as the chat gets them), the read
  moves to a **card generation phase**. Each card is one run of the chat's agent: the planner breaks the prompt down,
  the read tools look things up (`search`, `get_fact`, `get_values`, `list_conflicts`, ...), and the answer is built with
  the chat's checked output tools (`table`, `chart`, `calendar`, write-up), so every figure is checked against the facts
  it cites, as in the chat. The card is read only: write tools are refused, as in the Bids-page chat's lookups.
- The **UI streams it live**: the card shows the planner's steps and progress lines while it works, then its results as
  they arrive, using the chat's stream (`text`, `tool`, `progress`, `error`, `done`; docs/WEB_UI.md section 4) and the
  progress lines the outline already sends (`Ctx.progress`, DECISIONS 9.42). A failure shows on the card and keeps the
  last good result.
- The same path serves a card the reader adds in words, a suggested card, and a card asked for in the chat: one prompt
  file, one runner, one stream.
- What this removes: the summary sections' own pipeline and prompts (`summaries/prompts/sections.md`, `rows-system.md`,
  `dates-system.md`), and the widget write-up and table pipelines (DEFINE, REFINE and the per-widget prompts of 14.12)
  once the cards run on the chat's agent.
- Open: how many cards run at once after a read (cost and rate limits); whether a card is re-run when its facts change or
  only marked out of date; how a run is stored so it is not re-run on every open.

**Decisions this needs from the owner:**

- It reverses DECISIONS 10.10 (summaries written after every read) and 14.12 (built-in prompts are the Java port's parity
  reference). The Java port would copy the system widgets instead of the summary prompts.
- What happens to the chat tools that read the sections (`get_summary`, `facts_not_in_summary`, `generate_summary`) and
  to stored summaries on existing bids.
- Which current cards become system widgets and which become suggestions (the list above is a proposal).

**Gain:** no summary calls after every read (every section is written after each read today, 10.10), no stale or "Not verified"
built-in cards (Ayar T9), and cards that only show what the bid has.

**Case:** none yet. Offline: a test per system widget against the Durham fixture. A model run for the suggestions, so ask
first.
