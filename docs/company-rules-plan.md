# Company rules: plan (2026-12-13)

**Status:** steps 1-5 built and pushed on 2026-12-13 (DECISIONS 7.39, 9.59, 14.20). Not yet run on a model; what is left
is in docs/todo.md, R1.

A bid team works within its company's own rules: "prices are valid for 90 days; longer needs the VP of Sales". The app
checks the buyer's terms and our own plans against those rules and raises a card for each one broken, naming who must
approve.

Example: the RFP says "proposals shall remain valid for 120 days". The Conflicts page shows a card: *Company rule
broken: prices valid 90 days (RFP asks 120). Needs approval: VP of Sales.*

## What is decided

- **One rules list for the company, shared by every bid.** Each rule: its words, an approver, on/off. The approver is its own field, not read from the words: a role picked from the roles already used or added new, or "no exceptions" (owner, 2026-12-13).
  Written in plain words; no numbers for code to compare (a later step, only if the check proves unreliable).
- **One model call per bid** (POLICY), after the documents are read, beside the existing RULES call (DECISIONS 7.32),
  and built the same way: closed answer, stored with the rules and facts it was asked about, asked again only when they
  or the wording change; no key, nothing asked.
- **What it reads:** the company rules; the buyer's current facts that set terms (contract details, gates,
  disqualifiers, requirements, submission; levels 1 and 2, not examples); and our plans (levels 3 and 4), since deal
  notes can promise a discount or terms the rules forbid.
- **A broken rule is a conflict with its own origin, "company rule"**, ID fixed by the fact and the rule, so a choice
  stays attached. Choices: "Approved by <approver>" (records who and when, changes no fact), "Declined by <approver>:
  follow our rule", "Ask the buyer", "It does not break the rule". The card shows the buyer's (or our) words and the
  rule's words.
- **An approver can approve from the chat** (owner, 2026-12-13). The app has no users or sign-in (DECISIONS 14.17), so
  the assistant panel gets an "Acting as" role picker (the roles the rules use). With a role chosen, the Bids-page chat
  opens with "You have N exceptions to approve": one small card per open company-rule card for that role, across all
  bids, with Approve (and an optional note), Decline, Ask the buyer, and Open card. A click is the answer, the same
  write as choosing it on the Conflicts page, recorded "via assistant, acting as <role>". The chat never approves from
  typed words alone, and with no role chosen it asks for one first.
  - Known limit, said on the panel: anyone can pick any role. Real sign-in would make an approval provable; not in
    this plan.
- **The chat can read the rules, never add, edit or delete them** (owner, 2026-12-13): rules change only on the Company
  rules page, by a person. "Can we agree to net 60?" is answered with the rule and its approver; "add a rule ..." is
  declined with a pointer to the page. The chat is the right-side assistant panel on every page, as elsewhere.
- **Out of scope for now:** writing rules ("British English", "case studies under 2 years"), per-bid exceptions beyond
  the approval choice, an Overview "approvals needed" card.

## Lined up with the conflict card (2026-12-13)

Other sessions settled how every conflict is answered (DECISIONS 7.38, 14.19, 9.54). The company rule reuses that
instead of a card of its own:

- **One card, `ConflictAsk`,** as on the Conflicts page and in the chat (the Overview's "Needs your answer" strip only counts and links to the Conflicts page).
  The company rule adds only a row "Our company rule" (its words, an edit link) and the approver line.
- **The question** is written by code from the origin, like the others.
- **"It does not break the rule" is the existing "Not a real conflict"** answer, not a new option.
- **"Ask the buyer"** keeps the card open and goes into the buyer-questions export, as for every document conflict.
- **Approved and Declined clash**; a company-rule answer never starts an agent run (it changes no fact).
- **Approving from the chat (step 4)** shows the same `ConflictAsk` cards, picked by the "Acting as" role.

## Build steps (one builder at a time, each committed before the next)

1. **Rules store, API and page.** `runs/_company/rules.json`; a "Company rules" page beside Bids: list, add, edit,
   switch off, delete. Each rule keeps a stable ID so a conflict's choice survives an edit of other rules. Tests offline.
2. **The POLICY check.** `bid/policy.py` and `bid/prompts/policy-system.md`, modelled on `bid/breaches.py`; stored
   `answers/policy.json`; run from `bid/process.py`. Prompt holds no words from any test RFP. Tests offline with a stub client.
3. **The conflict and its card.** Origin `policy` in the domain, `bid/conflicts.py` and the build; the web origin label
   and the card's rule row; "Approved by" records who and when. When the rules changed since a bid was checked, its
   Conflicts page says so with a "Check again" button (no silent model calls across every bid). e2e spec per CLAUDE.md.
4. **Chat reads the rules: `get_company_rules`**, in both the bid chat (`chat/tools.py`) and the Bids-page chat
   (`chat/home/`). Read only; no tool writes rules. Label: "Read the company rules".
   - Arguments, all optional: `rule_ids` (list), `approver` (a role), `include_off` (default false). None: every rule
     that is on.
   - Returns each rule: ID, name, words, approver or "no exceptions", on/off. In a bid's chat, also this bid's
     company-rule cards for that rule (open, approved by whom and when, asked the buyer). In the Bids-page chat, the
     bids with an open card for that rule.
   - Strict: an unknown rule ID or an approver no rule uses is an error naming the IDs or roles that exist; no silent
     empty answer. The description says when to call it: any question about what we allow, may agree to, or who must
     approve.
   - No search by words in the tool: the whole list is short (tens of rules), so the model reads it all and picks.
   - `list_conflicts` gains the "company rule" origin, so "which approvals are still needed?" is one call.
   - Approving from the chat is the cards above, written by code from the role and the open conflicts, not a model
     tool: the model can show the list, but only the user's click answers a card (as the ask cards already work).
5. **Docs.** DECISIONS (new entries in §7 and §9), README module table, `docs/todo.md`.

## How we test it (model runs: ask first, say the cost)

- The rules list for the test is written from common practice **before** looking at what the test bids say, so the
  check is not tuned to them: about 10 rules (validity, payment terms, liability cap, discounts, insurance limits,
  governing law, IP, travel, subcontracting, bid size sign-off).
- One run on Durham, one on another bid not used while writing the prompt. Count by hand: broken rules found, missed,
  and false alarms. Single runs are noisy; say so.
- Estimated cost: one medium-effort call per bid, a few cents each.

## Open, for the owner

- The Java port: this adds one call and one conflict origin the port must copy (recorded answers for parity).
