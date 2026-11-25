"""Everything the workspace does with a bid's facts that is not layout: filter, summarise, export CSV, render a PDF
page with highlights, and list the calls an extraction would make.

No FastAPI import here, so all of it is tested with plain pytest.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ..models import CATEGORIES
from ..ledger.records import document_order, id_position, normalize  # noqa: F401  (the web layer reads them here)
from ..store import safe_name

CSV_COLUMNS = (
    "category", "category_name", "text", "flags", "status", "page_labels", "sections",
    "citation_ids", "source_text", "note", "problems", "fact_id",
)


def _int(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


@dataclass
class Run:
    path: Path
    records: list[dict]
    report: dict | None
    pdf: Path | None  # source.pdf beside the facts file, if any
    doc_id: str
    run_id: str
    pages: int
    source: Path | None = None  # the stored source file of any form (source.pdf, source.json, ...)


# --- filtering and ordering: before the bid, after award ------------------------------

POST_AWARD = "post-award"
VIEWS = ("All", "Bid", "After award")
_MONEY = re.compile(r"[$€£]\s?\d|\b\d[\d,.]*\s*(?:million|thousand|percent|%)", re.I)


def is_split(r: dict) -> bool:
    """The labelling votes did not all give this fact the same code: worth a look."""
    return len(set(r["votes"])) > 1


def is_post_award(r: dict) -> bool:
    return POST_AWARD in r["flags"]


def affects_bid(r: dict) -> bool:
    """An after-award obligation the bid team still has to weigh now: it is flagged as a
    risk, or it states an amount that belongs in the price."""
    return is_post_award(r) and ("risk" in r["flags"] or bool(_MONEY.search(r["text"])))


def in_view(r: dict, view: str) -> bool:
    """Bid: everything to know, decide or submit before the deadline, plus the after-award
    obligations that change the price or the risk. After award: every obligation of the winner."""
    if view == "Bid":
        return not is_post_award(r) or affects_bid(r)
    if view == "After award":
        return is_post_award(r)
    return True


def filter_facts(
    records: list[dict],
    categories: list[str] | None = None,
    statuses: list[str] | None = None,
    flags: list[str] | None = None,
    query: str = "",
    pages: tuple[int, int] | None = None,
    view: str = "All",
    split_only: bool = False,
) -> list[dict]:
    """Empty or None arguments do not filter. Flags match on any; pages on any citation."""
    q = query.strip().lower()
    out = []
    for r in records:
        if not in_view(r, view):
            continue
        if split_only and not is_split(r):
            continue
        if categories and r["category"] not in categories:
            continue
        if statuses and r["status"] not in statuses:
            continue
        if flags and not set(flags) & set(r["flags"]):
            continue
        if q and q not in r["text"].lower() and not any(q in c["text"].lower() for c in r["citations"]):
            continue
        if pages and not any(c["page"] and pages[0] <= c["page"] <= pages[1] for c in r["citations"]):
            continue
        out.append(r)
    return out


def page_labels(r: dict) -> str:
    return "; ".join(dict.fromkeys(c["page_label"] for c in r["citations"] if c["page_label"]))


# --- groups ---------------------------------------------------------------------------


@dataclass
class Item:
    """What the lists show: one fact, one point stated in several places ("same"), or
    the items of one list ("list"). `facts` is in document order."""

    kind: str  # "fact", "same" or "list"
    title: str
    facts: list[dict]

    @property
    def first(self) -> dict:
        return self.facts[0]

    def pages(self) -> str:
        return "; ".join(dict.fromkeys(c["page_label"] for f in self.facts for c in f["citations"] if c["page_label"]))


def items(records: list[dict]) -> list[Item]:
    """Collapse grouped facts, keeping the order of `records`: a group sits where its first
    member is. A group with only one member in `records` (the others filtered out) is
    shown as the plain fact it is.

    In a bid (records with a `level`) a group shows its governing member first: not replaced, then
    the lowest level number, then the latest document in the order `records` lists them. A group
    whose members are all replaced shows as plain facts. Other records keep their order."""
    members: dict[str, list[dict]] = {}
    for r in records:
        if r["group_id"]:
            members.setdefault(r["group_id"], []).append(r)
    place: dict[int, int] = {}
    for r in records:
        place.setdefault(r.get("doc_no") or 0, len(place))
    plain: set[str] = set()
    for gid, ms in members.items():
        if any(m.get("level") for m in ms):
            if all("replaced" in m.get("flags", []) for m in ms):
                plain.add(gid)
                continue
            ms.sort(key=lambda m: ("replaced" in m.get("flags", []), m.get("level") or 9, -place[m.get("doc_no") or 0]))
    out: list[Item] = []
    done: set[str] = set()
    for r in records:
        gid = r["group_id"]
        if not gid or gid in plain or len(members[gid]) < 2:
            out.append(Item("fact", r["text"], [r]))
        elif gid not in done:
            done.add(gid)
            out.append(Item(r["group_kind"] or "list", r["group_title"] or r["text"], members[gid]))
    return out


# --- Overview screen: buyer, gates, clarifications, scoring, dates -----------------


def _entries(records: list[dict]) -> list[dict]:
    """Lines for a Summary card: a fact, a repeated point once, or a list with its items."""
    out = []
    for it in items(document_order(records)):
        if it.kind == "list":
            out.append({
                "text": it.title, "page": it.pages(),
                "children": [{"text": f["text"], "page": page_labels(f)} for f in it.facts],
            })
        else:
            out.append({"text": it.first["text"], "page": it.pages(), "children": []})
    return out


def buyer_rows(records: list[dict], brief: list[dict] | None) -> list[dict]:
    """A section summary's rows: a row's text when it was checked against the facts it
    cites, otherwise those facts themselves. Empty when the run has no summary."""
    by_id = {r["fact_id"]: r for r in records}
    rows = []
    for b in brief or []:
        cited = [by_id[i] for i in b.get("fact_ids", []) if i in by_id]
        if b.get("text") and b.get("checked"):
            text = b["text"]
        elif cited:
            text = " ".join(dict.fromkeys(f["text"] for f in cited))  # the model's wording failed the check
        else:
            text = ""
        rows.append({
            "row": b["row"], "text": text,
            "page": "; ".join(dict.fromkeys(p for f in cited for p in page_labels(f).split("; ") if p)),
        })
    return rows


def _when(text: str) -> tuple[str, str, str]:
    """The first calendar date a text names as (YYYY-MM-DD, "Thu 24 Jun 2027", time "14:00"); all empty when
    it names none. A time is given only when the text names a single date."""
    from ..normalize import values

    tokens = values(text)
    days = sorted(t.split(":", 1)[1] for t in tokens if t.startswith("date:"))
    times = sorted(t.split(":", 1)[1] for t in tokens if t.startswith("time:"))
    if not days:
        return "", "", ""
    when = datetime.strptime(days[0], "%Y-%m-%d")
    return days[0], f"{when:%a} {when.day} {when:%b %Y}", times[0] if times and len(days) == 1 else ""


def timeline(records: list[dict]) -> list[dict]:
    """The chosen facts as timeline rows, dated ones in time order, then the undated ones in the order
    given. Dates and times are read from the stored text, never supplied by the caller."""
    rows = []
    for r in records:
        day, label, time = _when(r["text"])
        cites = r["citations"]
        rows.append({
            "fact_id": r["fact_id"], "date": day, "label": label, "time": time, "text": r["text"],
            "page": page_labels(r), "replaced": "replaced" in r.get("flags", []),
            "doc_no": _int(r.get("doc_no") or (cites[0].get("doc_no") if cites else 0)),
            "internal": bool(cites) and all(c.get("visibility") == "internal" for c in cites),
        })
    return sorted(rows, key=lambda x: (x["date"] or "9999", x["time"] or "99:99"))  # stable: undated keep their order


def overview(records: list[dict]) -> dict:
    """The fact lists the Overview screen shows. The row summaries come from the summaries API."""
    def of(code: str) -> list[dict]:
        return [r for r in records if r["category"] == code]

    contradictions = [
        {"text": r["text"], "page": " vs ".join(c["page_label"] or "?" for c in r["citations"]), "children": []}
        for r in document_order(of("Q"))
    ]
    return {
        "buyer_facts": _entries(of("B")),
        "gates": _entries(of("G")),
        "disqualifiers": _entries(of("X")),
        "submission": _entries(of("S")),  # how to package and deliver the proposal
        "contradictions": contradictions,
        "unclear": _entries([r for r in records if "unclear" in r["flags"] and r["category"] != "Q"]),
        # The lists of criteria first, then the single statements about how scoring works.
        "scoring": sorted(_entries(of("E")), key=lambda e: not e["children"]),
        "dates": _entries(of("D")),  # the facts behind the Key dates summary
    }


# --- CSV ------------------------------------------------------------------------------


BID_COLUMNS = ("document", "level", "visibility")  # added to a bid's CSV only


def external_view(records: list[dict]) -> list[dict]:
    """The records an outside reader may see: citations of an internal document are dropped, and a fact
    left with none (it cited only internal sources, a Q fact and a conflict-only row included) is dropped
    too. A fact that never had a citation stays."""
    out = []
    for r in records:
        cites = [c for c in r["citations"] if c.get("visibility") != "internal"]
        if r["citations"] and not cites:
            continue
        out.append(r if len(cites) == len(r["citations"]) else {**r, "citations": cites})
    return out


def csv_row(r: dict, bid: bool = False) -> dict:
    cites = r["citations"]
    extra = {
        "document": r.get("doc_id", ""), "level": r.get("level") or "",
        "visibility": "internal" if any(c.get("visibility") == "internal" for c in cites) else "external",
    } if bid else {}
    return {**extra,
        "category": r["category"],
        "category_name": CATEGORIES.get(r["category"], ""),
        "text": r["text"],
        "flags": "; ".join(r["flags"]),
        "status": r["status"],
        "page_labels": page_labels(r),
        "sections": "; ".join(dict.fromkeys(c["section"] for c in cites if c["section"])),
        "citation_ids": "; ".join(c["id"] for c in cites),
        "source_text": " / ".join(c["text"] for c in cites),
        "note": r["note"],
        "problems": "; ".join(r["problems"]),
        "fact_id": r["fact_id"],
    }


def to_csv(records: list[dict], bid: bool = False) -> bytes:
    """UTF-8 with a byte order mark, so Excel reads it as UTF-8. A bid's CSV has three more columns."""
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=(*CSV_COLUMNS, *BID_COLUMNS) if bid else CSV_COLUMNS)
    w.writeheader()
    for r in records:
        w.writerow(csv_row(r, bid))
    return buf.getvalue().encode("utf-8-sig")


