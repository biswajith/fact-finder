"""Team corrections against documents, through the build and the ledger (DECISIONS 7.5): a document read after the bid
team corrected something opens a team conflict; a later issue date chooses "Use the document" once; the choice retires the
team's value, which stays in the log and the value's history. Offline, no model. The pure rows are in tests/bid/test_team.py.

Each bid is built for real from stored results: the RFP is read, the team changes something, then an addendum is read."""

from __future__ import annotations

import pytest

from fact_extractor.bid.build import build
from fact_extractor.bid.manifest import create_bid
from fact_extractor.domain.ledger import live_entries
from fact_extractor.ledger import Ledger, entries
from fact_extractor.ledger.service import MIGRATED
from fact_extractor.store import Layout, read_json, write_json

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


def test_documents_alone_ask_nothing(tmp_path, monkeypatch):
    k = Kit(tmp_path, monkeypatch)
    k.read(RFP, [said("RFP", "p1.1", "Award on 2027-01-08", "award.date", "2027-01-08")])
    k.read(addendum("2026-11-03", "2026-12-05T09:29:34Z"), [said("ADD", "p1.4", "Award moves to 2027-01-22", "award.date", "2027-01-22")],
           [replaces("p1.4", "RFP", "p1.1")])
    assert k.ledger.apply_documents() == [] and k.team() == []
    assert k.ledger.state().value("award.date")["value"] == "2027-01-22"  # the later issue wins, as before


def test_a_document_issued_after_the_teams_change_retires_the_value_with_a_notice(tmp_path, monkeypatch):
    k = award(tmp_path, monkeypatch, **LATER)
    [team] = k.entry("set_value")
    [c] = k.team()
    assert c["status"] == "open" and k.ledger.state().value("award.date")["status"] == "under_review"  # until the app chooses
    [chosen] = k.at("2026-12-07T10:00:05Z").ledger.apply_documents()
    assert chosen["id"] == c["id"] and chosen["status"] == "resolved" and chosen["resolution"]["label"] == "Use the document"
    resolve, retire = k.ledger.log()[-2:]
    assert (resolve["op"], resolve["source"], resolve["fields"], resolve["reason"]) == (
        "resolve", "document", {"option": 0, "doc_id": "ADD", "label": "Addendum 1"}, "Uploaded after the bid team's change")
    assert (retire["op"], retire["source"], retire["target"], retire["conflict_id"], retire["fact_id"], retire["fields"]) == (
        "retire", "document", team["id"], c["id"], None, {"key": "award.date", "doc_id": "ADD", "label": "Addendum 1"})
    v = k.ledger.state().value("award.date")
    assert (v["value"], v["status"], v["entry_id"], v["review"]) == ("2027-01-22", "", None, None)  # the documents' again
    row = k.ledger.corrections()[0]  # the notice in Changes: the choice the document made, and what it did
    assert (row["op"], row["source"], row["fields"]["label"], row["choice"]) == ("resolve", "document", "Addendum 1", "Use the document")
    assert row["effects"] == ["Retired the bid team's value of award.date: it follows the documents again"]
    [add] = [d for d in k.ledger.document_changes() if d["doc_id"] == "ADD"]
    assert [(x["key"], x["ours"], x["theirs"], x["status"]) for x in add["corrections"]] == [
        ("award.date", "2027-01-02", "2027-01-22", "applied")]
    assert k.ledger.apply_documents() == []  # once


