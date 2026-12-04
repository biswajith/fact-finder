"""Test-only: a small made-up bid, `harbor`, with the stored result of each of its three documents written by hand, so building
it calls no model (never imported from `src/`).

    Tidewater Port Authority (a made-up port authority)
    1  RFP TPA-27-014, issued 2027-02-01: a schedule (questions, proposals, demonstrations, award, go-live) and requirements
    2  Addendum No. 1, issued 2027-02-24: Q&A and a revised schedule that replaces the RFP's schedule section. It moves the
       proposals due date and the demonstration date, replaces the references requirement, removes the printed-copies
       requirement, states go-live has not moved, and gives the RFP's questions-due fact no new date (the section's
       replacing sentence has no key, so after the build that fact is kept, "not restated in Addendum 1")
    3  A clarification call, 2027-03-02, speakers confirmed (the buyer's Priya Raman, our side's Jonas Weiss and Mei Tan):
       Priya gives a shorter contract term than the RFP, so the build raises a "levels disagree" conflict

`install(runs)` writes the bid and its three results into a runs folder in the layout `store/layout.py` describes (the
results' index is added to, never replaced); `build(Bid(Layout(runs), "harbor"))` then derives the facts and conflicts.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from fact_extractor.store import Layout

BID = "harbor"
RFP = "TPA-27-014 RFP - Berth Scheduling and Gate Management"
ADD = "TPA-27-014 Addendum No. 1"
CALL = "2027-03-02 Tidewater Clarification Call Transcript"
PRIYA, JONAS, MEI = "Priya Raman", "Jonas Weiss", "Mei Tan"

# (unit, kind, speaker, text, label, "key=value", what the fact says when it is not the unit's words)
H, S = "heading", "sentence"
RFP_UNITS = [
    ("p1.1", S, "", "Tidewater Port Authority | RFP TPA-27-014", "B", "solicitation.number=TPA-27-014"),
    ("p1.h1", H, "", "1. Introduction", "-", ""),
    ("p1.2", S, "", "The Tidewater Port Authority is requesting proposals for a berth scheduling and gate management system for its container terminal.", "B", ""),
    ("p1.h2", H, "", "2. Procurement Schedule", "-", ""),
    ("p1.3", S, "", "Questions from proposers are due 2027-02-19 at 4:00 pm PT.", "D", "questions.due=2027-02-19 16:00 PT"),
    ("p1.4", S, "", "Proposals are due 2027-03-12 at 2:00 pm PT.", "D", "proposal.due=2027-03-12 14:00 PT"),
    ("p1.5", S, "", "Shortlisted proposers will be invited to demonstrate on 2027-03-30.", "D", "demonstrations.date=2027-03-30"),
    ("p1.6", S, "", "The Authority expects to award the contract on 2027-04-16.", "D", "award.date=2027-04-16"),
    ("p1.7", S, "", "Go-live is required by 2027-09-30.", "D", "go-live.date=2027-09-30"),
    ("p1.h3", H, "", "3. Requirements", "-", ""),
    ("p1.8", S, "", "The system must integrate with the Authority's gate OCR cameras.", "R", ""),
    ("p1.9", S, "", "Proposers must provide three customer references, each from a container terminal.", "R", ""),
    ("p1.10", S, "", "Proposers must submit five printed copies of the proposal in addition to the electronic copy.", "S", ""),
    ("p1.h4", H, "", "4. Contract", "-", ""),
    ("p1.11", S, "", "The initial contract term is three years, with two one-year renewal options.", "R", ""),
]
ADD_UNITS = [
    ("p1.1", S, "", "RFP TPA-27-014 | Addendum No. 1", "B", "solicitation.number=TPA-27-014"),
    ("p1.h1", H, "", "TIDEWATER PORT AUTHORITY", "-", ""),
    ("p1.2", S, "", "Procurement Office", "B", ""),
    ("p1.h2", H, "", "ADDENDUM NO. 1", "-", ""),
    ("p1.3", S, "", "RFP TPA-27-014, Berth Scheduling and Gate Management System. Issue date: February 24, 2027", "B", "solicitation.number=TPA-27-014"),
    ("p1.4", S, "", "This addendum amends RFP TPA-27-014 and answers the written questions received from proposers.", "B", ""),
    ("p1.5", S, "", "Addendum No. 1 forms part of the RFP and governs where the two differ.", "B", ""),
    ("p1.h3", H, "", "1. Revised Procurement Schedule", "-", ""),
    ("p1.6", S, "", "The revised schedule below replaces Section 2, Procurement Schedule, of the RFP. The question period has closed and no further questions will be accepted.", "D", ""),
    ("p1.7", S, "", "Proposals are due 2027-03-19 at 2:00 pm PT.", "D", "proposal.due=2027-03-19 14:00 PT"),
    ("p1.8", S, "", "Shortlisted proposers will be invited to demonstrate on 2027-04-07.", "D", "demonstrations.date=2027-04-07"),
    ("p1.9", S, "", "The Authority expects to award the contract on 2027-04-16.", "D", "award.date=2027-04-16"),
    ("p1.10", S, "", "Go-live has not moved and remains 2027-09-30.", "D", "go-live.date=2027-09-30"),
    ("p1.h4", H, "", "2. Questions and Answers", "-", ""),
    ("p1.11", S, "", "Question 1: Does the Authority still require printed copies of the proposal?", "-", ""),
    ("p1.12", S, "", "No. Printed copies are no longer required; submit the proposal electronically through the procurement portal only.", "S", ""),
    ("p1.13", S, "", "Question 2: Must all three customer references be container terminals?", "-", ""),
    ("p1.14", S, "", "No. Two customer references are required, and at least one must be a container terminal operator.", "R", ""),
    ("p1.15", S, "", "Question 3: Will the Authority share the specifications of its gate cameras?", "-", ""),
    ("p1.16", S, "", "Yes. The camera specifications will be shared with shortlisted proposers under a non-disclosure agreement.", "R", ""),
    ("p1.17", S, "", "All other terms of RFP TPA-27-014 remain unchanged.", "B", ""),
    ("p1.18", S, "", "This addendum is signed by Dana Okafor, Sourcing Manager, Procurement Office, Tidewater Port Authority.", "B", "buyer.contact=Dana Okafor"),
]
CALL_UNITS = [
    ("p1.1", S, "", "Call: Tidewater Port Authority, berth scheduling system, clarification call", "B", ""),
    ("p1.2", S, "", "Date: Tuesday, March 2, 2027, 10:00 AM - 10:20 AM PT", "-", ""),
    ("p1.3", S, JONAS, "Thanks for making time, Priya. We want to be sure we have the contract shape right before we price.", "-", ""),
    ("p1.4", S, PRIYA, "Of course, go ahead.", "-", ""),
    ("p1.5", S, JONAS, "The RFP says three years with two one-year renewals. Is that firm?", "-", ""),
    ("p1.6", S, PRIYA, "Honestly, no. Our board has only funded two years, so plan on a two-year initial term with a single one-year option.", "R", "",
     "The initial contract term is two years, with a single one-year option."),
    ("p1.7", S, MEI, "That changes how we phase the rollout. Would the gate cameras go live first?", "-", ""),
    ("p1.8", S, PRIYA, "Yes, gates first, then berth scheduling. The cameras are all the same model.", "R", "",
     "The gate cameras go live first, then berth scheduling; all the cameras are the same model."),
    ("p1.9", S, JONAS, "Understood. We will send our pricing assumptions after the demonstrations.", "-", ""),
    ("p1.10", S, PRIYA, "Sounds good. Dana will send anything formal.", "-", ""),
]
# (unit, kind, [(document, unit)]): what each later document does to the earlier ones
ADD_RELATIONS = [
    ("p1.6", "REPLACES", [(RFP, "p1.h2")]),  # the whole schedule section: its facts are replaced by this sentence, which has no key
    ("p1.7", "REPLACES", [(RFP, "p1.4")]),
    ("p1.8", "REPLACES", [(RFP, "p1.5")]),
    ("p1.9", "CONFIRMS", [(RFP, "p1.6")]),
    ("p1.10", "CONFIRMS", [(RFP, "p1.7")]),
    ("p1.12", "REMOVES", [(RFP, "p1.10")]),
    ("p1.14", "REPLACES", [(RFP, "p1.9")]),
    ("p1.16", "ADDS", []),
]
CALL_RELATIONS = [("p1.6", "DISAGREES", [(RFP, "p1.11")])]

DOCS = [  # no, doc_id, file name, playbook, issue number, issue date, read at, units, relations
    (1, RFP, "TPA-27-014 RFP.txt", "rfp", None, "2027-02-01", "2027-02-01T09:00:00+00:00", RFP_UNITS, []),
    (2, ADD, "TPA-27-014 Addendum No. 1.txt", "change-addendum", 1, "2027-02-24", "2027-02-24T09:00:00+00:00", ADD_UNITS, ADD_RELATIONS),
    (3, CALL, "2027-03-02 Tidewater Clarification Call Transcript.txt", "call-transcript", None, "2027-03-02", "2027-03-02T11:00:00+00:00", CALL_UNITS, CALL_RELATIONS),
]
SPEAKERS = [(PRIYA, "buyer", "Tidewater Port Authority", "Terminal operations manager"),
            (JONAS, "ours", "Anchorline Software", "Bid manager"), (MEI, "ours", "Anchorline Software", "Solutions architect")]


def fact_id(doc_id: str, unit: str) -> str:
    return "f_" + hashlib.sha1(f"{doc_id}|{unit}".encode()).hexdigest()[:10]


def _write(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _section(units: list[tuple], i: int) -> str:
    return next((u[3] for u in reversed(units[: i + 1]) if u[1] == H), "")


def _result(doc_id: str, playbook: str, read: str, units: list[tuple], relations: list[tuple], source: str, run_id: str) -> dict[str, Any]:
    call = playbook == "call-transcript"
    side = {s[0]: s[1] for s in SPEAKERS}
    rows, labels, facts = [], [], []
    for i, (uid, kind, who, text, label, kv, *said) in enumerate(units):
        sec, page = _section(units, i), {"page": 1, "page_label": "0" if call else "1"}
        key, _, value = kv.partition("=")
        row = {"id": uid, **page, "section": sec, "text": text, "kind": kind, "bbox": None, "speaker": who, "side": side.get(who, "")}
        rows.append(row)
        votes = [label] * 3
        labels.append({"id": uid, "page": page["page_label"], "section": sec, "text": text, "label": label, "also": None, "flags": [],
                       "votes": votes, "key": key, "value": value, "key_votes": [key] * 3, "speaker": row["speaker"], "side": row["side"]})
        if label == "-":
            continue
        cite = {"doc_id": doc_id, "id": uid, **page, "section": sec, "text": text, "bbox": None}
        if call:
            cite |= {"speaker": who, "side": row["side"]}
        facts.append({"fact_id": fact_id(doc_id, uid), "deal_id": BID, "doc_id": doc_id, "run_id": run_id, "category": label, "also": None,
                      "text": said[0] if said else text, "text_from": "model" if said else "rfp", "source_text": text, "citations": [cite],
                      "unresolved_ids": [], "flags": [], "note": "", "status": "valid", "votes": votes, "agreement": "3/3", "key": key,
                      "value": value, "key_votes": [key] * 3, "origin": "LABEL", "playbook": playbook, "problems": [], "conflicts": [],
                      "group_id": "", "group_kind": "", "group_title": "", "level": 3 if call else 1})
    against = [d[1] for d in DOCS if d[1] != doc_id and d[5] < next(x[5] for x in DOCS if x[1] == doc_id)]
    rel = {"playbook": f"{playbook}@1", "against": against, "units": [
        {"unit": u, "kind": k, "targets": [{"doc_id": d, "unit": t} for d, t in ts], "candidates": [{"doc_id": d, "unit": t} for d, t in ts],
         "votes": [k]} for u, k, ts in relations], "incomplete": [], "held_refs": [], "ref_units": []}
    report = {"pipeline": "hand", "run_id": run_id, "deal_id": BID, "doc_id": doc_id, "pages": 1, "ids": len(rows), "facts": len(facts),
              "by_status": {"valid": len(facts)}}
    sha = hashlib.sha256(source.encode()).hexdigest()
    meta = {"deal_id": BID, "run_id": run_id, "facts": len(facts), "pages": 1, "playbook": f"{playbook}@1", "doc_id": doc_id, "sha256": sha,
            "version": f"hand/{playbook}@1", "created": read}
    return {"units": rows, "labels": labels, "facts": facts, "relations": rel, "report": report, "meta": meta, "sha": sha}


def install(runs: Path) -> None:
    """Write the bid `harbor` and its three results under `runs`, and add them to `_docs/index.json`."""
    layout = Layout(Path(runs))
    bid = layout.bid(BID).folder
    index_path = layout.index
    index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.is_file() else {"version": 1, "results": []}
    documents = []
    for no, doc_id, file_name, playbook, number, issued, read, units, relations in DOCS:
        call = playbook == "call-transcript"
        source = "\n".join(f"{u[2]}: {u[3]}" if u[2] else u[3] for u in units) + "\n"
        run_id = f"run_harbor_{no}"
        result_id = f"res_harbor_{no}"
        r = _result(doc_id, playbook, read, units, relations, source, run_id)
        folder = layout.result(doc_id, result_id).folder
        for name in ("units", "labels", "facts", "relations", "report"):
            _write(folder / f"{name}.json", r[name])
        _write(folder / "meta.json", {**r["meta"], "source_name": file_name, "source_file": "source.txt"})
        (folder / "source.txt").write_text(source, encoding="utf-8")
        stored = f"{no}_{file_name.replace(' ', '_')}"
        (bid / "files").mkdir(parents=True, exist_ok=True)
        (bid / "files" / stored).write_text(source, encoding="utf-8")
        index["results"].append({"doc_id": doc_id, "sha256": r["sha"], "version": r["meta"]["version"], "result_id": result_id, "created": read})
        speakers = [{"id": n, "name": n, "side": side, "proposed": side, "why": "hand-written fixture", "organisation": org, "title": title,
                     "note": "", "acts_for": ""} for n, side, org, title in SPEAKERS] if call else []
        documents.append({
            "no": no, "doc_id": doc_id, "file": stored, "file_name": file_name, "sha256": r["sha"], "pages": 1,
            "proposed": {"playbook": playbook, "issue_number": number, "issue_date": issued, "by": "model", "checked": True},
            "playbook": playbook, "issue_number": number, "issue_date": issued, "confirmed": True, "previous": None,
            "speakers": speakers, "speakers_confirmed": call, "voices": {u[0]: u[2] for u in units if u[2]} if call else None,
            "result": result_id, "status": "extracted", "error": "", "label": ""})
    _write(index_path, index)
    _write(bid / "bid.json", {"bid_id": BID, "name": "Harbor", "deal_id": BID, "created": "2027-02-01T08:00:00+00:00",
                              "customer": "Tidewater Port Authority", "due": "2027-03-19", "team": [], "precedence": None, "documents": documents})
