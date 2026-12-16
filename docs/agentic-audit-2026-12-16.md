# Going agentic: what code can move to skills (audit, 2026-12-16)

Question: if the chat becomes a global orchestrator that loads skills, how much code can go?
Read-only audit of `src/fact_extractor/` (about 48,000 lines). No model was called.

## The short answer

**Not much: about 3,600 lines (about 7%) are glue that skills could replace.** Most of the code is
the part that makes sure every item is checked and every run comes out the same. That part stays.

| Pile | Lines (approx.) | What it is |
| --- | --- | --- |
| Glue: can become skill text | ~3,600 | step order, routing, "look before you plan", progress messages, prompt assembly, card choice |
| Guarantee: stays code | ~38,000 | check-every-item loops, voting, settling, strict checks of model answers, undo log, storage, readers, the API, evals |
| Unsure | ~2,700 | mostly wording that the Java port needs frozen, and presentation for the web pages |
| Dead: delete anyway | ~380 | see below |

Where the glue is:
- **Chat, about 2,300 lines.** This is the turn's step machine, the plan and approve texts, "split the question", "follow a
  replaced fact", the fast path, prompt assembly, and the separate Bids-page chat.
- **Outline, matrix and write-ups, about 1,000 lines.** This is step order, the repair loop's stop rules, live-build
  messages, and which Overview cards to show.
- **Bid building, about 330 lines.** This is the cost preview, the type guess on upload, progress messages, and the
  company-rule card wording.
- **Document reading (extract), none.** The fixed extraction round is the product.

## The catch

Much of the chat glue exists because a measured failure happened. Moving it to a skill means proving the skill
does just as well first:
- **"Split the question" and "follow a replaced fact"** (DECISIONS 9.24–9.29): replaced-fact answers went from 0–2 of 5 to
  4–5 of 5.
- **The approval gate** (9.14–9.19): "anything short of a clear yes is a revise" and "only listed changes". This
  decides whether data changes without a yes, so the gate stays code. A skill can only describe it.
- **The outline repair stop rules and the structure check** (9.48): went from 4 of 4 failing to 6 of 6 passing.

## Company rules (the example we discussed)

- **Stays code (~290 lines):** picking statements, batches of 150, strict parsing, the join step, fixed IDs, the cache.
  DECISIONS 7.39 says one 400-statement call missed a real price term.
- **Can become a skill (~60 lines + the "when"):** when to offer "Check again", how to word the card, what to do next.
  The orchestrator calls one tool, "check company rules". It does not run the loop itself.

## Dead code (checked by hand)

**Both were deleted 2026-12-16 with the owner's yes.**

- `ledger/changed.py` (96 lines) and its test. Only the test uses it.
- The old outline planning step (~280 lines: `outline/planning.py`, the plan functions in `outline/run.py`,
  `resume.plan_changed`, `set_guidance`, `prompts/plan-system.md`). It has not been called since 2026-12-11, and
  `plan_changed` has no caller. It was kept on purpose "for the content-outline tool", so it needs your yes.

## Suggested order

1. ~~Delete the dead code~~ (done 2026-12-16).
2. **Pilot: company rules as a skill** around one tool. Low risk, and `eval policy` already scores it. Built 2026-12-16 (1894c5c). One run each of `evals/chat/company-rules-blind.yaml` on Durham: before 2/6, pilot 4/6. Open: refuse a plan that resolves a rule conflict when it is proposed; "change the rule" still sets the bid's value (pre-existing).
3. **Fold the Bids-page chat into the one orchestrator** (~230 lines), keeping the "one bid's facts never leak into
   another" rule in code.
4. **Move prompt wording and assembly into skill files** (~500 lines). `eval chat` already measures it.
5. **Last, and only with an eval each:** "split the question" / "follow replaced facts", and the outline step order.
   Keep the approval gate in code.

## What I would not touch

- Reading and labelling documents, voting, settling keys, the priority ladder, pair and rule checks.
- The undo log, strict tool argument checks, the API contract (`api/wire.py`, which is also the Java port's contract).
- Any measured prompt wording. Moving a file is fine; rewording needs your approval.