def test_a_document_issued_after_the_teams_edit_replaces_the_fact_with_a_notice(tmp_path, monkeypatch):
    k = due(tmp_path, monkeypatch, **LATER)
    assert "replaced" not in k.ledger.state().get("f_RFP_p1.2")["flags"]  # held by the build, not replaced silently
    [c] = k.at("2026-12-07T10:00:05Z").ledger.apply_documents()
    f = k.ledger.state().get("f_RFP_p1.2")
    assert "replaced" in f["flags"] and f["replaced_by"] == "f_ADD_p1.5" and f["text"] == "Bids are due 2026-11-21"
    assert k.ledger.log()[-1]["op"] == "edit" and k.ledger.log()[-1]["source"] == "document"
    row = k.ledger.corrections()[0]
    assert row["source"] == "document" and row["effects"] == ["Marked “Bids are due 2026-11-21” as replaced"]
    [add] = [d for d in k.ledger.document_changes() if d["doc_id"] == "ADD"]
    assert [(x["fact_id"], x["status"]) for x in add["corrections"]] == [("f_RFP_p1.2", "applied")]


def test_the_upload_time_decides_not_the_issue_date_and_undo_restores_the_team_value(tmp_path, monkeypatch):
    k = award(tmp_path, monkeypatch)  # issued 3 Nov, uploaded 5 Dec after the team's change of that day
    [c] = k.team()
    assert c["status"] == "open" and c["doc_id"] == "ADD" and c["fact_ids"] == ["f_ADD_p1.4"]
    assert "Uploaded 2026-12-05, after the bid team's change on 2026-12-05" in c["description"]
    [chosen] = k.at("2026-12-05T09:30:00Z").ledger.apply_documents()
    assert chosen["resolution"]["label"] == "Use the document"
    assert k.ledger.state().value("award.date")["value"] == "2027-01-22"
    k.ledger.undo(k.entry("resolve", source="document")[-1]["id"])  # the revert, on the Changes page
    v = k.ledger.state().value("award.date")
    assert (v["value"], v["status"]) == ("2027-01-02", "under_review")
    assert k.ledger.apply_documents() == []  # never written again


def test_a_document_uploaded_after_the_teams_edit_replaces_the_fact_whatever_its_issue_date(tmp_path, monkeypatch):
    k = due(tmp_path, monkeypatch)  # issued 3 Nov, uploaded 5 Dec after the edit
    [c] = k.team()
    assert c["status"] == "open" and c["fact_ids"] == ["f_RFP_p1.2", "f_ADD_p1.5"]
    assert [x["id"] for x in k.at("2026-12-05T09:30:00Z").ledger.apply_documents()] == [c["id"]]


def test_an_edit_made_after_the_document_was_added_leaves_the_replacement_as_it_was(tmp_path, monkeypatch):
    k = due(tmp_path, monkeypatch, added_at="2026-12-05T08:00:00Z")  # the addendum was there before the edit
    assert k.team() == [] and "replaced" in k.ledger.state().get("f_RFP_p1.2")["flags"]


def test_keep_ours_leaves_the_team_value_decided(tmp_path, monkeypatch):
    k = award(tmp_path, monkeypatch)
    [c] = k.team()
    k.ledger.resolve(c["id"], option=1)
    v = k.ledger.state().value("award.date")
    assert (v["value"], v["status"], v["review"]) == ("2027-01-02", "decided", None)
    assert k.ledger.state().get("f_ADD_p1.4")["value_now"] == {"key": "award.date", "value": "2027-01-02", "status": "decided"}
    assert k.ledger.apply_documents() == [] and k.entry("retire") == []
    assert [x["status"] for x in k.ledger.document_changes()[1]["corrections"]] == ["kept"]


def test_ask_the_buyer_keeps_the_team_value_and_the_conflict_open_and_under_review(tmp_path, monkeypatch):
    k = award(tmp_path, monkeypatch)
    [c] = k.team()
    k.ledger.resolve(c["id"], option=2)
    v = k.ledger.state().value("award.date")
    assert (v["value"], v["status"], v["review"]) == ("2027-01-02", "under_review", c["id"]) and k.entry("retire") == []
    assert k.ledger.state().conflict(c["id"])["status"] == "open"
    assert [x["status"] for x in k.ledger.document_changes()[1]["corrections"]] == ["asked the buyer"]


