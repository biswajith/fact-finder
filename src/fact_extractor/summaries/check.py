"""The figure check of a summary row against the facts it cites, and what the page shows for a row that fails it.

A row is `checked` only when it cites facts (or the bid team's changes) and every figure in it (amount, date, time, count) is in
them, and it does not give a value the bid team replaced as the current one. The page shows the
text of a checked row; for a row that failed it shows the cited facts themselves, marked "Not verified" with the figure that
could not be matched, so a figure the model made up is never shown as the RFP's.
"""

from __future__ import annotations

from collections.abc import Sequence

from ..domain.records import Rec, items, page_labels, recs, strs, sub, text
from ..text import missing_values, values, when
from .fingerprint import Change


def sources_of(cited: Sequence[Rec], changes: Sequence[Change] = ()) -> list[str]:
    """What a row's figures are looked for in: the cited facts' text, their source text when they have one, their citations,
    and the new value (or choice) and reason of each change the row cites."""
    return ([text(f, "text") for f in cited] + [text(f, "source_text") for f in cited]
            + [text(c, "text") for f in cited for c in recs(f, "citations")] + [s for c in changes for s in c.sources()])


def replaced_values(claim: str, cited: Sequence[Rec]) -> list[tuple[str, str]]:
    """For each cited fact whose value the bid team replaced, (replaced value, new value) when the claim states the replaced
    figures but not the new ones: it gives the old value as the current one."""
    said = values(claim, generous=True)
    out: list[tuple[str, str]] = []
    for f in cited:
        now = sub(f, "value_now")
        old, new = text(f, "value"), text(now, "value")
        gone, came = values(old) - values(new), values(new) - values(old)  # the figures only one of the two states
        if now and text(now, "status") == "decided" and gone and came and gone <= said and not came <= said and (old, new) not in out:
            out.append((old, new))
    return out


def passes(claim: str, cited: Sequence[Rec], changes: Sequence[Change] = ()) -> bool:
    """The row cites facts or changes, every figure of its claim is in them, and it does not give a value the bid team
    replaced as the current one."""
    return bool(cited or changes) and not missing_values(claim, sources_of(cited, changes)) and not replaced_values(claim, cited)


def readable(value: str) -> str:
    """A normalised value as a person would read it: 50000 -> 50,000; dates and times without their prefix."""
    v = value.removeprefix("date:").removeprefix("time:")
    return f"{int(v):,}" if v.isdigit() and len(v) > 4 else v


def unverified(facts_by_id: dict[str, Rec], row: Rec, changes: Sequence[Change] = ()) -> list[str]:
    """Why a row's wording failed the figure check: the figures in it that are not in the facts and changes it cites, a value
    it gives that the bid team replaced, or a note that it cites nothing. The wording itself is not shown."""
    cited = [f for f in (facts_by_id.get(i) for i in strs(row, "fact_ids")) if f is not None]
    mine = [c for c in changes if c.ref in {text(r, "ref") for r in recs(row, "changes")}]
    if not cited and not mine:
        return ["it cites no facts"]
    claim = text(row, "text")
    why = sorted(readable(v) for v in missing_values(claim, sources_of(cited, mine)))
    why += [f"it states the replaced value {old}; the bid team set {new}" for old, new in replaced_values(claim, cited)]
    return why or ["its figures could not be matched to the facts it cites"]


def shown_text(b: Rec, cited: Sequence[Rec]) -> str:
    """A row's text when it was checked against the facts it cites, otherwise those facts themselves."""
    if text(b, "text") and b.get("checked"):
        return text(b, "text")
    if cited:
        return " ".join(dict.fromkeys(text(f, "text") for f in cited))
    return ""


def shown_rows(facts: Sequence[Rec], stored: Sequence[Rec], *, dated: bool, changes: Sequence[Change] = ()) -> list[Rec]:
    """The rows as the page shows them: {row, text, page, fact_ids, changes, checked}, plus `unverified` for a row whose wording
    failed the check and `time` for key dates (whose date is read from the shown text when the row is not checked)."""
    by_id = {text(f, "fact_id"): f for f in facts}
    out: list[Rec] = []
    for b in stored:
        cited = [by_id[i] for i in strs(b, "fact_ids") if i in by_id]
        shown = shown_text(b, cited)
        row: Rec = {"row": text(b, "row"), "text": shown, "page": "; ".join(dict.fromkeys(
            p for f in cited for p in page_labels(f).split("; ") if p)),
            "fact_ids": [*items(b, "fact_ids")], "changes": [*items(b, "changes")], "checked": bool(b.get("checked"))}
        if text(b, "text") and not row["checked"] and text(b, "text").strip().lower() != "not stated":
            said = " ".join(x for x in (text(b, "row") if dated else "", text(b, "time"), text(b, "text")) if x)
            row["unverified"] = [*unverified(by_id, {"text": said, "fact_ids": row["fact_ids"], "changes": row["changes"]}, changes)]
        if dated:
            row["time"] = text(b, "time")
            if not row["checked"]:  # the shown text is the cited facts: so is the date
                row["row"], row["time"] = when(shown)
        out.append(row)
    return out
