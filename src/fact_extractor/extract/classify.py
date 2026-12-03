"""CLASSIFY: what kind of document is this, which issue is it, and when was it issued?

Two ways to answer, and the user confirms either one before anything is read:
- `by_rules` looks only at the words at the start of the document, whatever its file format. It needs
  no model, and it only tells an addendum by its own words; anything else it calls an RFP.
- `by_model` asks the model one closed question and checks every part of the answer in code
  against the text it was shown; a part that fails keeps the rules' value and sets `checked` false.

Both return `{"playbook", "issue_number", "issue_date", "by", "checked"}`.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Protocol

from .. import playbooks
from ..domain.ids import prompt_hash
from ..domain.types import Json
from ..llm import LLMClient, Request
from ..read import plain_text
from ..text import first_words, values
from ..text.normalize import DATE_PATTERNS
from .calls import ask

FIRST_WORDS = 3000  # how much of the document the model reads
RULES_WORDS = 400  # the start of a document that is not a PDF the rules read (about one page)
_ADDENDUM = re.compile(r"\b(?:addendum|amendment)\b", re.I)
_QA = re.compile(r"questions\s+and\s+answers|\bq\s*&\s*a\b", re.I)
_NUMBER = re.compile(r"\b(?:addendum|amendment)\s*(?:no\.?|number|#)?\s*(\d+)\b", re.I)
_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")

CLASSIFY_FORMAT = "PLAYBOOK|issue number or -|date as YYYY-MM-DD or -"


class HasText(Protocol):
    @property
    def text(self) -> str: ...


def first_date(text: str) -> str | None:
    """The first date in `text` that `values` reads, as YYYY-MM-DD."""
    best: tuple[int, str] | None = None
    for pat in DATE_PATTERNS:
        for m in pat.finditer(text):
            token = next((v for v in values(m.group(0)) if v.startswith("date:")), None)
            if token and (best is None or m.start() < best[0]):
                best = (m.start(), token.removeprefix("date:"))
    return best[1] if best else None


def first_text(units: Sequence[HasText], words: int = FIRST_WORDS) -> str:
    """The first `words` words of a document's units (anything with a `.text`), one unit per line."""
    return first_words([u.text for u in units], words)


def by_rules(file_name: str, data: bytes) -> dict[str, Json]:
    """The proposal that needs no model, from the start of the document (a PDF's first page, else its
    first words) in any file format: an addendum, and a Q&A addendum, by their own words; anything
    else an RFP. The first date there is the issue date. The model's CLASSIFY or the user corrects it."""
    text = plain_text(data, file_name, words=RULES_WORDS, pages=1)
    if _ADDENDUM.search(text):
        name = "qa-addendum" if _QA.search(text) else "change-addendum"
    else:
        name = "rfp"
    m = _NUMBER.search(text)
    return {"playbook": name, "issue_number": int(m.group(1)) if m else None, "issue_date": first_date(text),
            "by": "rules", "checked": True}


def system() -> str:
    """The CLASSIFY system prompt: every playbook with its description."""
    kinds = "\n".join(f"- {pb.name}: {pb.description}" for pb in playbooks.all())
    return f"""You sort the documents of one bid. You are shown the start of one document and say what kind it is.

KINDS OF DOCUMENT
{kinds}

Answer with one line and nothing else, in this format:
PLAYBOOK|issue number or -|date as YYYY-MM-DD or -
PLAYBOOK is one kind from the list, written exactly as above. The issue number is the number the document gives itself within a series (for example the number of an addendum); write - when it states none. The date is the date the document says it was issued or written; write - when it states none. Use only what the text says. Do not guess."""


def _checked_number(number: str, text: str) -> int | None:
    """The issue number, when the text written has it as a whole number."""
    if number.isdigit() and re.search(rf"(?<!\d){int(number)}(?!\d)", text):
        return int(number)
    return None


def _checked_date(date: str, text: str) -> str | None:
    """The date, when it is written YYYY-MM-DD, or the text writes it in a way `values` reads."""
    if _ISO.match(date) and (f"date:{date}" in values(text) or re.search(rf"(?<!\d){date}(?!\d)", text)):
        return date
    return None


def classify_task(file_name: str) -> str:
    return f"TASK CLASSIFY\nFile name: {file_name}\nSay what kind of document this is.\nFormat: {CLASSIFY_FORMAT}"


def classify_prompt() -> str:
    """Which wording CLASSIFY is asked with: the system prompt and the task for a stand-in file name."""
    return prompt_hash(system(), classify_task("document.pdf"))


async def by_model(file_name: str, text: str, client: LLMClient, *, rules: Mapping[str, Json] | None = None) -> dict[str, Json] | None:
    """The CLASSIFY call. `text` is the start of the document. Code keeps the playbook only if it exists, the
    number only if it is on the pages read, the date only if `values` finds that date in the text read, or the
    text writes it as YYYY-MM-DD (also inside a time stamp). A part that fails keeps the value in `rules` (what
    `by_rules` gave) and sets `checked` false. None when the call fails."""
    answer = await ask(client, Request(system(), text, classify_task(file_name), "low", 300))
    return None if answer is None else parse_classification(answer, text, rules or {})


def parse_classification(answer: str, text: str, rules: Mapping[str, Json]) -> dict[str, Json]:
    """What code keeps of the CLASSIFY answer (see `by_model`)."""
    line = next((ln for ln in answer.splitlines() if ln.count("|") >= 2), "")
    parts = [p.strip() for p in line.split("|")] + ["", "", ""]
    name, number, date = parts[0].lower(), parts[1], parts[2]
    out: dict[str, Json] = {
        "playbook": rules.get("playbook"), "issue_number": rules.get("issue_number"),
        "issue_date": rules.get("issue_date"), "by": "model",
    }
    checked = bool(line)
    if name in playbooks.names():
        out["playbook"] = name
    else:
        checked = False
    if number != "-":
        found = _checked_number(number, text)
        checked = checked and found is not None
        out["issue_number"] = found if found is not None else out["issue_number"]
    if date != "-":
        good = _checked_date(date, text)
        checked = checked and good is not None
        out["issue_date"] = good if good is not None else out["issue_date"]
    out["checked"] = checked
    return out
