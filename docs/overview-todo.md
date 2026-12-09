# To-do: the Overview

## O1. System widgets plus AI-suggested widgets, no prompt-driven static cards (asked 2026-12-08)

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
