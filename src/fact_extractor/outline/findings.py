"""What the check finds in the draft: six checks by code (K1 to K6, run again after every change) and the findings of the model
review (run once, then kept while they still hold).

A finding is `{"id", "check", "parts", "labels", "evidence", "what", "state"}`. State: "open", then "fixed", "asked", "left" or
(set by the repair loop) never settled. A finding of check I carries an instruction of the customer (`instructions.py`): it also has
"customer": true and "words" (handed back on an outline made again, also "again": true and "earlier", what it did then), and only
the agent's calls settle it.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict

from ..domain.records import Rec, as_list, strs, text
from ..matrix.model import WHOLE
from .draft import Draft, fid
from .gather import one_line
from .prescribed import FILE_KINDS

ATTACHMENT_NAME = re.compile(r"\b[Aa]ttachments?\s+([A-Z]|\d+)\b")  # "Attachment A", "Attachments B", "attachment 3"


def code_findings(draft: Draft) -> list[Rec]:
    """K1 a proposed part among the buyer's parts, K2 a proposed part with no item, K3 a section the buyer's words point to is
    answered elsewhere, K4 a thing the buyer wants back that no part covers, K5 two proposed parts that draw on the same sections,
    K6 a proposed part whose items all come from sections that a prescribed part points to. In that order."""
    out: list[Rec] = []
    for p in draft.parts:
        if p.get("proposed"):
            out += proposed_part_findings(draft, text(p, "key"))
    return out + section_findings(draft) + returned_findings(draft) + overlap_findings(draft) + pointed_findings(draft)


def proposed_part_findings(draft: Draft, k: str) -> list[Rec]:
    """K1 and K2 of one proposed part."""
    out: list[Rec] = []
    seq = draft.seq_of(k)
    i = [text(q, "key") for q in seq].index(k)
    before = [q for q in seq[:i] if not q.get("proposed")]
    after = [q for q in seq[i + 1:] if not q.get("proposed")]
    if before and after:
        b, a = text(before[-1], "key"), text(after[0], "key")
        out.append({"id": fid("K1", [k]), "check": "K1", "parts": [k, b, a], "labels": [], "evidence": "",
                    "what": f"{draft.name(k)} is a proposed part but sits between the buyer's parts {draft.name(b)} and {draft.name(a)}"})
    if not draft.at(k):
        out.append({"id": fid("K2", [k]), "check": "K2", "parts": [k], "labels": [], "evidence": "",
                    "what": f"{draft.name(k)} is a proposed part with no item placed at it"})
    return out


def pointing_sections(draft: Draft, *, prescribed: bool = False) -> tuple[dict[str, list[str]], dict[tuple[str, str], str]]:
    """The section numbers the buyer's words of the parts point to: N -> the parts that point to it; (part, N) -> the words. With
    `prescribed`, only the buyer's parts are read, and also what a form of theirs is for (a part's purpose, a returned file's purpose
    for each part it answers)."""
    pointing: defaultdict[str, list[str]] = defaultdict(list)
    snippet: dict[tuple[str, str], str] = {}
    for k, words in _pointing_words(draft, prescribed):
        for m in re.finditer(r"\bSections?\s+(\d+(?:\.\d+)*)", words, re.I):
            n = m.group(1)
            if k not in pointing[n]:
                pointing[n].append(k)
            snippet.setdefault((k, n), m.group(0))
    return dict(pointing), snippet


def _pointing_words(draft: Draft, prescribed: bool) -> list[tuple[str, str]]:
    """(part key, words that may point to a section): the buyer's words of each part; for the buyer's parts also the purpose of a form."""
    if not prescribed:
        return [(text(p, "key"), text(p, "buyer_words")) for p in draft.parts]
    out = [(text(p, "key"), text(p, "buyer_words") + " " + (text(p, "purpose") if p.get("kind") in FILE_KINDS else ""))
           for p in draft.parts if not p.get("proposed")]
    return out + [(k, text(q, "purpose")) for q in draft.returned_files() for k in strs(q, "parts") if draft.part(k)]


def items_of_section(draft: Draft, n: str, ks: list[str]) -> list[str]:
    """The items that come from section n of a buyer document and sit at none of the parts ks (and were not moved by the repair).
    Evaluation statements are not items here: the item tools do not move them."""
    rx = re.compile(r"^" + re.escape(n) + r"(?=[.\s]|$)")
    hit = []
    for lab, info in draft.items_info.items():
        places = draft.places(lab) if lab in draft.placements else []
        if not places or lab in draft.moved or set(places) & set(ks) or draft.is_criterion(lab):
            continue
        if any(rx.match(h.strip()) for h in text(info, "heading").split("; ")):
            hit.append(lab)
    return hit


def section_findings(draft: Draft) -> list[Rec]:
    """K3: a section the buyer's words for a part point to is answered elsewhere."""
    out: list[Rec] = []
    pointing, snippet = pointing_sections(draft)
    for n, ks in pointing.items():
        hit = items_of_section(draft, n, ks)
        if not hit:
            continue
        for k in ks:
            count = Counter(p for lab in hit for p in draft.places(lab))
            where = ", ".join(f"{draft.name(p)}: {c}" for p, c in count.items())
            out.append({"id": fid("K3", [k, n]), "check": "K3", "parts": [k], "labels": as_list(hit),
                        "evidence": snippet.get((k, n), f"Section {n}"),
                        "what": f"the buyer's words for {draft.name(k)} point to Section {n}, but {len(hit)} item(s) from that section "
                                f"sit elsewhere ({where})"})
    return out


