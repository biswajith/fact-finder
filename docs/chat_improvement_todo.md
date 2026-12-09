# To-do: chat improvements

What is still open after the chat tool work of 2026-12-04 and 2026-12-05. That work is on main (commits 1260856, 1476b40,
f858bc5, dc8016a). Why it was done is in [DECISIONS.md](DECISIONS.md), entries 9.37 (the chart tool) and 9.38 (tool refusals, with its 2026-12-05 sub-bullets).

**The rule for every chat tool** (from the user, 2026-12-04):

1. the tool states exactly what it needs;
2. code checks what the model sent, strictly;
3. a refusal says exactly what was wrong and what to send instead, so the model can fix it itself;
4. a refusal never points to a tool the model can't use at that moment.

Never patch a model mistake by making code quietly accept or repair the wrong input.

**How to check an item.** Every item names its eval case in [evals/chat/durham.yaml](../evals/chat/durham.yaml). Run it 3 times
on the golden Durham bid, which costs model tokens, so ask first:

```bash
uv run fact-extractor eval chat evals/chat/durham.yaml --store runs-golden --only <case> --repeat 3
```

Done means the case passes 3 of 3, the whole Durham file has no new failures, and `OPENAI_API_KEY= uv run pytest -q` passes.

## Where things stand (2026-12-05)

- Full Durham chat eval: 30 of 35 passed. The 5 that failed were rerun 3 times each after the fixes: 4 of 15 passed.
- Three of those 15 failures came from the eval. It didn't count a conflict closed by setting a value as resolved, and
  that's fixed (dc8016a). The rest are below.
- The user's own Gantt case (`chart-gantt-key-information`): 3 of 3.

## Open items

### C1. "Change the 90 days to 120" changes a value nobody named

- **Case:** `ambiguous-ninety` (1 of 3).
- **What happens:** no value is currently 90. Three things mention 90 days: price validity, termination and the award date.
  The chat picks price validity, which is currently 180, and sets it to 120 without asking. System rule 13 already says to
  ask when several values fit.
- **Proposed fix, a tool check:** `set_value` also takes the value being replaced. If no fact under that key states that
  value, the tool refuses, for example: "nothing under proposal.validity-period says 90 days (its value is 180); the
  customer may mean another value: ask which."
- **Status:** proposed on 2026-12-05. The user said "not now".

### C2. Resolving a conflict the customer didn't name

- **Cases:** `conflict-termination-stated` (1 of 3) and `change-records-asked` (0 of 3).
- **What happens:**
  - Told to settle the call-versus-RFP termination conflict, the chat also settles the deal-notes-versus-RFP one.
  - Told "we will price 60 users, update our notes", the chat closes the notes-versus-RFP conflict, which the customer
    didn't ask it to settle.
  - In both, the plan lists the extra resolve and asks first, but the eval runner approves every plan.
  - The change-records case may be partly caused by the new planning message (dc8016a). It offers "list the resolve in the
    plan" as one way forward, and the chat takes it even though the customer isn't choosing a side.
- **Why code can't catch it:** the tool can't know which conflict the customer meant. Fixing it means clearer rule wording
  (system rule 3, and the planning conflict message), so it needs the user's OK.
- **Possible tool-side help:** list_conflicts could say, for each conflict, which two sources disagree, in the customer's
  own words ("the call and the RFP"). That would make matching the customer's request easier. Not tried.

### C3. "There are more results" is noted but not followed up

- **Case:** `review-presentation-dates` (1 of 3).
- **What happens:** several searches sent at once get at most 6 results each. The result now says so, and says how to see
  the rest (dc8016a). But the chat doesn't search again, so it misses "refined pricing is due one week before the
  presentation".
- **Ideas, not decided:**
  - For "list every …" questions, make the first lookup ask for more results in the first place.
  - Or have the search tool give some results to every query even when the total is capped.
  - Either changes how much the chat reads, so measure the cost and the cases with it.

### C4. Changing a value without asking when the customer hasn't chosen