@pytest.mark.parametrize("source", ["ui", "chat"])
def test_setting_the_same_value_again_under_review_is_keep_ours_with_the_reason_given(tmp_path, monkeypatch, source):
    k = award(tmp_path, monkeypatch)
    [c] = k.team()
    [team] = k.entry("set_value")
    got = k.at("2026-12-06T09:00:00Z").ledger.set_value("award.date", " 2027-01-02 ", "update", reason="we checked again",
                                                        source=source)
    assert (got["value"], got["status"], got["review"], got["kept"]) == ("2027-01-02", "decided", None, c["id"])
    assert "unchanged" not in got
    [resolve] = k.ledger.log()[-1:]  # one entry: the choice, nothing set
    assert (resolve["op"], resolve["source"], resolve["conflict_id"], resolve["fields"], resolve["reason"]) == (
        "resolve", source, c["id"], {"option": 1}, "we checked again")
    assert k.entry("set_value") == [team]
    closed = k.ledger.state().conflict(c["id"])
    assert (closed["status"], closed["resolution"]["label"]) == ("resolved", "Keep ours")
    v = k.ledger.state().value("award.date")
    assert (v["value"], v["status"], v["entry_id"]) == ("2027-01-02", "decided", team["id"])  # still the team's entry
    assert k.ledger.set_value("award.date", "2027-01-02").get("unchanged")  # once settled, the same value writes nothing


def test_a_disputed_key_offers_use_the_documents_and_its_retire_names_no_one_document(tmp_path, monkeypatch):
    k = Kit(tmp_path, monkeypatch)  # the RFP says 8 Jan; the team sets 2 Jan; Addendum 1 says 22 Jan with no link to the RFP
    k.read(RFP, [said("RFP", "p1.1", "Award on 2027-01-08", "award.date", "2027-01-08")])
    k.ledger.set_value("award.date", "2027-01-02", "decision", reason=REASON)
    k.at("2026-12-05T09:29:34Z").read(addendum("2026-11-03", "2026-12-05T09:29:34Z"),
                                      [said("ADD", "p1.4", "Award on 2027-01-22", "award.date", "2027-01-22")])
    [c] = k.team()
    assert [(o["label"], o["text"]) for o in c["options"]] == [
        ("Use the documents", "The documents give more than one value: 2027-01-22 or 2027-01-08. Their own conflict stays open "
                              "to choose between them."),
        ("Keep ours", "2027-01-02"), ("Ask the buyer", "")]
    k.ledger.resolve(c["id"], option=0)
    [retire] = k.entry("retire")
    assert retire["fields"] == {"key": "award.date", "doc_id": "ADD", "label": "the documents"}
    v = k.ledger.state().value("award.date")
    assert (v["value"], v["status"], v["earlier"][-1]["retired_by"]) == ("2027-01-22", "needs_review", "the documents")
    assert v["review"] is None and k.ledger.state().conflict(c["id"])["resolution"]["label"] == "Use the documents"


def test_an_undone_automatic_choice_asks_and_is_never_written_again(tmp_path, monkeypatch):
    k = award(tmp_path, monkeypatch, **LATER)
    [c] = k.at("2026-12-07T10:00:05Z").ledger.apply_documents()
    k.ledger.reopen(c["id"])
    assert k.ledger.state().conflict(c["id"])["status"] == "open"
    v = k.ledger.state().value("award.date")
    assert (v["value"], v["status"], v["review"]) == ("2027-01-02", "under_review", c["id"])  # the retire went with the choice
    n = len(k.ledger.log())
    assert k.ledger.apply_documents() == [] and len(k.ledger.log()) == n
    k.ledger.resolve(c["id"], option=0, source="ui")  # a person may still choose it
    k.ledger.undo(k.entry("resolve", source="ui")[-1]["id"])  # and undo that too: still never written again
    assert k.ledger.apply_documents() == [] and k.ledger.state().conflict(c["id"])["status"] == "open"


