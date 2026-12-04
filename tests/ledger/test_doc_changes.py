"""What each document changed and who said each fact of a conflict, from the effective state. Offline, no model."""

from ledger_kit import cite, make_bid

from fact_extractor.bid.manifest import BidDocument
from fact_extractor.ledger import Ledger
from fact_extractor.ledger.voices import voice

RFP, ADD, CALL, NOTES = "RFP doc", "Addendum doc", "Call doc", "Notes doc"


def doc(no, doc_id, playbook, label, **kw):
    return {"no": no, "doc_id": doc_id, "file": f"{no}.pdf", "file_name": f"{doc_id}.pdf", "playbook": playbook, "label": label,
            "status": "extracted", "confirmed": True, **kw}


DOCS = [
    doc(1, RFP, "rfp", "RFP", issue_date="2026-10-01"),
    doc(2, ADD, "change-addendum", "Addendum 1", issue_number=1, issue_date="2026-10-10"),
    doc(3, CALL, "call-transcript", "Call 29 Sep", issue_date="2026-09-29", speakers_confirmed=True,
        speakers=[{"id": "Tom", "name": "Tom Kessler", "side": "buyer", "proposed": "ours"},
                  {"id": "Marcus", "name": "Marcus Bell", "side": "ours"},
                  {"id": "Pat", "name": "Pat", "side": "", "proposed": "buyer"}]),
    doc(4, NOTES, "deal-notes", "Deal notes", issue_date="2026-09-30"),
]


def rel(kind, src, dst, rid):
    return {"id": rid, "kind": kind, "from": {"doc_id": src[0], "unit": "u", "fact_id": src[1]},
            "to": {"doc_id": dst[0], "unit": "u", "fact_id": dst[1]}, "rejected": False}


def f(fid, doc_id, doc_no, text, level=1, **kw):
    return {"fact_id": fid, "doc_id": doc_id, "run_id": "r", "category": "D", "text": text, "citations": [cite(f"p1.{fid}", 1, text)],
            "flags": kw.pop("flags", []), "status": "valid", "note": "", "conflicts": [], "doc_no": doc_no, "level": level, **kw}


def replaced(old, new_doc, new_id, kind="REPLACES"):
    """The old fact as the ladder leaves it when `new_doc`'s fact `new_id` replaces it."""
    return {**old, "flags": [*old["flags"], "replaced"], "replaced_by": new_id if kind != "REMOVES" else "",
            "relations": [rel(kind, (new_doc, new_id), (old["doc_id"], old["fact_id"]), f"r_{old['fact_id']}")]}


def kept(old, new_doc, new_id, name="Addendum 1"):
    """The old fact as the ladder leaves it when `new_doc`'s statement replaces its place but gives its key no value."""
    return {**old, "stale": f"not restated in {name}",
            "relations": [rel("REPLACES", (new_doc, new_id), (old["doc_id"], old["fact_id"]), f"r_{old['fact_id']}")]}


def bid_facts():
    due = replaced(f("f_due", RFP, 1, "Proposals are due 2026-11-20.", key="proposal.due", value="2026-11-20"), ADD, "f_due2")
    ask = kept(f("f_ask", RFP, 1, "Questions are due 2026-11-01.", key="questions.due", value="2026-11-01"), ADD, "f_ask2")
    page = replaced(f("f_pages", RFP, 1, "Proposals shall not exceed 50 pages."), ADD, "f_pages2")
    gone = replaced(f("f_demo", RFP, 1, "A demo is required."), ADD, "f_x", kind="REMOVES")
    return [
        f("f_title", RFP, 1, "RFP for a records system."),
        due, ask, page, gone,
        {**f("f_part", RFP, 1, "Demos last two hours."), "stale": "section partly replaced"},
        f("f_due2", ADD, 2, "Proposals are due 2026-12-04.", key="proposal.due", value="2026-12-04"),
        f("f_ask2", ADD, 2, "Questions must be sent in writing.", key="questions.method", value="in writing"),
        f("f_pages2", ADD, 2, "Proposals shall not exceed 40 pages."),
        {**f("f_new", ADD, 2, "Bidders must attend the site visit."), "relations": [rel("ADDS", (ADD, "f_new"), (RFP, ""), "r_add")]},
        f("f_call", CALL, 3, "The demo uses our own content.", level=2, citations=[{**cite("p3.1", 3, "demo"), "speaker": "Tom", "side": "buyer"}]),
        f("f_note", NOTES, 4, "Send the report to Neil.", level=4),
    ]


