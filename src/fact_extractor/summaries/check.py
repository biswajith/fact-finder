"""The figure check of a written row against the facts it cites.

A row is `checked` only when it cites facts (or the bid team's changes) and every figure in it (amount, date, time, count) is in
them, and it does not give a value the bid team replaced as the current one, so a figure the model made up is never shown as the
RFP's.
"""

from __future__ import annotations

from collections.abc import Sequence

from ..domain.records import Rec, recs, sub, text
from ..text import missing_values, values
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