def csv_name(doc_id: str, run_id: str) -> str:
    return f"{safe_name(doc_id)}_{safe_name(run_id)}_facts.csv"


# --- page image -----------------------------------------------------------------------


def render_page(pdf: str | Path | bytes, page: int, boxes: list, zoom: float = 1.5) -> bytes:
    """PNG of 1-based `page` with each box ([x0, y0, x1, y1], PDF points, top-left
    origin) drawn as a translucent highlight. Boxes that are None are skipped. The
    document is changed in memory only; the file on disk is never written."""
    import pymupdf

    doc = pymupdf.open(stream=pdf) if isinstance(pdf, bytes) else pymupdf.open(str(pdf))
    try:
        p = doc[page - 1]
        for b in boxes:
            if not b:
                continue
            r = pymupdf.Rect(*b)
            r = pymupdf.Rect(r.x0 - 1.5, r.y0 - 1.5, r.x1 + 1.5, r.y1 + 1.5)
            p.draw_rect(r, color=(0.85, 0.45, 0.0), fill=(1.0, 0.85, 0.0), fill_opacity=0.35, width=0.8)
        return p.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")
    finally:
        doc.close()


# --- the calls an extraction would make ------------------------------------------------


def plan_rows(doc, votes: int | None = 3, playbook=None) -> list[dict]:
    """The calls of the first round of one extraction: every unit labelled `votes` times and
    stated once, one contradiction check and one cross-reference call. All are sent together.
    The group and summary calls that follow depend on the facts found and are not listed.
    With a `playbook` only its calls are listed (and `votes` None means the playbook's own), and
    RELATE adds one call per batch of units."""
    from ..bid import relate
    from ..extract import Config, chunks

    cfg = Config()
    calls = playbook.calls if playbook is not None else ("LABEL", "STATE", "CHECK", "XREF")
    votes = votes or (playbook.votes if playbook is not None else 3)

    def pages(ids: list[str]) -> str:
        first, last = doc.anchors[ids[0]].page, doc.anchors[ids[-1]].page
        return f"{first}-{last}"

    rows = [
        {"call": f"LABEL{k}", "times": votes, "units": len(ids), "pages": pages(ids)}
        for k, ids in enumerate(chunks(doc, cfg.units_per_label_call), start=1)
    ]
    if "STATE" in calls:
        rows += [
            {"call": f"STATE{k}", "times": 1, "units": len(ids), "pages": pages(ids)}
            for k, ids in enumerate(chunks(doc, cfg.units_per_state_call), start=1)
        ]
    whole = {"times": 1, "units": len(doc.anchors), "pages": f"1-{doc.pages}"}
    rows += [{"call": c, **whole} for c in ("CHECK", "XREF") if c in calls]
    if "RELATE" in calls:
        ids = list(doc.anchors)
        rows += [
            {"call": f"RELATE{k}", "times": 1, "units": len(part), "pages": pages(part)}
            for k, part in enumerate((ids[i:i + relate.BATCH] for i in range(0, len(ids), relate.BATCH)), start=1)
        ]
    return rows