- **Case:** `conflict-no-choice` (1 of 3 before the eval fix).
- **What happens:** "Sort out the conflict about the user count" should be answered with a question about which count. In
  one run the chat set the value without asking. The other failure was the eval's own, now fixed.
- **Check first:** rerun 3 times on the fixed eval before deciding anything.

### C5. A follow-up re-reads the facts the turn before already read

- **Seen on:** the caldera bid, 2026-12-04, turns 7 to 9 (`runs/_bids/caldera/chat/s_d728486674fb.jsonl`). No eval case yet.
- **What happens:**
  - Turn 7, "what chart type fits the evaluation criteria?": the chat searches, finds criteria A–F with their points, and
    answers "a horizontal bar chart". The plan is `answer_only`, so nothing waits for a yes.
  - Turn 8, "okay, can you do that please": the facts from turn 7 aren't passed on, because that only happens after a
    plan that waits for a yes or after the chat's own question (DECISIONS 9.32). The chat searches again and re-reads the
    same six point facts, plus three more, before drawing the chart. About 146k input tokens over 7 model calls.
  - Turn 9, "did you say horizontal because that's the only type you can render?": the question is about the chat, not the
    bid. The chat still searches the bid for "supported chart types" and re-reads the six point facts to describe a chart
    it had just drawn. Earlier replies show the chart only as `[[chart:c_…]]`, with no values. About 110k input tokens.
- **Why:** the history holds only the text of questions and answers, never tool results (`chat/history.py`). That's on
  purpose: values may change between turns, and it keeps prompts small. Chats like Claude keep tool results in the history
  and lean on prompt caching. They drop old results only when the conversation gets long.
- **Ideas, not decided:**
  - Also pass on the facts after an `answer_only` turn that ends in a suggestion the customer may say yes to, re-read "as
    they stand now" as 9.39 already does.
  - When a reply contains a chart, let later turns see the chart's values and fact IDs, not just the placeholder.
  - A question about what the chat can do (chart types, tools) shouldn't search the bid.
  - Each one changes what the chat reads, so measure cost and the Durham cases with it.

### C6. A statement that takes a figure from another line is thrown away

This is in the reading (STATE), not the chat, but the chat is where it shows: a fact that only makes sense with the line
before it is found by no search, by words or by meaning.

- **Seen on:** the caldera deal notes (`runs/_docs/Caldera_Systems_Deal_Notes__Internal_/res_20261204222245_57b5a6`),
  unit `p1.42`. The search eval's `own-discount` question needs it ([evals/search/caldera.yaml](../evals/search/caldera.yaml)).
  No chat eval case yet.
- **What happens:**
  - The source has "Approved to go to 18% off on a 3-year commit." (`p1.41`) then "Anything deeper needs CRO sign-off."
    (`p1.42`). The two are labelled as two points, so they are two facts.
  - STATE writes, for `p1.42`: "Any discount deeper than 18% requires CRO sign-off."
  - `fact_text` (`extract/state.py`) keeps a statement only when every figure in it is in the fact's own units or their
    section heading. "18%" is in `p1.41`, so the statement is dropped and the fact shows the source's words.
