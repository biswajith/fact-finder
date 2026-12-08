"""Current values (bid/keys.py): one value per key, settled in code from the facts that state it. No model call."""

from ledger_kit import cite, fact

from fact_extractor.bid import keys as K
from fact_extractor.bid.conflicts import conflict_json


def keyed(fid, key, value, level=1, doc="doc", **kw):
    return {**fact(fid, "D", f"{key} is {value}", [cite(fid, 1, value)], **kw), "key": key, "value": value,
            "level": level, "doc_id": doc}


def values_of(facts, issued=None):
    return {v["key"]: v for v in K.values(facts, issued)}


# --- same or different -------------------------------------------------------------------------


def test_two_values_are_the_same_when_they_clean_to_the_same_text_or_one_holds_the_figures_of_the_other():
    assert K.same("Three Years", "three years.") and K.same("$95,000", "$95,000 ")
    assert K.same("2024-06-10", "2024-06-10 14:00 ET")  # a shorter date is a shorter form of the dated time
    assert not K.same("2024-06-10 14:00 ET", "2024-06-10 17:00 ET")
    assert not K.same("2024-06-10", "2024-06-11")
    assert K.same("95k", "95,000") and K.same("$95,000", "95000")  # the largest numbers are equal
    assert K.same("about 95k", "96,000") and not K.same("95k", "96,000")  # "about" allows 2%
    assert not K.same("Ann Lee", "Raj Patel") and not K.same("TBD", "2024-06-10")  # no figures: not the same


# --- which stands -------------------------------------------------------------------------------


def test_each_key_has_one_current_value():
    facts = [
        keyed("f_1", "proposal.due", "2024-06-10"), keyed("f_2", "proposal.due", "2024-06-10 14:00 ET"),
        keyed("f_3", "proposal.due", "2024-06-10 17:00 ET", level=4),      # our notes: outranked
        keyed("f_4", "presentations.date", "TBD"), keyed("f_5", "presentations.date", "week of 2024-09-16", level=2),
        keyed("f_6", "module.users", "40"), keyed("f_7", "module.users", "60", level=2),   # buyer against buyer
        keyed("f_8", "buyer.contact", "Ann Lee"), keyed("f_9", "buyer.contact", "Raj Patel", level=4),  # no figures: listed
        keyed("f_10", "accounts.count", "about 95k", level=2), keyed("f_11", "accounts.count", "95,000", level=4),
    ]
    v = values_of(facts)
    assert list(v) == sorted(v)  # in key order
    assert (v["proposal.due"]["value"], v["proposal.due"]["status"]) == ("2024-06-10 14:00 ET", "auto_resolved")
    assert v["proposal.due"]["fact_ids"] == ["f_2", "f_1"] and v["proposal.due"]["other"][0]["why"] == "outranked"
    assert (v["presentations.date"]["value"], v["presentations.date"]["other"][0]["why"]) == ("week of 2024-09-16", "placeholder")
    assert (v["module.users"]["value"], v["module.users"]["status"]) == ("40", "needs_review")
    assert v["module.users"]["other"][0]["why"] == "open"
    assert (v["buyer.contact"]["status"], v["buyer.contact"]["other"][0]["why"]) == ("", "listed")
    assert v["accounts.count"]["status"] == "" and len(v["accounts.count"]["fact_ids"]) == 2
    assert (v["module.users"]["thing"], v["module.users"]["attribute"]) == ("Module", "Users")


def test_inside_a_level_the_later_document_wins_and_a_replaced_or_deleted_fact_gives_no_claim():
    facts = [keyed("f_1", "contract.term", "3 years", doc="RFP"), keyed("f_2", "contract.term", "5 years", doc="ADD1"),
             keyed("f_3", "contract.term", "9 years", doc="ADD2", flags=["replaced"])]
    got = values_of(facts, {"RFP": "2026-07-01", "ADD1": "2026-08-01", "ADD2": "2026-09-01"})["contract.term"]
    assert (got["value"], got["fact_ids"], got["status"]) == ("5 years", ["f_2"], "needs_review")  # the same level disagrees
    deleted = {**keyed("f_4", "contract.term", "7 years"), "deleted": True}
    assert values_of([facts[0], deleted])["contract.term"]["value"] == "3 years"


