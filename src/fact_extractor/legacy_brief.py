"""TEMPORARY. The section summaries of the Overview page: the sections, their prompt, and the parse of the answer.
Moved out of units.py when BRIEF left the per-document extraction (docs/rewrite/steps/03-extract.md);
`web/summaries.py` still builds on them. Phase 4 replaces this module with `summaries/`."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .text import missing_values

# One short summary per section, written by the model from that section's facts and from
# nothing else. Every summary has fixed rows, always the same and in the same order, so
# the screen has the same shape for every RFP. Each row cites the facts it rests on.


@dataclass(frozen=True)
class Section:
    key: str
    title: str
    codes: tuple[str, ...]  # the facts the summary is written from, by their category or second category
    about: str
    rows: tuple[tuple[str, str], ...]  # (row name, what goes in it)
    unclear_too: bool = False  # also give it the facts flagged unclear, whatever their code


SECTIONS = (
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


def brief_system(sec: Section) -> str:
    rows = "\n".join(f"{name}|text|fact numbers" for name, _ in sec.rows)
    guide = "\n".join(f"- {name}: {what}" for name, what in sec.rows)
    return f"""You write a short summary about {sec.about}, for a bid manager deciding whether and how to bid.

INPUT
Numbered facts taken from the RFP. Use nothing else: no outside knowledge, no guesses.

OUTPUT
Exactly these rows, in this order, one line each:
{rows}
{guide}
text is plain words, under 60 words, with names, numbers, dates and addresses copied exactly. Never use the | character in it.
Separate several items with semicolons. The screen shows each item on a line of its own, so each item is one sentence or phrase that reads complete by itself: use a semicolon only between items, never to join two parts of one sentence. Start every item with a capital letter, as a line starts, and name its subject (the City, proponents, the contractor) instead of it, they, and, may or must leaning on the item before.
fact numbers is a comma-separated list of the facts the text rests on. Fact numbers go only here, never in text.
When the facts say nothing for a row, write: Row|not stated|
In a row that has something to say, leave out what the facts do not state; never add an item saying it is not stated.
After the last row write: END|{len(sec.rows)}"""


def section_facts(sec: Section, records: list[dict]) -> list[dict]:
    """The facts a section is written from: those whose category or second category (`also`) is one of
    its codes, and the unclear ones when the section takes them. A fact can be in several sections."""
    return [
        r for r in records
        if r["category"] in sec.codes or r.get("also") in sec.codes or (sec.unclear_too and "unclear" in r["flags"])
    ]


def fact_numbers(text: str, count: int) -> list[int]:
    """The 1-based fact numbers a model cited, in order, each once. A range such as 3-5 cites every
    number in it; anything else that is not a digit separates numbers. Numbers outside 1..count are dropped."""
    out: list[int] = []
    for a, b in re.findall(r"(\d+)(?:\s*[-–—]\s*(\d+))?", text):
        lo, hi = int(a), int(b or a)
        for n in range(lo, hi + 1) if lo <= hi else (lo, hi):
            if 1 <= n <= count and n not in out:
                out.append(n)
    return out


def row_name(text: str) -> str:
    """A row name as the model wrote it, without the markup or numbering around it: "**1. Deadline:**" -> "deadline"."""
    return re.sub(r"^[\s*_#>\-\d.)]*|[\s*_:]*$", "", text).lower()


def brief_task(facts: list[dict]) -> str:
    lines = "\n".join(f"{n}|{f['text'].replace('|', '/')}" for n, f in enumerate(facts, start=1))
    return f"TASK BRIEF\n\n{lines}"


NOT_STATED = re.compile(r"\bnot stated\W*$", re.IGNORECASE)


def parse_brief(text: str, facts: list[dict], rows: tuple[str, ...]) -> list[dict]:
    """The section's rows, always. A row is `checked` when it cites facts and every number in
    it is in those facts; the screen shows the cited facts themselves for a row that is
    not, so a figure the model made up is never shown as the RFP's.

    A model that cites each item on its own may repeat a row once per item, or separate the
    items' fact numbers with semicolons: the repeats are joined into one row, items separated
    by semicolons, and any run of non-digits separates fact numbers.

    An item that only says something is not stated ("bonds not stated") rests on no fact and is
    dropped; a row left with no items is not stated."""
    parts: dict[str, tuple[list[str], list[dict]]] = {}
    names = {row_name(r): r for r in rows}
    for line in text.splitlines():
        p = [x.strip() for x in line.split("|")]
        row = names.get(row_name(p[0]))
        if row is None or len(p) < 2:
            continue
        items = [t.strip() for t in " ".join(p[1].split()).split(";")]
        body = "; ".join(t for t in items if t and not NOT_STATED.search(t))
        bodies, cited = parts.setdefault(row, ([], []))
        if not body:
            continue
        bodies.append(body)
        for n in fact_numbers(p[2] if len(p) > 2 else "", len(facts)):
            if facts[n - 1] not in cited:
                cited.append(facts[n - 1])
    got: dict[str, dict] = {}
    for row, (bodies, cited) in parts.items():
        body = "; ".join(bodies)
        sources = [f["text"] for f in cited] + [f.get("source_text", "") for f in cited]
        got[row] = {
            "row": row, "text": body,
            "fact_ids": [f["fact_id"] for f in cited] if body else [],
            "checked": bool(body) and bool(cited) and not missing_values(body, sources),
        }
    return [got.get(r, {"row": r, "text": "", "fact_ids": [], "checked": False}) for r in rows]