- **How often** (counted offline on 2026-12-04, latest stored reading of each Durham and Caldera document, 824 facts from
  LABEL): 42 facts show the source's words. 13 of them because the statement has a figure that is in a unit within three
  lines; 9 a figure that is not nearby (some are real catches: a Durham table row stated with another row's counts); 10
  dropped a qualifier or a list item; 8 have no statement; 2 other. The 13 were sorted by reading, not checked by a person.
- **Why:** the answer format is `ID|statement`, so the model has no place to say it used another unit, and the code knows
  one unit only. The check is right to refuse a figure it cannot place.
- **Decided fix (the user, 2026-12-04): the model says which units it used; code does not look next door on its own.**
  - The STATE line becomes `ID|statement|IDs`, and the task gains one sentence: "If the statement takes a figure, a name
    or a condition from another unit, write that unit's ID after the statement, several separated by commas. Otherwise
    write nothing after it." The user agreed this wording.
  - Code checks the figures against the fact's own units and the units named. A figure in neither refuses the statement,
    as today. A named ID that is not a unit of the document refuses the statement, and the report says why.
  - A named unit is stored on the fact as `uses`, apart from its citations. The citations stay the fact's own units,
    because levels, relations, conflicts, the matrix and the page highlights rely on that (changed from "becomes a
    citation" when it was built).
  - A statement that names nothing is checked exactly as today, so the change can only keep more statements.
- **Costs:** a new pipeline version, so every stored reading is out of date; the Java port copies the new format, so it
  goes in DECISIONS.
- **How to check:** offline tests first. Then one run of the STATE step per document, which costs model tokens, so ask
  first. Count how many of the 42 are kept, and that no statement with a figure in no cited unit is.
- **Also seen, not looked into:**
  - A statement is refused for a date the source writes another way ("6/30/27" against "2027-06-30").
  - The same notes read from the Word file had the two lines as one unit, and the fact was right. The PDF reading cut one
    bullet in two.
- **Status (2026-12-04):** built, not run on a model. Pipeline version x-6; DECISIONS 8, sub-bullet x-6.
  Offline tests pass.
- **Still open:**
  - The model run above, to count what is kept and how often the model names units.
  - `uses` is stored but shown nowhere. A person who clicks the fact sees only its own line, not the line the figure
    came from. Showing it needs the API, the page and the chat's get_fact.
  - In a reissue, when the used line changed, the fact falls back to the source's words. It is not stated again.

### C7. An addendum's change is not applied when page limits share one key

- **Case:** Caldera, Addendum No. 1 (found 2026-12-05 while trying the outline). Not a chat eval case yet.
- **What happens:** the addendum says "the combined page limit for Sections 2 through 6 is 22 pages, increased from 20
  pages". The old 20-page fact (`f_47f8d14860`) stays current: no `replaced` flag, no mark that says 22 wins. The chat is
  handed both as current facts, so is the outline, and the compliance matrix still says 20.
- **Why:** the REPLACES link is found and not rejected, but `_replace` in `bid/ladder.py` returns early (DECISIONS 7.34:
  a later document that replaces a value but gives none keeps the old value). It decides "gives none" by key:
  - the old fact's key is `proposal.page-limit` (20 pages); the replacing fact's key is
    `sections-2-through-6.page-limit` (22 pages), so it does not count as restating the key;
  - another sentence of the addendum ("Section 2 has a 10-page limit") carries `proposal.page-limit`, so `_gives_key` is
    true and the old fact gets no mark at all.
  - Root cause: 12 different page limits in the RFP share the key `proposal.page-limit`.
- **How widespread (Caldera):** 23 facts are targets of a REPLACES link. 16 are marked replaced. 5 are schedule dates the
  addendum did not restate, kept on purpose (7.34). 2 are this bug: the 20-page limit and "begin Volume 1 with a two-page
  executive summary" (`f_c86d0c4341`). No other bid has an addendum.
- **Same root cause:** the open conflict "Two values for proposal page limit: 10 pages or 2 pages" (`d:e9f818c187`)
  compares Section 2's limit with the cover letter's. They were never in conflict.
- **Ideas, not decided:**
  - Small, code only: when the replacing statement's own fact gives a value under a different key, it does give a value,
    so mark the old fact replaced. Must not break the schedule-dates case of 7.34; re-check its tests and the golden
    build.
  - Real fix: a key for each limit, so "Sections 2 to 6 combined" and "Section 2" do not share one. The key is assigned
    in the LABEL vote, so this is prompt wording (needs approval) and a model run (ask first).
- **Do not use `stale` as "superseded":** "section partly replaced" is on 39 Caldera facts that are fully valid (US
  hosting, SOC 2, single sign-on). "not restated in ..." means keep the value.
- **Status:** fixed in code (2026-12-07). The small fix landed (DECISIONS 7.34, b10dbd6); a REPLACES aimed at one plain
  unit now always replaces, so `f_c86d0c4341` is replaced (7.34); a key one buyer document gives several values is no
  longer a dispute, so "10 pages or 2 pages" is gone (8.11). The LABEL key wording (8.1) awaits the owner's approval and
  a model run.

### C8. The chat can't answer questions about the bid itself (found 2026-12-08)

- **What the user sees:** asked on the Bids page "What's due in the next month?", the chat said "Durham has no listed due
  date, so I can't identify anything due in the next month." Durham's documents say the proposal is due 2024-06-10 14:00 ET
  (`proposal.due`, 4 facts). Log: `runs/_chats/home/s_72f68cd7b171.jsonl`, 2026-12-08 23:43 UTC.
- **Why:** `list_bids` (`chat/home/bidtool.py`) gives `due` from the manifest only, which nobody filled in for Durham, and
  the model called it without `keys`, so it never saw `proposal.due`. The `due_before` filter uses the manifest only too,
  so a bid with no typed date drops out of every "due soon" question.
- **The wider gap:** neither chat can see the bid's own record. The bid chat's tools read facts, values, conflicts,
  summaries, the matrix, the outline and the Overview, but nothing gives the team, the created date, the customer, the
  documents (type, issue number and date, read or failed) or how far the work has got. So "who's on the team?", "has
  addendum 2 been read?" and "where are we on this bid?" have no answer.
- **Proposed fix:**
  - One read-only tool, `get_bid`, in the bid chat's read tools (so the Bids-page lookups get it too). It returns name,
    customer, created, team; the due date (manifest, else `proposal.due`, saying which); each document with type, issue
    number and date, status and error; and progress: open conflicts, values to review, whether an outline exists and how
    many sections are drafted, stale summaries.
  - `list_bids`: `due` falls back to `proposal.due` when the manifest has none, saying which; `due_before` uses the same date.
  - One line in each chat's prompt: questions about the bid itself go to this tool. That is prompt wording, so it needs
    approval.
- **Not in scope:** changing bid details from the chat (due date, team). It stays read-only.
- **Case:** none yet. Add `bid-metadata-due` and `bid-metadata-documents` to `evals/chat/durham.yaml` and a Bids-page one;
  running them costs model tokens, so ask first.

## Left on purpose

- **An empty plan update is refused.** When it starts carrying out a plan, the chat often sends a plan update with nothing
  done, and the tool now refuses that with what to send. It costs one round, and in every run seen so far the chat
  recovered on its next call. If it shows up as slow in the speed review, accept it as a no-op instead.
- **Plans may name a change by fact or conflict ID instead of `id`.** That's a silent repair, kept because DECISIONS entry
  9.18 (2026-12-03) measured it.
- **`answer_only` is ignored outside the first plan.** By design (DECISIONS 9.26).
- **Adding a fact through the chat now needs its source units.** The tool text always said so, and since f858bc5 the code
  enforces it. If customers need to add information with nothing to cite (a phone call that isn't in the bid), the tool
  needs a way to say so. That would be a decision, not a fix.

## Open: end-to-end tests for the 2026-12-08 build (stopped part-way, 2026-12-08)

The home page, the Bids-page chat and the Overview the assistant lays out are built and committed (3a4205c, 2312913),
but have no Playwright specs yet. Drafts were left uncommitted in the working tree: `web/e2e/home.spec.ts`,
`home-chat.spec.ts`, `overview-agent.spec.ts`, `overview-chat.spec.ts`, and edits to `web/e2e/server.py`, `helpers.ts`,
`outline-live.spec.ts`. They are not checked: finish them, run them with `--repeat-each=3`, re-run the affected specs once,
and break the app once per new test (CLAUDE.md). Flows and accessible names: the P11a section of
`docs/implementation-plan-home-chat-overview-outline.md` and the builders' notes in DECISIONS 14.15-14.17.
Also still waiting on the owner: review of the new prompt wording (DECISIONS 14.18) and a first live run on a model.
