"""Team corrections against documents (bid/team.py, DECISIONS 7.5): which document read after a correction of the bid
team opens a conflict, and who wins by date. Pure, no model. The rows of the rule table that need the ledger are in
tests/ledger/test_team_corrections.py."""

from fact_extractor.bid import team
from fact_extractor.bid.conflicts import conflict_json
from fact_extractor.bid.manifest import BidDocument

TEAM_AT = "2026-12-05T08:30:05Z"


def doc(doc_id, label, issued, no, playbook="rfp", number=None):
    return BidDocument(no, doc_id, f"{no}_{doc_id}.pdf", f"{doc_id}.pdf", f"sha{no}", playbook=playbook, issue_date=issued,
                       issue_number=number, label=label)


RFP = doc("RFP", "RFP", "2026-10-01", 1)


def add(issued="2026-11-03", doc_id="ADD", label="Addendum 1", no=2, number=1):
    return doc(doc_id, label, issued, no, "change-addendum", number)


def keyed(fid, doc_id, value, *, key="award.date", level=1, flags=(), replaced_by=""):
    return {"fact_id": fid, "doc_id": doc_id, "category": "D", "text": f"Award {value}", "key": key, "value": value,
            "level": level, "flags": list(flags), "replaced_by": replaced_by, "relations": []}


def set_value(value="2027-01-02", key="award.date", at=TEAM_AT, source="ui", eid="c_team1"):
    return {"id": eid, "at": at, "source": source, "op": "set_value", "fact_id": None, "reason": "the buyer said so on the phone",
            "fields": {"key": key, "value": value, "kind": "decision"}, "conflict_id": None, "target": None}


# The RFP said 8 Jan; Addendum 1 replaced it with 22 Jan.
REPLACED = [keyed("f_rfp", "RFP", "2027-01-08", flags=["replaced"], replaced_by="f_add"), keyed("f_add", "ADD", "2027-01-22")]
ADDED_BEFORE = {"RFP": "2026-11-01T00:00:00Z", "ADD": "2026-12-05T08:00:00Z"}
ADDED_AFTER = {"RFP": "2026-11-01T00:00:00Z", "ADD": "2026-12-05T09:29:34Z"}


def conflicts(facts, docs, added, live=(set_value(),)):
    return [conflict_json(c) for c in team.value_conflicts(facts, list(live), docs, added=added)]


def test_the_upload_time_decides_and_the_issue_date_only_stands_in_when_no_time_was_kept():
    assert team.verdict(TEAM_AT, "2026-12-05T09:29:34Z") == "document"
    assert team.verdict(TEAM_AT, "2026-12-05T08:00:00Z") == team.verdict(TEAM_AT, TEAM_AT) == "ask"
    assert team.verdict(TEAM_AT, "2026-12-05T09:29:34Z", issue_date="2026-10-01") == "document"  # the printed date is ignored
    assert team.verdict(TEAM_AT, "", issue_date="2026-12-06") == "document"  # no time kept: the issue date
    assert team.verdict(TEAM_AT, "", issue_date="2026-12-05") == team.verdict(TEAM_AT, "", issue_date="2026-11-03") == "ask"
    assert team.verdict(TEAM_AT, "") == team.verdict(TEAM_AT, "", issue_date="next week") == "ask"
    assert team.verdict(TEAM_AT, "2026-12-06T00:00:00Z", disputed=True) == "ask"


def test_a_document_added_before_the_teams_change_asks_nothing():
    assert conflicts(REPLACED, [RFP, add()], ADDED_BEFORE) == []
    assert conflicts(REPLACED, [RFP, add()], {"RFP": "2026-11-01T00:00:00Z"}) == []  # no time kept: never weighed


def test_a_document_stating_the_teams_value_asks_nothing():
    facts = [REPLACED[0], keyed("f_add", "ADD", "2 January 2027")]
    assert conflicts(facts, [RFP, add()], ADDED_AFTER) == []


def test_a_document_silent_on_the_key_asks_nothing():
    facts = [keyed("f_rfp", "RFP", "2027-01-08"), keyed("f_add", "ADD", "2027-01-20", key="award.notice")]
    assert conflicts(facts, [RFP, add()], ADDED_AFTER) == []
    edit = {"id": "c_e", "at": TEAM_AT, "source": "ui", "op": "edit", "fact_id": "f_rfp", "fields": {"text": "Award 2027-01-09"}}
    assert team.edit_conflicts([], {"f_rfp": edit}, [RFP, add()], added=ADDED_AFTER) == []  # no statement replaces it