def entries(tmp_path, facts=None, conflicts=None):
    ws = Ledger(make_bid(tmp_path, bid_facts() if facts is None else facts, conflicts, documents=DOCS))
    got = ws.document_changes()
    return ws, {e["doc_no"]: e for e in got}, got


def test_one_entry_for_each_document_in_issue_order(tmp_path):
    _, by_no, got = entries(tmp_path)
    assert [e["doc_no"] for e in got] == [3, 4, 1, 2]  # by date: the call, the notes, the RFP, the addendum
    assert [e["label"] for e in got] == ["Call 29 Sep", "Deal notes", "RFP", "Addendum 1"]
    assert by_no[1]["values"] == by_no[1]["replaced"] == by_no[1]["removed"] == [] and by_no[1]["stale"] == 0


def test_a_keyed_date_that_moves_to_the_addendum(tmp_path):
    _, by_no, _ = entries(tmp_path)
    due = next(v for v in by_no[2]["values"] if v["key"] == "proposal.due")
    assert due == {"key": "proposal.due", "name": "Proposal due", "before": "2026-11-20", "after": "2026-12-04",
                   "fact_id": "f_due2"}


def test_a_keyed_fact_the_addendum_did_not_restate_is_kept(tmp_path):
    _, by_no, _ = entries(tmp_path)
    assert by_no[2]["kept"] == [{"key": "questions.due", "name": "Questions due", "value": "2026-11-01", "fact_id": "f_ask"}]
    assert all(v["key"] != "questions.due" for v in by_no[2]["values"]) and by_no[2]["replaced"][0]["fact_id"] == "f_pages"
    assert all(not by_no[n]["kept"] for n in (1, 3, 4))


def test_a_rejected_relation_does_not_keep_a_fact(tmp_path):
    facts = bid_facts()
    next(x for x in facts if x["fact_id"] == "f_ask")["relations"][0]["rejected"] = True
    _, by_no, _ = entries(tmp_path, facts)
    assert by_no[2]["kept"] == []


def test_a_fact_that_is_replaced_or_whose_relation_comes_from_another_document_is_not_kept(tmp_path):
    facts = bid_facts()
    ask = next(x for x in facts if x["fact_id"] == "f_ask")
    ask["flags"] = ["replaced"]
    _, by_no, _ = entries(tmp_path, facts)
    assert by_no[2]["kept"] == []
    ask["flags"] = []
    ask["relations"][0]["from"]["doc_id"] = CALL
    _, by_no, _ = entries(tmp_path, facts)
    assert by_no[2]["kept"] == [] and [k["fact_id"] for k in by_no[3]["kept"]] == ["f_ask"]


def test_a_fact_without_a_key_is_listed_as_replaced_and_a_removed_one_as_removed(tmp_path):
    _, by_no, _ = entries(tmp_path)
    assert by_no[2]["replaced"] == [{"fact_id": "f_pages", "text": "Proposals shall not exceed 50 pages.", "by_fact_id": "f_pages2",
                                     "by_text": "Proposals shall not exceed 40 pages."}]
    assert by_no[2]["removed"] == [{"fact_id": "f_demo", "text": "A demo is required."}]


def test_the_counts_of_stale_and_added_facts(tmp_path):
    _, by_no, _ = entries(tmp_path)
    assert (by_no[2]["stale"], by_no[2]["added"]) == (1, 1)
    assert (by_no[3]["stale"], by_no[3]["added"]) == (0, 0)


def test_a_rejected_relation_drops_out(tmp_path):
    facts = bid_facts()
    for x in facts:
        if x["fact_id"] == "f_pages":
            x["relations"][0]["rejected"] = True
    _, by_no, _ = entries(tmp_path, facts)
    assert by_no[2]["replaced"] == []


