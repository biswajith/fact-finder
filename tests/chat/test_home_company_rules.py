"""`get_company_rules` in the Bids-page chat: the rules with the bids that have an open card for each, and how the chat dispatches by tool name."""

import json

from chatkit import ScriptedChat, call
from homekit import ALPHA, Home
from rulekit import add_rules, card_conflicts, card_facts

from fact_extractor.bid.manifest import Bid
from fact_extractor.chat.home.ruletool import get_company_rules
from fact_extractor.chat.errors import ToolError
from fact_extractor.chat.home import home_chat
from fact_extractor.ledger.entries import Remark
from fact_extractor.store import write_json

import pytest


def home(tmp_path, model=None) -> Home:
    """Alpha has a company-rule conflict for r1 and r2; Beta one for r1; Gamma none."""
    h = Home(tmp_path, model or ScriptedChat(), {"Alpha": (card_facts(("r1", "r2")), {"customer": "A"}),
                                                  "Beta": (card_facts(("r1",)), {"customer": "B"}), "Gamma": (ALPHA, {"customer": "G"})})
    book = add_rules(h.layout)
    for name, only in (("alpha", ("r1", "r2")), ("beta", ("r1",))):
        write_json(Bid(h.layout, name).paths.conflicts, card_conflicts(book, only))
    return h


def test_each_rule_lists_the_bids_with_an_open_card_for_it(tmp_path):
    h = home(tmp_path)
    got = get_company_rules(h.agent, {})
    assert [r["id"] for r in got["rules"]] == ["r1", "r2", "r3"]
    price, liability, escrow = got["rules"]
    assert [(b["bid_id"], b["bid_name"], b["title"]) for b in price["bids"]] == [
        ("alpha", "Alpha", "Prices valid for 120 days; our rule: prices valid for 90 days"), ("beta", "Beta", "Prices valid for 120 days; our rule: prices valid for 90 days")]
    assert all(b["conflict_id"] for b in price["bids"])
    assert [b["bid_id"] for b in liability["bids"]] == ["alpha"] and escrow["bids"] == []
    assert price["approver"] == "VP of Sales" and escrow["no_exceptions"] is True


def test_an_answered_card_is_no_longer_listed_and_one_the_buyer_was_asked_about_says_so(tmp_path):
    h = home(tmp_path)
    ledger = h.ledger_of("alpha")
    cards = {c["rule"]["id"]: c["id"] for c in ledger.state().conflicts}
    ledger.resolve(cards["r1"], None, "", options=[0], source="ui", remark=Remark(acting_as="VP of Sales"))
    ledger.resolve(cards["r2"], None, "", options=[2], source="ui")
    got = {r["id"]: r for r in get_company_rules(h.agent, {})["rules"]}
    assert [b["bid_id"] for b in got["r1"]["bids"]] == ["beta"]
    [asked] = got["r2"]["bids"]
    assert asked["asked_buyer"] is True and asked["bid_id"] == "alpha"


def test_narrowing_and_include_off_work_as_in_the_bid_chat(tmp_path):
    h = home(tmp_path)
    assert [r["id"] for r in get_company_rules(h.agent, {"approver": "legal director"})["rules"]] == ["r2"]
    assert [r["id"] for r in get_company_rules(h.agent, {"rule_ids": ["r4"]})["rules"]] == ["r4"]
    assert [r["id"] for r in get_company_rules(h.agent, {"include_off": True})["rules"]][-1] == "r4"


def test_a_bid_being_read_is_named_not_silently_left_out(tmp_path):
    h = home(tmp_path)
    h.reading_ids.add("beta")
    got = get_company_rules(h.agent, {"rule_ids": ["r1"]})["rules"][0]
    assert [b["bid_id"] for b in got["bids"]] == ["alpha"] and got["still_reading"] == ["Beta"]


def test_the_same_strict_errors_name_the_rules_and_roles_there_are(tmp_path):
    h = home(tmp_path)
    with pytest.raises(ToolError, match=r"no company rule r7; the rule IDs are: r1, r2, r3, r4"):
        get_company_rules(h.agent, {"rule_ids": ["r7"]})
    with pytest.raises(ToolError, match=r"approver Finance; the roles are: VP of Sales, Legal Director"):
        get_company_rules(h.agent, {"approver": "Finance"})
    with pytest.raises(ToolError, match="rule_ids"):
        get_company_rules(h.agent, {"rule_ids": "r1"})


async def test_the_chat_runs_the_tool_by_name_and_tells_the_model_the_error_or_the_tools_there_are(tmp_path):
    model = ScriptedChat([call("get_company_rules", "c1", approver="Finance"), call("get_company_rules", "c2", rule_ids=["r2"]),
                          call("get_tomatoes", "c3")], ["Done."])
    h = home(tmp_path, model)
    events = [e async for e in home_chat(h.agent, "Who approves a liability change?", [])]
    tools = [e for e in events if e["type"] == "tool"]
    assert [(e["name"], e["ok"]) for e in tools] == [("get_company_rules", False), ("get_company_rules", True), ("get_tomatoes", False)]
    assert tools[1]["label"] == "Read the company rules" and tools[0]["label"].startswith("get_company_rules failed: no company rule has the approver Finance")
    results = [json.loads(m["content"]) for m in model.seen[1] if m["role"] == "tool"]
    assert results[0]["error"].endswith("the roles are: VP of Sales, Legal Director")
    assert [r["id"] for r in results[1]["rules"]] == ["r2"]
    assert results[2]["error"] == "unknown tool get_tomatoes; the tools are: list_bids, get_company_rules"