def test_a_document_that_loses_among_the_documents_asks_nothing():
    # the order of precedence puts the RFP first: the addendum's statement is the one replaced, by the earlier document
    lost = [keyed("f_rfp", "RFP", "2027-01-08"), keyed("f_add", "ADD", "2027-01-22", flags=["replaced"], replaced_by="f_rfp")]
    assert conflicts(lost, [RFP, add()], ADDED_AFTER) == []
    # our own notes, read after the change, are outranked by the buyer's document
    notes = doc("NOTES", "Deal notes", "2026-12-06", 3, "deal-notes")
    outranked = [keyed("f_rfp", "RFP", "2027-01-08"), keyed("f_n", "NOTES", "2027-01-15", level=4)]
    assert conflicts(outranked, [RFP, notes], {**ADDED_AFTER, "NOTES": "2026-12-06T10:00:00Z"}) == []


def test_a_document_uploaded_after_the_change_wins_whatever_its_issue_date():
    for issued in (None, "2026-12-05", "2026-11-03"):
        docs = [RFP, add(issued=issued)]
        [c] = conflicts(REPLACED, docs, ADDED_AFTER)
        assert team.by_date(c, set_value(), REPLACED, docs=docs, added=ADDED_AFTER) is True
        assert c["description"].endswith("Uploaded 2026-12-05, after the bid team's change on 2026-12-05: the document's value applies.")


def test_a_document_with_no_upload_time_falls_back_to_its_issue_date():
    docs = [RFP, add(issued="2026-12-06")]
    [c] = conflicts(REPLACED, docs, ADDED_AFTER)
    assert team.by_date(c, set_value(), REPLACED, docs=docs, added={}) is True
    docs = [RFP, add(issued="2026-12-05")]
    assert team.by_date(c, set_value(), REPLACED, docs=docs, added={}) is False


def test_the_team_conflict_says_both_values_who_when_and_why_and_its_options_carry_their_changes():
    [c] = conflicts(REPLACED, [RFP, add()], ADDED_AFTER)
    assert (c["origin"], c["kind"], c["reason"], c["doc_id"], c["fact_ids"]) == ("team", "document", "team c_team1", "ADD", ["f_add"])
    assert c["title"] == "Addendum 1 gives award date as 2027-01-22; the bid team set 2027-01-02"
    assert c["description"] == ("Addendum 1 gives the award date as 2027-01-22; the bid team set 2027-01-02. "
                                "You made the change on 2026-12-05 (the buyer said so on the phone). "
                                "Uploaded 2026-12-05, after the bid team's change on 2026-12-05: the document's value applies.")
    use, keep, ask = c["options"]
    assert (use["label"], use["text"], use["changes"]) == ("Use the document", "2027-01-22", [
        {"op": "retire", "target": "c_team1", "key": "award.date", "doc_id": "ADD", "label": "Addendum 1"}])
    assert (keep["label"], keep["text"], keep["changes"]) == ("Keep ours", "2027-01-02", [])
    assert (ask["label"], ask.get("question")) == ("Ask the buyer", True)
    [chat] = conflicts(REPLACED, [RFP, add()], ADDED_AFTER, live=[set_value(source="chat")])
    assert "The chat made the change" in chat["description"] and chat["id"] == c["id"]  # the ID is the facts and the entry's


def test_documents_that_disagree_or_overload_the_key_always_ask_and_offer_use_the_documents():
    docs = [RFP, add(issued="2026-12-06"), add("2026-12-06", "ADD2", "Addendum 2", 3, 2)]
    disagree = [*REPLACED, keyed("f_add2", "ADD2", "2027-01-29")]  # two addenda, neither replacing the other
    added = {**ADDED_AFTER, "ADD2": "2026-12-06T10:00:00Z"}
    found = conflicts(disagree, docs, added)
    assert [c["doc_id"] for c in found] == ["ADD", "ADD2"]
    for c in found:
        assert team.by_date(c, set_value(), disagree, docs=docs, added=added) is False  # uploaded later, still asks
        assert [o["label"] for o in c["options"]] == ["Use the documents", "Keep ours", "Ask the buyer"]
        assert c["options"][0]["text"] == ("The documents give more than one value: 2027-01-22 or 2027-01-29. Their own "
                                           "conflict stays open to choose between them.")
        assert c["options"][0]["changes"][0]["label"] == "the documents"  # no one document retires the team's value
    several = [REPLACED[0], keyed("f_a1", "ADD", "2027-01-22"), keyed("f_a2", "ADD", "2027-02-15")]  # one addendum, two awards
    [c] = conflicts(several, docs[:2], ADDED_AFTER)
    assert team.by_date(c, set_value(), several, docs=docs[:2], added=added) is False
    assert c["title"] == "Addendum 1 gives award date as 2027-01-22 or 2027-02-15; the bid team set 2027-01-02"
    assert [(o["label"], o["text"]) for o in c["options"][:2]] == [
        ("Use the documents", "The documents give more than one value: 2027-01-22 or 2027-02-15. The value follows the "
                              "documents, which list them as several values."), ("Keep ours", "2027-01-02")]