def test_a_flag_a_person_took_off_drops_out(tmp_path):
    ws, by_no, _ = entries(tmp_path)
    ws.edit_fact("f_due", {"flags": []})
    now = {e["doc_no"]: e for e in ws.document_changes()}
    assert now[2]["values"] == []


def test_the_same_value_again_is_not_a_move(tmp_path):
    facts = bid_facts()
    facts[-6]["value"] = "2026-11-20"  # f_due2 says the old date again
    _, by_no, _ = entries(tmp_path, facts)
    assert by_no[2]["values"] == []
    assert "f_due" in [r["fact_id"] for r in by_no[2]["replaced"]]


def conflict(cid, fact_ids, closed_by="", status="open"):
    return {"id": cid, "origin": "ladder", "kind": "document", "title": f"Title {cid}", "description": "", "fact_ids": fact_ids,
            "reason": "levels disagree", "doc_id": RFP, "closed_by": closed_by, "status": status,
            "options": [{"label": "Keep", "text": "", "citation": None, "changes": []}]}


def test_a_call_fact_in_a_conflict_is_raised_by_the_call_and_says_who(tmp_path):
    _, by_no, _ = entries(tmp_path, conflicts=[conflict("d:1", ["f_call", "f_title"])])
    assert by_no[3]["raised"] == [{"id": "d:1", "title": "Title d:1", "said": ["The buyer said this on Call 29 Sep (Tom)"]}]
    assert by_no[1]["raised"] == [{"id": "d:1", "title": "Title d:1", "said": []}]  # the RFP is a document, nobody says it


def test_a_conflict_a_later_document_settled_is_listed_with_that_document(tmp_path):
    _, by_no, _ = entries(tmp_path, conflicts=[conflict("d:2", ["f_due", "f_due2"], closed_by=ADD)])
    assert by_no[2]["settled"] == [{"id": "d:2", "title": "Title d:2"}]
    assert by_no[2]["raised"] == []  # settled: no longer open


# --- who said it ------------------------------------------------------------------------------


def said(fact, docs=DOCS):
    return voice(fact, [BidDocument.from_json(d) for d in docs])


def test_the_buyer_on_a_call():
    v = said(f("f1", CALL, 3, "x", level=2, citations=[{**cite("p1.1", 1, "x"), "speaker": "Tom Kessler"}]))
    assert v == {"fact_id": "f1", "doc_no": 3, "doc_label": "Call 29 Sep", "level": 2, "speaker": "Tom Kessler", "side": "buyer",
                 "said": "The buyer said this on Call 29 Sep (Tom Kessler)"}


def test_our_side_on_a_call():
    v = said(f("f1", CALL, 3, "x", level=3, citations=[{**cite("p1.1", 1, "x"), "speaker": "Marcus"}]))
    assert (v["side"], v["said"]) == ("ours", "Our side said this on Call 29 Sep (Marcus)")


def test_deal_notes():
    v = said(f("f1", NOTES, 4, "x", level=4))
    assert (v["side"], v["speaker"], v["said"]) == ("", "", "From our internal deal notes")


def test_a_speaker_with_no_confirmed_side_is_someone():
    v = said(f("f1", CALL, 3, "x", level=2, citations=[{**cite("p1.1", 1, "x"), "speaker": "Pat", "side": "buyer"}]))
    assert (v["side"], v["said"]) == ("", "Someone on Call 29 Sep said this (Pat)")  # the proposed side does not count


def test_the_sides_count_only_once_the_speakers_are_confirmed():
    v = said(f("f1", CALL, 3, "x", level=2, citations=[{**cite("p1.1", 1, "x"), "speaker": "Tom"}]), [{**DOCS[2], "speakers_confirmed": False}])
    assert v["said"] == "Someone on Call 29 Sep said this (Tom)"


def test_a_buyer_document_says_nothing():
    v = said(f("f1", RFP, 1, "x"))
    assert (v["level"], v["said"]) == (1, "")
