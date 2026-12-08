"""`list_bids`: what it lists, how it filters, and how it refuses what does not fit. No model is called."""

import pytest
from chatkit import ScriptedChat
from homekit import Home, ALPHA, BETA, two_bids

from fact_extractor.chat.home.bidtool import HOME_TOOL_SPECS, list_bids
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
    assert rows["alpha"] == {"id": "alpha", "name": "Alpha", "customer": "Alpha County", "due": "2027-03-03", "status": "ready",
                             "documents": 1, "facts": 3, "open_conflicts": 0, "values_to_review": 0}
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
    assert [t["function"]["name"] for t in HOME_TOOL_SPECS] == ["list_bids"]
    assert "list_bids" not in BY_NAME
    assert "list_bids" not in [t["function"]["name"] for t in [*TOOL_SPECS, *PLAN_TOOL_SPECS]]
    props = HOME_TOOL_SPECS[0]["function"]["parameters"]["properties"]
    assert set(props) == {"names", "status", "due_before", "keys"} and "proposal.due" in HOME_TOOL_SPECS[0]["function"]["description"]