def test_an_edit_is_weighed_only_against_a_document_added_after_it():
    fact = {"fact_id": "f_rfp", "doc_id": "RFP", "text": "Bids are due 2026-11-20", "flags": []}
    st = {"doc_id": "ADD", "unit": "p1.4", "kind": "REPLACES", "fact_id": "f_add", "text": "Bids are now due 2026-11-27"}
    edit = {"id": "c_e", "at": TEAM_AT, "source": "chat", "op": "edit", "fact_id": "f_rfp", "fields": {"text": "Bids are due 2026-11-21"}}
    assert team.edit_conflicts([(fact, st)], {"f_rfp": edit}, [RFP, add()], added=ADDED_BEFORE) == []
    assert team.known([(fact, st)], {"f_rfp": edit}, ADDED_BEFORE) == [(fact, st)]  # replaced as usual
    [c] = [conflict_json(x) for x in team.edit_conflicts([(fact, st)], {"f_rfp": edit}, [RFP, add()], added=ADDED_AFTER)]
    assert team.known([(fact, st)], {"f_rfp": edit}, ADDED_AFTER) == []
    assert (c["origin"], c["reason"], c["doc_id"], c["fact_ids"]) == ("team", "team c_e", "ADD", ["f_rfp", "f_add"])
    assert c["title"] == "Addendum 1 replaces a fact the bid team edited: Bids are due 2026-11-21"
    assert [(o["label"], o["text"]) for o in c["options"]] == [
        ("Use the document", "Bids are now due 2026-11-27"), ("Keep ours", "Bids are due 2026-11-21"), ("Ask the buyer", "")]
    assert c["options"][0]["changes"] == [{"op": "edit", "fact_id": "f_rfp", "fields": {"flags": ["replaced"]}, "add_flag": "replaced"}]


def test_only_the_newest_live_correction_of_a_key_or_fact_counts():
    older, newer = set_value("2027-01-01", eid="c_1"), set_value("2027-01-02", eid="c_2", at="2026-12-05T09:00:00Z")
    doc_entry = {**set_value("2027-01-22", eid="c_d"), "source": "document"}  # the old rule's entry is no correction
    edit = {"id": "c_e", "op": "edit", "source": "ui", "fact_id": "f_1", "fields": {"text": "x"}, "conflict_id": None}
    chosen = {**edit, "id": "c_e2", "conflict_id": "d:1"}  # made by a choice on a conflict
    got = team.corrections([older, newer, doc_entry, edit, chosen])
    assert {k: e["id"] for k, e in got.values.items()} == {"award.date": "c_2"} and list(got.edits) == ["f_1"]
    assert team.in_view({"id": "d:x", "reason": "team c_2"}, [older, newer]) is True
    assert team.in_view({"id": "d:x", "reason": "team c_1"}, [older, newer]) is False


# --- who owns a change: the tag says, not the order of the log (DECISIONS 9.50) -----------------------


def entry(eid, op, **kw):
    return {"id": eid, "at": TEAM_AT, "source": "ui", "op": op, "fact_id": None, "fields": {}, "reason": "", "conflict_id": "k_1",
            "target": None, **kw}


def test_a_change_is_owned_by_the_answer_its_choice_tag_names_whatever_the_log_order():
    log = [entry("r1", "resolve"), entry("e1", "edit", choice="r1"), entry("r2", "resolve"), entry("late", "edit", choice="r1"),
           entry("e2", "delete", choice="r2")]
    assert team.choice_owners(log) == {"e1": "r1", "late": "r1", "e2": "r2"}  # the late one is not adopted by r2


def test_a_change_is_owned_by_the_answer_whose_run_wrote_it_and_adds_count():
    log = [entry("r1", "resolve", run="run_a"), entry("a1", "add", conflict_id=None, run="run_a"), entry("e1", "edit", run="run_b")]
    assert team.choice_owners(log) == {"a1": "r1"}  # run_b started no answer: its edit is nobody's


def test_an_untagged_change_and_other_ops_have_no_owner():
    log = [entry("r1", "resolve"), entry("e1", "edit"), entry("u1", "undo", choice="r1"), entry("s1", "set_value", choice="r1")]
    assert team.choice_owners(log) == {"s1": "r1"}


def test_the_changes_of_an_answer_that_is_not_live_are_not_in_force():
    log = [entry("r1", "resolve"), entry("a1", "add", choice="r1"), entry("e1", "edit", choice="r1"), entry("x", "undo", target="r1")]
    assert [e["id"] for e in team.in_force(log)] == []
    assert [e["id"] for e in team.in_force(log[:3])] == ["r1", "a1", "e1"]