def is_covered(draft: Draft, a: Rec) -> bool:
    """Whether a thing to send back has a part (or a part it was merged into) or a returned file of that name."""
    pk = text(a, "part")
    if pk in draft.keys() or draft.gone.get(pk) in draft.keys():
        return True
    names = [text(q, "name") for q in draft.returned_files()]
    keys = [str(x).lower() for x in (a.get("ref"), a.get("what")) if x]
    return any(k in n.lower() or n.lower() in k for n in names if n for k in keys) or has_parts_named(draft, a)


def has_parts_named(draft: Draft, a: Rec) -> bool:
    """Whether every "Attachment X" the entry names (in its "what" and its "reason") is a form, attachment or table part whose title
    starts with "Attachment X". A workbook of two forms is covered when each form is a part. Nothing fuzzier than that."""
    named = {m.group(1) for field in ("what", "reason") for m in ATTACHMENT_NAME.finditer(text(a, field))}
    titles = [draft.buyer_name(p) for p in draft.parts if p.get("kind") in FILE_KINDS]
    return bool(named) and all(any(re.match(rf"attachment\s+{re.escape(n)}\b", t, re.I) for t in titles) for n in named)


def returned_findings(draft: Draft) -> list[Rec]:
    """K4: the buyer wants something sent back and no part or returned file covers it."""
    out: list[Rec] = []
    for a in draft.attachments:
        if not isinstance(a, dict) or a.get("decision") != "send back" or is_covered(draft, a):
            continue
        pk = text(a, "part")
        out.append({"id": fid("K4", [a.get("ref") or a.get("what") or ""]), "check": "K4", "parts": [pk] if pk else [], "labels": [],
                    "evidence": one_line(str(a.get("reason") or "")),
                    "what": f"the buyer wants {a.get('ref')} ({one_line(str(a.get('what') or ''))}) sent back, but no part or returned file "
                            "covers it"})
    return out


def source_headings(draft: Draft, k: str) -> list[str]:
    """The buyer's headings the items placed at part k come from, each once, in order. Evaluation statements are not items here."""
    out: list[str] = []
    for lab in draft.at(k):
        info = draft.items_info.get(lab, {})
        if draft.is_criterion(lab):
            continue
        out += [h.strip() for h in text(info, "heading").split("; ") if h.strip() and h.strip() not in out]
    return out


def overlap_findings(draft: Draft) -> list[Rec]:
    """K5: two proposed parts that both hold items and draw on the same sections: every known source heading of one is also a
    source heading of the other. A part whose items have no known heading is not compared, and neither is a proposed form, attachment
    or table: an appendix of its own is a thing the buyer wants back, not a copy of another part, so it is not merged away."""
    heads = {text(p, "key"): source_headings(draft, text(p, "key")) for p in draft.parts
             if p.get("proposed") and p.get("kind") not in FILE_KINDS}
    keys = [k for k, h in heads.items() if h]
    out: list[Rec] = []
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            sa, sb = set(heads[a]), set(heads[b])
            if sa <= sb or sb <= sa:
                shared = [h for h in heads[a] if h in sb]
                out.append({"id": fid("K5", [a, b]), "check": "K5", "parts": [a, b], "labels": [], "evidence": "; ".join(shared),
                            "what": f"{draft.name(a)} and {draft.name(b)} are both proposed and draw on the same sections of the buyer's "
                                    "documents: merge them, or move the items into the buyer's part"})
    return out


