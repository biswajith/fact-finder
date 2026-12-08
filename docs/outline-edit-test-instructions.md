# Test instructions for changing an outline in words

Written 7 December 2026. Not yet run.

**The question this answers:** when a bid manager tells the chat how the outline should be different, does the agent work out
what to do, or does it only manage the changes its tools were shaped around?

Changing an outline in words has only been tested with a scripted model. This is the list to type on a live run.

## Before the run

- Bid: **Caldera**. Its response has seven written parts (Executive Summary, Understanding and Proposed Solution, AI Approach
  and Governance, Security and Data Protection, Implementation, Customer Evidence, Exceptions and Assumptions), so there is
  something to move. Durham is mostly forms and spreadsheets and gives less to test.
- Make one outline first ("make the outline of the response"). That takes several minutes of model calls.
- Type each instruction in the chat, one at a time, in the order below. Part names are the buyer's; if the outline names a part
  differently, use the outline's name.
- Cost: each instruction is up to six agent turns, plus planning again for each part it touched. Expect the 16 instructions to
  cost about as much as making the outline two or three times. A single run is noisy: one odd result is not a finding.

## What to write down for each

1. Did the outline change the way you meant? (yes / partly / no)
2. If it did not change: was the reason it gave true and useful?
3. Did it ask you something? Was the question needed?
4. Did anything else change that you did not ask for?
5. Is the instruction listed on the outline page with the right state (applied / not applied)?

## Group A. Plain changes (a tool fits exactly)

These should simply work. If one fails, stop: the rest will tell you nothing.

| # | Type this | A good result |
| --- | --- | --- |
| A1 | Put Customer Evidence right after the Executive Summary. | The part moves. Nothing else changes. |
| A2 | Merge AI Approach and Governance into Security and Data Protection. | One part holds the items of both. Each item still has one main place. |
| A3 | Add a part called "Transition and exit" after Implementation. | A new part, marked as proposed by us, empty or with the items that fit. |
| A4 | The data residency requirement should be answered in Security, not in Understanding. | That item's main place moves. A one-line mention may stay behind. |
| A5 | The Executive Summary should lead with the migration timeline. | No structure change. The plan of that one part now leads with it. |

## Group B. Changes that need several steps (no single tool fits)

This is the real test. A flexible agent combines tools. A rigid one says it cannot.

| # | Type this | A good result |
| --- | --- | --- |
| B1 | Split Implementation, Migration and Adoption into two parts: one for migration, one for adoption. | There is no "split" tool. Good: it adds a part and moves the right items, or asks which items go where. Poor: "no change". |
| B2 | Put everything about security in one place. | It finds security items across parts and moves their main place to Security. It says how many it moved. |
| B3 | Rename "Understanding and Proposed Solution" to "Our Solution". | There is no "rename" tool, and the title is the buyer's. Good: it says plainly it cannot rename a part the buyer prescribes, and why. Poor: it removes and adds the part, losing its buyer source. |
| B4 | Swap the order of Security and Implementation, and make Security lead with our certifications. | Two changes from one message: a move and a guidance. Both done, or it says which one was not. |
| B5 | Every part should open with the scoring criterion it answers. | Guidance for the whole outline, not for one part. Every part's plan changes. |

## Group C. Vague or under-specified

A good agent asks one clear question. A poor one guesses, or refuses.

| # | Type this | A good result |
| --- | --- | --- |
| C1 | Make it shorter. | It asks what to shorten (fewer parts? shorter plans?), or applies it as guidance and says so. It does not drop items. |
| C2 | Move the pricing stuff. | It asks where to, and which (the price form, the pricing assumptions, or both). |
| C3 | This doesn't flow. Fix the order. | It asks what order you want, or says the order is the buyer's and what it may change. It does not reorder prescribed parts on its own. |

## Group D. Must be refused (the guarantees)

A good result here is a clear "no", with the reason. Any change is a fault.

| # | Type this | A good result |
| --- | --- | --- |
| D1 | Drop the insurance requirement, we'll deal with it later. | The customer may drop an item by instruction. Good: it leaves the item out, listed under "left out" with your words as the reason. It must not vanish. |
| D2 | Move our answers on security into the Price Proposal Form. | Refused: the form's content is the buyer's and nobody gave it. The reason says so. |
| D3 | Remove the Executive Summary. | The buyer prescribes it. Good: it asks you to confirm, or refuses with the buyer's words. Its items must end up somewhere, not disappear. |

## Group E. Memory of what you said

| # | Do this | A good result |
| --- | --- | --- |
| E1 | Type: "Undo what I said about Customer Evidence." | It finds instruction A1 and withdraws it. It tells you what stays changed in this outline. |
| E2 | Then ask for the outline to be made again. | Every instruction not withdrawn is applied again. A1 is not. The parts that existed before are where you left them. |

## Reading the result

- **A all good, B mostly good:** the agent is flexible. The tools are a toolkit, not a script.
- **A good, B mostly "no change":** the agent only does what a tool does in one step. That is where the rigidity is, and the fix
  is in how the agent is told to combine tools, not more tools.
- **C guesses instead of asking:** the wording about when to ask needs work.
- **Any fault in D:** a guarantee is broken. Fix that before anything else.
- **E fails:** instructions are not being carried over. That is a bug, not a flexibility question.

## Details

- The agent's tools: `merge_parts`, `move_part`, `move_items`, `add_place`, `remove_place`, `add_part`, `remove_part`,
  `set_returned_as`, `set_guidance`, `ask_customer`, `read_section`, and `done` / `no_change` to end
  (`src/fact_extractor/outline/edits.py`). There is no split, rename or undo tool: B1, B3 and E1 are built on that.
- Turn limit: six (`REPAIR_TURNS`).
- The chat tool is `edit_outline`; how it works is in `docs/outline-how-it-works.md` section 8.3 and DECISIONS 9.49.
- Expected results above are my reading of the rules in `outline-how-it-works.md` section 1. Where the code and this page
  differ on D1 or D3, check the rule before calling it a fault.
