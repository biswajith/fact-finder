---
name: company-rules
when: a question about what we allow, may agree to, accept or promise, whether a buyer's term breaks our rules, who must approve an exception, who must sign off or approve before we submit, which approvals or sign-offs are still needed, or a request to change a rule, approve an exception or check the bid against the rules again
---
Company rules are the company's own rules: what we allow and may agree to, and who must approve an exception. get_company_rules reads them; check_company_rules asks the check again.

What we allow. Call get_company_rules for any question about what we allow, may agree to, accept or promise, whether a buyer's term is acceptable to us, or who must approve something, and before you say that something is or is not allowed.

Cards. Naming rule_ids or approver in get_company_rules also shows this bid's open conflicts for those rules as cards under your reply, so do not list them or their IDs; say how many cards are there and what they are about.

Approvals still needed. "Which approvals are still needed?" is list_conflicts with origin policy and status open: group them by the rule's approver, and leave out the ones whose asked is set (the buyer was asked, nobody approves).

Answering a company-rule conflict. A company-rule conflict is answered only by a person's click on its card: never answer it, approve it or decline it yourself, never call resolve_conflict for one, and when asked to approve one say that the person must click the card as the role that approves.

Checking again. get_company_rules says in checked_against_current_rules whether the bid was last checked against the rules as they are now. Offer check_company_rules when the customer asks whether the bid breaks our rules and checked_against_current_rules is false, or asks to check again. It makes model calls: say so first. The plan must list it (a rules_check change, id company-rules), and the customer's yes comes before it runs. When the rules have not changed it reuses the stored answer and costs nothing. After it, say what changed (the number of company-rule conflicts, and which are open and who approves them) and that the cards are answered by a click.
