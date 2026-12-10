"""The team-corrections test bids: documents read one at a time into a bid, with the log's clock in the test's hands.
Shared by the ledger, api and chat tests."""

from __future__ import annotations

from fact_extractor.bid.build import build
from fact_extractor.bid.manifest import create_bid
from fact_extractor.ledger import Ledger, entries
from fact_extractor.store import Layout, write_json

TEAM_AT = "2026-12-05T08:30:05Z"
REASON = "the buyer said so on the phone"


def doc_entry(no, doc_id, label, issued, added_at, playbook="change-addendum", number=None):
    return {"no": no, "doc_id": doc_id, "file": f"{no}_{doc_id}.pdf", "file_name": f"{doc_id}.pdf", "sha256": f"sha{no}",
            "playbook": playbook, "label": label, "issue_date": issued, "issue_number": number, "added_at": added_at,
            "result": "r1", "status": "extracted", "confirmed": True}


def said(doc_id, unit, text, key="", value=""):
    """A stored fact of a document, coded from one unit."""
    return {"fact_id": f"f_{doc_id}_{unit}", "category": "D", "text": text, "source_text": text, "flags": [], "status": "valid",
            "citations": [{"id": unit, "page": 1, "page_label": "1", "section": "Schedule", "text": text}], "key": key, "value": value}


def replaces(unit, doc_id, target):
    return {"unit": unit, "kind": "REPLACES", "targets": [{"doc_id": doc_id, "unit": target}]}


class Kit:
    """A bid whose documents are read one at a time, with the log's clock in the test's hands."""

    def __init__(self, tmp_path, monkeypatch):
        self.bid = create_bid(Layout(tmp_path / "runs"), "Award")
        self.ledger = Ledger(self.bid)
        self.clock = [TEAM_AT]
        monkeypatch.setattr(entries, "now", lambda: self.clock[0])

    def read(self, entry, facts, rows=()):
        """A document read into the bid: its stored result, its manifest entry, and the bid built again."""
        paths = self.bid.layout.result(entry["doc_id"], "r1")
        write_json(paths.facts, facts)
        write_json(paths.units, [{"id": f["citations"][0]["id"], "kind": "paragraph", "side": "", "text": f["text"]} for f in facts])
        write_json(paths.relations, {"units": list(rows)})
        manifest = self.bid.manifest().to_json()
        manifest["documents"] = [*manifest["documents"], entry]
        write_json(self.bid.paths.manifest, manifest)
        build(self.bid)

    def at(self, when):
        self.clock[0] = when
        return self

    def team(self):
        return [c for c in self.ledger.state().conflicts if c["origin"] == "team"]

    def entry(self, op, **match):
        return [e for e in self.ledger.log() if e["op"] == op and all(e.get(k) == v for k, v in match.items())]


RFP = doc_entry(1, "RFP", "RFP", "2026-10-01", "2026-11-01T00:00:00Z", playbook="rfp")


def addendum(issued, added_at, *, no=2, doc_id="ADD", label="Addendum 1", number=1):
    return doc_entry(no, doc_id, label, issued, added_at, number=number)


def award(tmp_path, monkeypatch, *, issued="2026-11-03", added_at="2026-12-05T09:29:34Z", value="2027-01-22"):
    """The RFP gives the award as 8 Jan; the team sets it to 2 Jan at 08:30:05 on 5 Dec; then Addendum 1 (issued `issued`,
    added `added_at`) replaces the RFP's sentence with `value`."""
    k = Kit(tmp_path, monkeypatch)
    k.read(RFP, [said("RFP", "p1.1", "Award on 2027-01-08", "award.date", "2027-01-08")])
    k.ledger.set_value("award.date", "2027-01-02", "decision", reason=REASON)
    k.at(added_at).read(addendum(issued, added_at), [said("ADD", "p1.4", f"Award moves to {value}", "award.date", value)],
                         [replaces("p1.4", "RFP", "p1.1")])
    return k


def due(tmp_path, monkeypatch, *, issued="2026-11-03", added_at="2026-12-05T09:29:34Z"):
    """The RFP says bids are due 20 Nov; the team edits that fact to 21 Nov; then Addendum 1 replaces the sentence."""
    k = Kit(tmp_path, monkeypatch)
    k.read(RFP, [said("RFP", "p1.2", "Bids are due 2026-11-20")])
    k.ledger.edit_fact("f_RFP_p1.2", {"text": "Bids are due 2026-11-21"}, "the buyer's email moved it", source="chat")
    k.at(added_at).read(addendum(issued, added_at), [said("ADD", "p1.5", "Bids are now due 2026-11-27")],
                         [replaces("p1.5", "RFP", "p1.2")])
    return k


LATER = {"issued": "2026-12-07", "added_at": "2026-12-07T10:00:00Z"}
