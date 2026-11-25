"""The category definitions, their precedence and the flag tests: the words every playbook shares.

DEFINITIONS, PRECEDENCE and FLAG_TESTS are read by the unit-label pipeline and by the golden-dataset
builder (golden.py), so goldset reads the categories and the flags the same way as the extractor.
Their bytes are part of the prompts, pinned by tests/foundation/prompt_snapshot.json.
"""

from __future__ import annotations

CORE_DEFINITIONS: dict[str, str] = {
    "B": "B = buyer information: the buying organization, department, every contact person with email and "
    "phone (including people to copy), addresses, the buyer's stated goals, and background the bid team "
    "uses to size and price the work: headcounts, volumes, claim counts, current systems or providers, "
    "history, and the solicitation name and number. Write one B fact per number or contact.",
    "C": "C = contract details: contract type, term and renewals, value or budget, payment terms, pricing "
    "format, insurance, bonds, liability, governing law, and required terms and conditions. Skip standard "
    "legal text that puts no specific duty, cost, limit, or risk on the bidder; keep every clause with an "
    "amount, a deadline, a required action, or a risk.",
    "G": "G = go/no-go gates: what the bidder must already be, have, or have done by the proposal deadline "
    "to be allowed to bid or to win at all. Examples: required certifications, licenses, minimum years in "
    "business, minimum revenue, past similar projects, registration with a portal, mandatory pre-bid meeting, "
    "local or diversity requirements. Rules about how the buyer runs the process (addenda, interpretations, "
    "copies kept) are not G facts. Neither is a duty that only the winner takes on.",
    "X": "X = disqualification criteria: the RFP states that the proposal or bidder will be, shall be, or "
    "may be rejected, disqualified, disregarded, not opened, not accepted, or not considered. Examples: "
    "late submission, missing insurance, wrong format, unsigned forms, contact outside the stated channel, "
    "failing prequalification or qualification checks, lacking resources. Write the cause and the "
    "consequence, for example \"Late proposals will not be opened\". A submission rule with no stated "
    "consequence is an S fact, not an X fact.",
    "D": "D = dates: every deadline and event. Examples: release date, question deadline, answer date, "
    "pre-bid meeting, proposal due date, demos, award date, contract start and end. Also every relative "
    "deadline, for example \"within 5 working days of receipt\" or \"within ten days of award\". Write each D "
    "fact as: event, then date or deadline, for example \"Proposals due: 2026-08-28 16:00\".",
    "S": "S = the submission package and its delivery: method (portal, email, mail, in person), address or "
    "URL, number of copies, file format, file size limits, naming rules, envelope labels, volume structure "
    "and section order, page limits, font and margin rules, and every form, certificate, or signature the "
    "package must hold. Write one S fact per required form, so the list works as a submission checklist. "
    "S is about the package; what a section or an answer must say is an R fact.",
    "E": "E = evaluation: how proposals are scored and the winner chosen. Examples: each criterion with its "
    "points or weight, what the evaluators look for under each criterion, pass/fail screening, price "
    "scoring method, best value or lowest price, interviews or presentations, shortlisting, and who "
    "evaluates. Write one E fact per criterion and include its points or weight.",
    "R": "R = requirement: something the bidder's product, service, staff, or proposal must do or include. "
    "Each \"shall\", \"must\", \"will provide\", or \"mandatory\" item is one requirement. Each row of a "
    "compliance or requirements table is one requirement. Each question or item the proposal must answer "
    "(\"describe\", \"provide\", \"indicate\") is one requirement. R is about content; how the proposal is "
    "packaged and delivered is an S fact.",
    "Q": "Q = contradiction: two parts of the RFP disagree.",
}

# When a statement fits more than one code, the first of these wins. golden.py uses the
# same order when one unit is accepted under two codes.
PRECEDENCE: tuple[str, ...] = ("X", "G", "D", "S", "E", "C", "R", "B")

# The tests for the flags the model decides. units.SYSTEM and the golden-dataset prompts
# (golden.py) are both built from these, so the reference reads the flags as the extractor does.
CORE_FLAG_TESTS: dict[str, str] = {
    "post-award": "post-award: only the winner is bound by it. Test: would a bidder who does not win ever have "
    "to do, hold, or respect this? If not, it is post-award. Whatever the proposal must contain, answer, or "
    "price, and whatever the bidder must be or have by the deadline, is not post-award, even when it is about "
    "work the winner will do later.",
    "risk": "risk: the term shifts cost, liability, or control onto the bidder in a way the bid team must price "
    "or decide to accept.",
    "unclear": "unclear: the bid team cannot act on it without asking the buyer, because the RFP is vague, "
    "incomplete, or out of date on the point.",
}

# The codes only the transcript and notes playbooks use; the others are CORE_DEFINITIONS.
EXTRA_DEFINITIONS: dict[str, str] = {
    "PRIORITY": "PRIORITY = buyer priority: what the buyer says matters most to them, what they want "
    "weighed heavily, and what they would trade away or give up.",
    "DECIDER": "DECIDER = who decides or influences: who makes, signs off, or sways the buying decision, "
    "and what role each person has in it.",
    "BUDGET": "BUDGET = money the buyer has or expects: a budget, a ceiling, a funding source, or a price "
    "the buyer expects or has been quoted.",
    "QUESTION": "QUESTION = an open question to settle: something the bid team does not yet know and must "
    "ask or find out before it can bid or answer.",
    "COMPETITOR": "COMPETITOR = competitor intelligence: who else is bidding or incumbent, and what is "
    "known about their offer, price, strengths, or standing with the buyer.",
    "ACTION": "ACTION = something our team must do: a task, follow-up, or commitment with or without an owner "
    "and a date.",
}

# Flag tests the RFP playbook does not use. The tests for the flags the RFP uses stay in CORE_FLAG_TESTS.
FLAG_TESTS: dict[str, str] = {
    **CORE_FLAG_TESTS,
    "tentative": "tentative: the source gives it as a guess, a hope, an estimate, or a possibility, not as "
    "settled. Test: would the speaker or writer stand behind it as fact? If not, it is tentative.",
    "precedence": "precedence: the unit says which document wins when documents disagree. Test: does it "
    "order documents against each other, rather than state a term itself?",
}


def definition(code: str) -> str:
    """The one-line definition of a category code, from the shared set or the new codes."""
    return CORE_DEFINITIONS.get(code) or EXTRA_DEFINITIONS[code]
