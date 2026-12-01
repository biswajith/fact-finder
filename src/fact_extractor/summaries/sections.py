"""The summary sections: which facts each is written from and the rows it always has.

Every section has fixed rows, always the same and in the same order, so the screen has the same shape for every RFP. A fact
joins a section by its category, by its second category (`also`) or, for clarifications, by the `unclear` flag. A deleted fact
and a replaced one never do. Key dates has no fixed rows: the model writes one row per event.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ..domain.records import Rec, strs, text


@dataclass(frozen=True)
class Section:
    key: str
    title: str
    codes: tuple[str, ...]  # the facts the summary is written from, by their category or second category
    about: str
    rows: tuple[tuple[str, str], ...]  # (row name, what goes in it)
    unclear_too: bool = False  # also give it the facts flagged unclear, whatever their code


BRIEF_SECTIONS = (
    Section("buyer", "Buyer information", ("B", "PRIORITY", "BUDGET"), "the buyer of an RFP", (
        ("Buyer", "the organization and department buying."),
        ("Solicitation", "its name and number."),
        ("What they are buying", "the product or service, in one sentence."),
        ("Why", "the buyer's stated goals or reasons."),
        ("Scale", "the numbers that size the work (people, users, sites, volumes, budget)."),
        ("Current situation", "what the buyer uses or does today, and what was already decided."),
        ("Contacts", "who to contact and how."),
    )),
    Section("submission", "Submission instructions", ("S", "D"), "how to submit a proposal for an RFP", (
        ("Deadline", "when the proposal is due, with time and time zone."),
        ("How to submit", "the method and the address, portal, or email to send it to."),
        ("Format", "file format, copies, page limits, layout rules, and how the proposal is structured."),
        ("What to include", "the parts and documents the proposal must contain."),
        ("Required forms", "every form, certificate, or signature that must be in the package, by name."),
        ("Questions", "how and until when to ask the buyer questions."),
    )),
    Section("gates", "Go/no-go gates", ("G", "X"), "whether a bidder may bid on an RFP and what gets a proposal rejected", (
        ("Who may bid", "what the bidder must already be or hold: status, licences, registrations, approvals."),
        ("Experience required", "past projects, years in business, references, or size the bidder must show."),
        ("Before the deadline", "steps the bidder must have taken by then, such as a meeting or a registration."),
        ("Rejected if", "what causes a proposal or bidder to be rejected or disqualified."),
    )),
    Section("scoring", "Scoring criteria", ("E", "DECIDER"), "how proposals for an RFP are scored and the winner chosen", (
        ("Method", "how the winner is chosen: best value, lowest price, points, pass or fail."),
        ("Criteria", "each scoring criterion, with its points or weight when the RFP gives one."),
        ("Price", "how price or cost is scored or weighed."),
        ("Stages", "shortlisting, presentations, interviews, or negotiations after the first evaluation."),
        ("Who decides", "who evaluates and who makes the award."),
    )),
    Section("questions", "Clarifications", ("Q", "QUESTION"), "points in an RFP to raise with the buyer", (
        ("Contradictions", "where the RFP disagrees with itself, each as one question to the buyer."),
        ("Unclear points", "what is vague, incomplete, or out of date, each as one question to the buyer."),
    ), unclear_too=True),
)

# The sections the web page adds. Contract and requirements are written on request.
CONTRACT = Section("contract", "Contract terms and risks", ("C",), "the contract terms and risks of an RFP", (
    ("Term and renewal", "how long the contract runs, when it starts, and how it is renewed or extended."),
    ("Pricing and payment", "how the price is set, invoiced and paid, and any adjustment, penalty or withholding."),
    ("Insurance and bonds", "the insurance, bonds and guarantees the vendor must carry or provide."),
    ("Liability and indemnity", "who bears liability, indemnities, warranties, and limits on damages."),
    ("Termination", "how and when either side may end the contract, and what follows."),
    ("Other risks", "any other contract term that puts cost, risk or a duty on the vendor."),
))
REQUIREMENTS = Section("requirements", "Requirements", ("R",), "what an RFP requires of the vendor", (
    ("Scope of work", "what the vendor must do or supply, in one or two sentences."),
    ("Mandatory requirements", "the requirements stated as must, shall or required, and any that cannot be waived."),
    ("Technical requirements", "technical, security, performance and integration requirements."),
    ("Deliverables", "what the vendor must hand over, and when."),
    ("Staffing and key personnel", "the people, roles, qualifications and locations the vendor must provide."),
    ("Other requirements", "any other duty the vendor must meet that does not fit the rows above."),
))
# Key dates has no fixed rows: one row per event, which the model finds in the date facts.
DATES = Section("dates", "Key dates", ("D",), "the key dates of an RFP", ())
SECTIONS: tuple[Section, ...] = (*BRIEF_SECTIONS, CONTRACT, REQUIREMENTS, DATES)
BY_KEY = {s.key: s for s in SECTIONS}
FIRST_FIVE = tuple(s.key for s in BRIEF_SECTIONS)
ON_READ = tuple(s.key for s in SECTIONS)  # every section is written as part of reading a bid


def is_effective(f: Rec) -> bool:
    return not f.get("deleted") and "replaced" not in strs(f, "flags")


def section_facts(spec: Section, records: Sequence[Rec]) -> list[Rec]:
    """The effective facts of the section, in the order given (document order): those whose category or second category
    (`also`) is one of its codes, and the unclear ones when the section takes them. A fact can be in several sections."""
    return [
        r for r in records
        if is_effective(r) and (text(r, "category") in spec.codes or text(r, "also") in spec.codes
                                or (spec.unclear_too and "unclear" in strs(r, "flags")))
    ]
