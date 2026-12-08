"""The open conflicts that hold an item of a stored outline, looked up when the outline is shown. No model is called.

The outline does not judge contradictions: code links an item to an open conflict its facts are in. A settled
conflict drops its link at once, and the outline is not made again. A conflict with an internal fact (a call, deal
notes) is shown in the downloadable text with its id only, never its title or wording.
"""

from __future__ import annotations

from collections.abc import Sequence

from ..domain.records import Rec, recs, strs, text

WHOLE = "whole"


def _label_parts(record: Rec) -> dict[str, set[str]]:
    """Each item label -> the places it is answered or mentioned at.

    A version-2 record names its parts' main items (`items`), mentions (`also`) and evaluation statements
    (`criteria`); groups and the whole response come from the items' `places`. A record without `version` is read
    from the items' `places` alone.
    """
    groups = [text(g, "key") for g in recs(record, "groups")]
    beyond = {*groups, WHOLE}
    held: dict[str, set[str]] = {}
    for item in recs(record, "items"):
        places = strs(item, "places")
        held[text(item, "label")] = {p for p in places if p in beyond} if record.get("version") else set(places)
    if record.get("version"):
        for part in recs(record, "parts"):
            for lab in strs(part, "items") + strs(part, "also") + strs(part, "criteria"):
                held.setdefault(lab, set()).add(text(part, "key"))
    return held


def _in_order(record: Rec, places: set[str]) -> list[str]:
    """Places in part order, then groups, then the whole response."""
    keys = [text(p, "key") for p in recs(record, "parts")] + [text(g, "key") for g in recs(record, "groups")]
    rank = {k: n for n, k in enumerate([*keys, WHOLE])}
    return sorted(places, key=lambda p: (rank.get(p, len(rank)), p))


def conflict_links(record: Rec, conflicts: Sequence[Rec], internal: set[str]) -> list[Rec]:
    """The open conflicts whose facts are in an item of the outline, in conflict order.

    Each is {"conflict_id", "title", "internal", "labels", "parts"}: the items holding one of its facts (in item
    order) and the places those items sit at. `internal` holds the ids of the facts from internal documents.
    """
    parts_of = _label_parts(record)
    items = [(text(i, "label"), set(strs(i, "fact_ids"))) for i in recs(record, "items")]
    out: list[Rec] = []
    for c in conflicts:
        if text(c, "status") != "open":
            continue
        ids = set(strs(c, "fact_ids"))
        labels = [lab for lab, fids in items if fids & ids]
        if not labels:
            continue
        parts = _in_order(record, {p for lab in labels for p in parts_of.get(lab, set())})
        out.append({"conflict_id": text(c, "id"), "title": text(c, "title"), "internal": bool(ids & internal),
                    "labels": list(labels), "parts": list(parts)})
    return out


def _line(link: Rec) -> str:
    parts = strs(link, "parts")
    where = f" ({', '.join(parts)})" if parts else ""
    cid = text(link, "conflict_id")
    said = f"in an open conflict ({cid})" if link.get("internal") else f"in an open conflict: {text(link, 'title')} ({cid})"
    return f"- {', '.join(strs(link, 'labels'))}{where}: {said}"


def conflict_section(links: Sequence[Rec]) -> str:
    """The "Open conflicts" section for the downloadable outline; empty when no item is in an open conflict."""
    if not links:
        return ""
    return "\n## Open conflicts\n\n" + "\n".join(_line(link) for link in links) + "\n"