def test_undoing_the_team_change_hides_its_conflict(tmp_path, monkeypatch):
    k = award(tmp_path, monkeypatch)
    [team] = k.entry("set_value")
    k.ledger.undo(team["id"])
    assert k.team() == []
    assert k.ledger.state().value("award.date")["value"] == "2027-01-22"


def test_a_newer_team_change_hides_the_older_ones_conflict(tmp_path, monkeypatch):
    k = award(tmp_path, monkeypatch)
    k.at("2026-12-06T09:00:00Z").ledger.set_value("award.date", "2027-01-05", "decision", reason="agreed on a call")
    assert k.team() == []  # the conflict of the older change is hidden at once
    build(k.bid)
    assert k.team() == []  # the addendum came before the newer change: not weighed against it
    v = k.ledger.state().value("award.date")
    assert (v["value"], v["status"]) == ("2027-01-05", "decided")


def test_a_later_document_closes_the_earlier_documents_conflict(tmp_path, monkeypatch):
    k = award(tmp_path, monkeypatch)
    [first] = k.team()
    k.at("2026-12-06T10:00:00Z").read(addendum("2026-11-10", "2026-12-06T10:00:00Z", no=3, doc_id="ADD2", label="Addendum 2", number=2),
                                        [said("ADD2", "p1.2", "Award moves to 2027-01-29", "award.date", "2027-01-29")],
                                        [replaces("p1.2", "ADD", "p1.4")])
    closed = k.ledger.state().conflict(first["id"])
    assert (closed["status"], closed["closed_by"], closed["resolution"]["label"]) == ("resolved", "ADD2", "Settled by ADD2")
    [second] = [c for c in k.team() if c["status"] == "open"]
    assert second["doc_id"] == "ADD2" and k.ledger.state().value("award.date")["review"] == second["id"]


def test_a_later_document_that_agrees_with_the_team_closes_and_asks_nothing(tmp_path, monkeypatch):
    k = award(tmp_path, monkeypatch)
    [first] = k.team()
    k.at("2026-12-06T10:00:00Z").read(addendum("2026-11-10", "2026-12-06T10:00:00Z", no=3, doc_id="ADD2", label="Addendum 2", number=2),
                                        [said("ADD2", "p1.2", "Award on 2 January 2027", "award.date", "2027-01-02")],
                                        [replaces("p1.2", "ADD", "p1.4")])
    assert [(c["id"], c["status"], c["closed_by"]) for c in k.team()] == [(first["id"], "resolved", "ADD2")]
    assert k.ledger.state().value("award.date")["status"] == "decided"


def test_after_a_retire_a_later_document_moves_the_value(tmp_path, monkeypatch):
    k = award(tmp_path, monkeypatch, **LATER)
    k.at("2026-12-07T10:00:05Z").ledger.apply_documents()
    k.at("2026-12-09T10:00:00Z").read(addendum("2026-12-08", "2026-12-09T10:00:00Z", no=3, doc_id="ADD2", label="Addendum 2", number=2),
                                        [said("ADD2", "p1.2", "Award moves to 2027-01-29", "award.date", "2027-01-29")],
                                        [replaces("p1.2", "ADD", "p1.4")])
    assert k.ledger.apply_documents() == [] and [c["doc_id"] for c in k.team()] == ["ADD"]  # no conflict for Addendum 2
    assert [c["doc_id"] for c in read_json(k.bid.paths.conflicts) if c["origin"] == "team"] == ["ADD"]  # not even built
    v = k.ledger.state().value("award.date")
    assert (v["value"], v["status"]) == ("2027-01-29", "")  # the documents decide in issue order