def test_a_value_every_source_gives_as_not_final_is_tentative():
    got = values_of([keyed("f_1", "go.live", "Q3", flags=["tentative"])])["go.live"]
    assert got["status"] == "tentative" and got["other"] == []


# --- the conflict of a key two buyer sources disagree on -----------------------------------------


def test_key_conflicts_build_a_stable_conflict_with_set_value_options_for_buyer_against_buyer_only():
    facts = [keyed("f_6", "module.users", "40"), keyed("f_7", "module.users", "60", level=2),
             keyed("f_1", "proposal.due", "2024-06-10"), keyed("f_3", "proposal.due", "2024-06-11", level=4)]
    settled = K.values(facts)
    [c] = K.key_conflicts(settled)  # only the buyer against the buyer needs a person
    assert c.origin == "key" and c.kind == "document" and c.reason == "key module.users" and c.id.startswith("d:")
    assert set(c.fact_ids) == {"f_6", "f_7"}
    assert [o.label for o in c.options] == ["The value is 40", "The value is 60", "Ask the buyer"]
    assert [list(o.changes) for o in c.options[:2]] == [
        [{"op": "set_value", "key": "module.users", "value": "40", "kind": "decision"}],
        [{"op": "set_value", "key": "module.users", "value": "60", "kind": "decision"}]]
    assert c.options[2].question and not c.options[2].changes
    assert [K.key_conflicts(K.values(list(reversed(facts))))[0].id] == [c.id]  # the order of the facts does not change the ID
    stored = conflict_json(c)
    assert (stored["origin"], stored["kind"], stored["status"]) == ("key", "document", "open")
    assert K.key_conflict(settled[1]) is None  # a value that is settled needs no one


# --- several values in one buyer document ----------------------------------------------------------


def test_a_key_one_level_1_document_gives_several_values_is_several_and_raises_no_conflict():
    facts = [keyed("f_1", "proposal.page-limit", "12 pages", doc="RFP"), keyed("f_2", "proposal.page-limit", "4 pages", doc="RFP"),
             keyed("f_3", "proposal.page-limit", "12 pages", doc="RFP")]
    got = values_of(facts)["proposal.page-limit"]
    assert (got["value"], got["status"], got["fact_ids"]) == ("", "several", [])
    assert sorted((o["value"], tuple(o["fact_ids"]), o["why"]) for o in got["other"]) == [
        ("12 pages", ("f_1", "f_3"), "several in one document"), ("4 pages", ("f_2",), "several in one document")]
    assert K.key_conflicts(K.values(facts)) == [] and K.overloaded(facts) == {"proposal.page-limit": {"RFP"}}


def test_an_overloaded_key_leaves_a_single_value_from_another_document_current_and_lists_the_rest():
    facts = [keyed("f_1", "proposal.page-limit", "12 pages", doc="RFP"), keyed("f_2", "proposal.page-limit", "4 pages", doc="RFP"),
             keyed("f_3", "proposal.page-limit", "15 pages", doc="ADD1")]
    got = values_of(facts, {"RFP": "2026-07-01", "ADD1": "2026-08-01"})["proposal.page-limit"]
    assert (got["value"], got["status"], got["fact_ids"]) == ("15 pages", "", ["f_3"])  # no rival: the RFP's values are listed
    assert sorted((o["value"], o["why"]) for o in got["other"]) == [("12 pages", "several in one document"), ("4 pages", "several in one document")]
    assert K.key_conflicts(K.values(facts)) == []


def test_several_values_from_a_call_still_compete():
    facts = [keyed("f_1", "module.users", "40", doc="RFP"), keyed("f_2", "module.users", "60", level=2, doc="CALL"),
             keyed("f_3", "module.users", "45", level=2, doc="CALL")]
    got = values_of(facts)["module.users"]
    assert (got["value"], got["status"]) == ("40", "needs_review") and K.overloaded(facts) == {}
    assert [c.reason for c in K.key_conflicts(K.values(facts))] == ["key module.users"]


def test_overloaded_needs_figures():
    facts = [keyed("f_1", "buyer.contact", "Ann Lee", doc="RFP"), keyed("f_2", "buyer.contact", "Raj Patel", doc="RFP")]
    got = values_of(facts)["buyer.contact"]
    assert (got["value"], got["status"], [o["why"] for o in got["other"]]) == ("Ann Lee", "", ["listed"])
    assert K.overloaded(facts) == {}
