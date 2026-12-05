# To-do: chat improvements

What is still open after the chat tool work of 2026-12-04 and 2026-12-05. That work is on main (commits 1260856, 1476b40,
f858bc5, dc8016a). Why it was done is in [DECISIONS.md](DECISIONS.md), entry 1.19 and its 2026-12-05 sub-bullets.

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
    plan that waits for a yes or after the chat's own question (DECISIONS 9.39). The chat searches again and re-reads the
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

## Left on purpose

- **An empty plan update is refused.** When it starts carrying out a plan, the chat often sends a plan update with nothing
  done, and the tool now refuses that with what to send. It costs one round, and in every run seen so far the chat
  recovered on its next call. If it shows up as slow in the speed review, accept it as a no-op instead.
- **Plans may name a change by fact or conflict ID instead of `id`.** That's a silent repair, kept because DECISIONS entry
  22 (2026-12-03) measured it.
- **`answer_only` is ignored outside the first plan.** By design (DECISIONS 9.33).
- **Adding a fact through the chat now needs its source units.** The tool text always said so, and since f858bc5 the code
  enforces it. If customers need to add information with nothing to cite (a phone call that isn't in the bid), the tool
  needs a way to say so. That would be a decision, not a fix.