def test_use_the_document_retires_and_reopen_restores(tmp_path, monkeypatch):
    k = award(tmp_path, monkeypatch)
    [c] = k.team()
    k.at("2026-12-06T09:00:00Z").ledger.resolve(c["id"], option=0)
    [retire] = k.entry("retire")
    assert (retire["source"], retire["conflict_id"]) == ("ui", c["id"])
    assert k.ledger.state().value("award.date")["value"] == "2027-01-22"
    assert [r["op"] for r in k.ledger.corrections()][:1] == ["resolve"]  # the retire is the choice's, not a row of its own
    k.ledger.reopen(c["id"])
    v = k.ledger.state().value("award.date")
    assert (v["value"], v["status"], v["review"]) == ("2027-01-02", "under_review", c["id"])


def test_a_retired_team_value_keeps_its_entry_and_shows_in_earlier(tmp_path, monkeypatch):
    k = award(tmp_path, monkeypatch, **LATER)
    [team] = k.entry("set_value")
    k.at("2026-12-07T10:00:05Z").ledger.apply_documents()
    assert team in live_entries(k.ledger.log())
    assert (team["source"], team["at"], team["reason"]) == ("ui", TEAM_AT, REASON)
    v = k.ledger.state().value("award.date")
    assert v["earlier"][-1] == {"value": "2027-01-02", "replaced_at": "2026-12-07T10:00:05Z", "status": "decided",
                                "entry_id": team["id"], "source": "ui", "at": TEAM_AT, "reason": REASON, "retired_by": "Addendum 1"}
    row = next(r for r in k.ledger.corrections() if r["id"] == team["id"])
    assert row["op"] == "set_value" and not row["undone"]
    k.at("2026-12-08T09:00:00Z").ledger.set_value("award.date", "2027-01-03", "decision")  # set again: the documents' value goes too
    assert k.ledger.state().value("award.date")["earlier"][-1] == {
        "value": "2027-01-22", "replaced_at": "2026-12-08T09:00:00Z", "status": "from the documents", "entry_id": None,
        "source": "", "at": "", "reason": "", "retired_by": ""}


@pytest.mark.parametrize("issued, after", [("2026-12-07", "2027-01-22"), ("2026-11-03", "2027-01-22")])
def test_old_automatic_document_entries_are_migrated_once(tmp_path, monkeypatch, issued, after):
    k = award(tmp_path, monkeypatch, issued=issued, added_at="2026-12-07T10:00:00Z")
    old = entries.make("set_value", "document", reason="Replaced by Addendum 1, added after the bid team's change",
                       fields={"key": "award.date", "value": "2027-01-22", "kind": "update", "doc_id": "ADD", "label": "Addendum 1"})
    k.ledger._append([old])
    k.at("2026-12-07T10:00:05Z").ledger.apply_documents()
    [undo] = k.entry("undo", target=old["id"])
    assert (undo["source"], undo["reason"]) == ("document", MIGRATED)
    v = k.ledger.state().value("award.date")
    assert v["value"] == after and v["status"] == ""
    n = len(k.ledger.log())
    k.ledger.apply_documents()
    assert len(k.ledger.log()) == n  # once


def test_an_old_document_entry_the_team_undid_becomes_keep_ours(tmp_path, monkeypatch):
    k = award(tmp_path, monkeypatch, added_at="2026-12-07T10:00:00Z")
    old = entries.make("set_value", "document", reason="Replaced by Addendum 1, added after the bid team's change",
                       fields={"key": "award.date", "value": "2027-01-22", "kind": "update", "doc_id": "ADD", "label": "Addendum 1"})
    k.ledger._append([old])
    k.ledger.undo(old["id"], source="chat")  # "keep ours", under the old rule
    k.ledger.apply_documents()
    [c] = k.team()
    assert c["status"] == "resolved" and c["resolution"]["label"] == "Keep ours"
    [resolve] = k.entry("resolve")
    assert resolve["source"] == "chat"
    n = len(k.ledger.log())
    k.ledger.apply_documents()
    assert len(k.ledger.log()) == n and k.ledger.state().value("award.date")["status"] == "decided"