def pointed_findings(draft: Draft) -> list[Rec]:
    """K6: a proposed part whose items all come from sections that the buyer's words (or the purpose of a form) of a buyer's part
    point to. Its items belong in that part. A part whose items have no known heading is not checked."""
    pointing, snippet = pointing_sections(draft, prescribed=True)
    rx = {n: re.compile(r"^" + re.escape(n) + r"(?=[.\s]|$)") for n in pointing}
    out: list[Rec] = []
    for p in draft.parts:
        k = text(p, "key")
        heads = source_headings(draft, k) if p.get("proposed") else []
        hit = {h: next((n for n in pointing if rx[n].match(h)), "") for h in heads}
        if not heads or not all(hit.values()):
            continue
        ns = list(dict.fromkeys(hit.values()))
        owners = list(dict.fromkeys(o for n in ns for o in pointing[n]))
        words = "; ".join(snippet.get((o, n), f"Section {n}") for n in ns for o in pointing[n])
        out.append({"id": fid("K6", [k]), "check": "K6", "parts": [k, *owners], "labels": [], "evidence": words,
                    "what": f"every item of {draft.name(k)}, a proposed part, comes from sections the buyer's words point to "
                            f"({', '.join(f'Section {n}' for n in ns)}: {', '.join(draft.name(o) for o in owners)}): the items belong in the "
                            "buyer's part, not in a part of its own"})
    return out


def model_valid(draft: Draft, f: Rec) -> bool:
    """Whether a finding of the model review still holds on the draft as it is now. M3 and M4 also keep only the items it still holds for."""
    keys = draft.keys()
    parts = strs(f, "parts")
    check = f.get("check")
    if check == "M1":
        return all(k in keys for k in parts)
    if check == "M2":
        return parts[0] in keys and any(k in keys for k in parts[1:])
    if check == "M3":  # add: the item stays at frm and is also placed at to
        return add_still_holds(draft, f, parts)
    if check == "M4":  # remove: the item leaves frm; it needs another place
        return remove_still_holds(draft, f, parts)
    return False


def add_still_holds(draft: Draft, f: Rec, parts: list[str]) -> bool:
    frm, to = parts
    rem = []
    for lab in strs(f, "labels"):
        places = draft.places(lab) if lab in draft.placements else []
        if frm in places and to not in places and WHOLE not in places:
            rem.append(lab)
    f["labels"] = as_list(rem)
    return frm in draft.keys() and to in draft.keys() and bool(rem)


def remove_still_holds(draft: Draft, f: Rec, parts: list[str]) -> bool:
    frm, to = parts[0], (parts[1] if len(parts) > 1 else "")
    rem = []
    for lab in strs(f, "labels"):
        places = draft.places(lab) if lab in draft.placements else []
        if frm in places and (to or len(places) > 1):
            rem.append(lab)
    f["labels"] = as_list(rem)
    return frm in draft.keys() and (not to or to in draft.keys()) and bool(rem)


def add_model_findings(draft: Draft, found: list[Rec]) -> None:
    """Keep the findings of the model review that are new."""
    for f in found:
        i = text(f, "id")
        if i not in draft.findings:
            draft.findings[i] = {**f, "state": "open"}
            draft.model_ids.append(i)


def refresh(draft: Draft) -> None:
    """Run the code checks again and bring the findings up to date: gone ones are fixed, ones that come out again reopen. A finding of
    check I (an instruction of the customer) is never fixed or reopened here: only the agent's calls settle it."""
    cur = {text(f, "id"): f for f in code_findings(draft)}
    for i in draft.model_ids:
        if model_valid(draft, draft.findings[i]):
            cur[i] = draft.findings[i]
    for i, f in draft.findings.items():
        if i not in cur and f["state"] == "open" and f.get("check") != "I":
            f["state"] = "fixed"
    for i, f in cur.items():
        if i in draft.findings:
            update_known(draft, i, f)
        else:
            draft.findings[i] = {**f, "state": "open"}


def update_known(draft: Draft, i: str, f: Rec) -> None:
    """A finding that was seen before: reopened when it comes out again, and its text brought up to date while it is open or fixed."""
    old = draft.findings[i]
    if old["state"] == "fixed" and i not in draft.model_ids:
        old["state"] = "open"  # it comes out again
    if old["state"] in ("open", "fixed"):
        old.update({k: f[k] for k in ("what", "parts", "labels", "evidence")})


def open_findings(draft: Draft) -> list[Rec]:
    return [f for f in draft.findings.values() if f["state"] == "open"]
