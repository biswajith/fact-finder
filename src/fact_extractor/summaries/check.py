"""The figure check of a summary row against the facts it cites, and what the page shows for a row that fails it.

A row is `checked` only when it cites facts and every figure in it (amount, date, time, count) is in them. The page shows the
text of a checked row; for a row that failed it shows the cited facts themselves, marked "Not verified" with the figure that
could not be matched, so a figure the model made up is never shown as the RFP's.
"""

from __future__ import annotations

from collections.abc import Sequence

from ..domain.records import Rec, items, recs, strs, text
from ..domain.types import Json
from ..text import missing_values, values


def sources_of(cited: Sequence[Rec]) -> list[str]:
    """What a row's figures are looked for in: the cited facts' text and their source text, when they have one."""
    return [text(f, "text") for f in cited] + [text(f, "source_text") for f in cited]


def passes(claim: str, cited: Sequence[Rec]) -> bool:
    """The row cites facts, and every figure of its claim is in them."""
    return bool(cited) and not missing_values(claim, sources_of(cited))


def readable(value: str) -> str:
    """A normalised value as a person would read it: 50000 -> 50,000; dates and times without their prefix."""
    v = value.removeprefix("date:").removeprefix("time:")
    return f"{int(v):,}" if v.isdigit() and len(v) > 4 else v


def unverified(facts_by_id: dict[str, Rec], row: Rec) -> list[str]:
    """Why a row's wording failed the figure check: the figures in it that are not in the facts it cites, or a note that it
    cites no facts. The wording itself is not shown."""
    cited = [f for f in (facts_by_id.get(i) for i in strs(row, "fact_ids")) if f is not None]
    if not cited:
        return ["it cites no facts"]
    sources = [text(f, "text") for f in cited] + [text(c, "text") for f in cited for c in recs(f, "citations")]
    missing = sorted(readable(v) for v in missing_values(text(row, "text"), sources))
    return missing or ["its figures could not be matched to the facts it cites"]


def page_labels(f: Rec) -> str:
    return "; ".join(dict.fromkeys(text(c, "page_label") for c in recs(f, "citations") if text(c, "page_label")))


def when(claim: str) -> tuple[str, str]:
    """The first calendar date a text names (YYYY-MM-DD) and its time; both empty when it names none. A time is given only
    when the text names a single date."""
    tokens = values(claim)
    days = sorted(t.split(":", 1)[1] for t in tokens if t.startswith("date:"))
    times = sorted(t.split(":", 1)[1] for t in tokens if t.startswith("time:"))
    if not days:
        return "", ""
    return days[0], times[0] if times and len(days) == 1 else ""


def shown_text(b: Rec, cited: Sequence[Rec]) -> str:
    """A row's text when it was checked against the facts it cites, otherwise those facts themselves."""
    if text(b, "text") and b.get("checked"):
        return text(b, "text")
    if cited:
        return " ".join(dict.fromkeys(text(f, "text") for f in cited))
    return ""


def shown_rows(facts: Sequence[Rec], stored: Sequence[Rec], *, dated: bool) -> list[Rec]:
    """The rows as the page shows them: {row, text, page, fact_ids, checked}, plus `unverified` for a row whose wording
    failed the check and `time` for key dates (whose date is read from the shown text when the row is not checked)."""
    by_id = {text(f, "fact_id"): f for f in facts}
    out: list[Rec] = []
    for b in stored:
        cited = [by_id[i] for i in strs(b, "fact_ids") if i in by_id]
        shown = shown_text(b, cited)
        row: Rec = {"row": text(b, "row"), "text": shown, "page": "; ".join(dict.fromkeys(
            p for f in cited for p in page_labels(f).split("; ") if p)),
            "fact_ids": [*items(b, "fact_ids")], "checked": bool(b.get("checked"))}
        if text(b, "text") and not row["checked"] and text(b, "text").strip().lower() != "not stated":
            said = " ".join(x for x in (text(b, "row") if dated else "", text(b, "time"), text(b, "text")) if x)
            row["unverified"] = [*unverified(by_id, {"text": said, "fact_ids": row["fact_ids"]})]
        if dated:
            row["time"] = text(b, "time")
            if not row["checked"]:  # the shown text is the cited facts: so is the date
                row["row"], row["time"] = when(shown)
        out.append(row)
    return out
