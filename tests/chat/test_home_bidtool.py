"""`list_bids`: what it lists, how it filters, and how it refuses what does not fit. No model is called."""

from datetime import date

import pytest
from chatkit import ScriptedChat
from homekit import Home, ALPHA, BETA, two_bids

from fact_extractor.chat.home.bidtool import LIST_BIDS_SPEC, list_bids
from fact_extractor.chat.home.portfolio import HOME_TOOL_SPECS
from fact_extractor.chat.tools import BY_NAME, PLAN_TOOL_SPECS, TOOL_SPECS


def home3(tmp_path):
    return Home(tmp_path, ScriptedChat(), {"Alpha": (ALPHA, {"customer": "Alpha County", "due": "2027-03-03"}),
                                           "Beta": (BETA, {"customer": "Beta City", "due": "2027-05-10"}),
                                           "Gamma": ([], {"customer": "Gamma", "due": None, "documents": 2})})


def test_every_bid_is_listed_with_what_is_known_without_reading(tmp_path):
    h = home3(tmp_path)
    h.reading_ids.add("gamma")
    got = list_bids(h.agent, {})
    rows = {r["id"]: r for r in got["bids"]}
    assert set(rows) == {"alpha", "beta", "gamma"}
    assert rows["alpha"] == {"id": "alpha", "name": "Alpha", "customer": "Alpha County", "due": "2027-03-03", "due_source": "details",
                             "due_fact_ids": [], "status": "ready", "documents": 1, "facts": 3, "open_conflicts": 0, "values_to_review": 0}
    assert rows["gamma"]["status"] == "reading" and "open_conflicts" not in rows["gamma"]


def test_filters_by_name_status_and_due_date(tmp_path):
    h = home3(tmp_path)
    assert [r["id"] for r in list_bids(h.agent, {"names": ["ALP"]})["bids"]] == ["alpha"]
    assert [r["id"] for r in list_bids(h.agent, {"status": "documents"})["bids"]] == ["gamma"]
    assert [r["id"] for r in list_bids(h.agent, {"due_before": "2027-04-01"})["bids"]] == ["alpha"]  # no due date: left out
    got = list_bids(h.agent, {"names": ["alpha", "zed"]})
    assert [r["id"] for r in got["bids"]] == ["alpha"] and got["no_match"] == ["zed"]


def test_the_keys_asked_for_come_with_their_fact_ids(tmp_path):
    h = home3(tmp_path)
    got = list_bids(h.agent, {"keys": ["proposal.due", "budget.amount"]})
    alpha = next(r for r in got["bids"] if r["id"] == "alpha")
    assert alpha["values"] == [{"key": "proposal.due", "value": "2027-03-03", "status": "", "fact_ids": ["f_a2"]}]  # no budget: left out
    assert "values" not in next(r for r in got["bids"] if r["id"] == "gamma")


@pytest.mark.parametrize("args, said", [
    ({"status": "done"}, r"status: .*done is not allowed.*one of: reading, ready, documents"),
    ({"keys": ["proposal.due", "colour.of-sky"]}, r"keys: .*colour\.of-sky is not allowed.*one of: solicitation\.number"),
    ({"due_before": "March 3"}, r"due_before: .*YYYY-MM-DD"),
    ({"due_before": "2027-02-30"}, r"due_before: .*not a date.*YYYY-MM-DD"),
    ({"names": []}, r"names: .*"),
    ({"names": "alpha"}, r"names: .*"),
    ({"colour": "red"}, r"unknown argument colour; the arguments are: names, status, due_before, keys"),
])
def test_arguments_that_do_not_fit_are_refused_and_say_what_to_send(tmp_path, args, said):
    got = list_bids(two_bids(tmp_path, ScriptedChat()).agent, args)
    assert list(got) == ["error"] and got["error"].startswith("bad arguments: ")
    import re
    assert re.search(said, got["error"]), got["error"]


def test_the_tool_is_offered_only_to_the_bids_page_chat():
    assert [t["function"]["name"] for t in HOME_TOOL_SPECS] == ["list_bids", "get_company_rules"]
    assert "list_bids" not in BY_NAME
    assert "list_bids" not in [t["function"]["name"] for t in [*TOOL_SPECS, *PLAN_TOOL_SPECS]]
    props = LIST_BIDS_SPEC["function"]["parameters"]["properties"]
    assert set(props) == {"names", "status", "due_before", "keys"} and "proposal.due" in LIST_BIDS_SPEC["function"]["description"]


def undated(tmp_path):
    """Alpha's due date was typed; Beta's was not, so it comes from the documents; Gamma has none."""
    return Home(tmp_path, ScriptedChat(), {"Alpha": (ALPHA, {"customer": "A", "due": "2027-03-03"}),
                                           "Beta": (BETA, {"customer": "B", "due": None}), "Gamma": ([], {"customer": "G", "due": None})})


def test_a_bid_with_no_typed_date_takes_its_due_date_from_the_documents_and_says_so(tmp_path):
    rows = {r["id"]: r for r in list_bids(undated(tmp_path).agent, {})["bids"]}
    assert (rows["beta"]["due"], rows["beta"]["due_source"], rows["beta"]["due_fact_ids"]) == ("2027-05-10", "documents", ["f_b2"])
    assert (rows["alpha"]["due_source"], rows["alpha"]["due_fact_ids"]) == ("details", [])
    assert (rows["gamma"]["due"], rows["gamma"]["due_source"], rows["gamma"]["due_fact_ids"]) == (None, None, [])


def test_due_before_uses_the_same_date_the_row_shows(tmp_path):
    h = undated(tmp_path)
    assert [r["id"] for r in list_bids(h.agent, {"due_before": "2027-06-01"})["bids"]] == ["alpha", "beta"]
    assert [r["id"] for r in list_bids(h.agent, {"due_before": "2027-05-10"})["bids"]] == ["alpha"]  # before, not on


def test_the_result_gives_today_and_it_can_be_set(tmp_path):
    h = undated(tmp_path)
    assert list_bids(h.agent, {}, today=date(2027, 2, 1))["today"] == "2027-02-01"
    assert list_bids(h.agent, {})["today"] == date.today().isoformat()


def test_the_due_facts_of_a_row_are_citable_in_the_answer(tmp_path):
    from fact_extractor.chat.home.portfolio import fact_ids_by_bid
    got = list_bids(undated(tmp_path).agent, {"names": ["beta"]})
    assert fact_ids_by_bid(got) == {"beta": {"f_b2"}}
