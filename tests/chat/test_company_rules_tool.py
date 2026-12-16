"""`get_company_rules` in a bid's chat, and `list_conflicts` filtered by origin. Read only; no model is called."""

import pytest
from chatkit import ctx_of, call, use
from ledger_kit import make_bid
from rulekit import add_rules, bid_with_cards

from fact_extractor.chat.errors import ToolError
from fact_extractor.chat.holder import ModelHolder
from fact_extractor.chat.skills import SKILLS
from fact_extractor.chat.tools import BY_NAME, READ_TOOLS, run_tool
from fact_extractor.ledger import Ledger
from fact_extractor.ledger.entries import Remark
from fact_extractor.llm import Scripted
from fact_extractor.store import Layout


@pytest.fixture
def ctx(tmp_path):
    layout = Layout(tmp_path / "runs")
    add_rules(layout)
    return ctx_of(Ledger(bid_with_cards(layout)), ModelHolder(Scripted()))


def card_of(ctx, rule_id):
    return next(c for c in ctx.ledger.state().conflicts if c.get("rule", {}).get("id") == rule_id)


async def test_with_no_arguments_every_rule_that_is_on_with_this_bids_conflicts_for_it(ctx):
    got = await use(ctx, "get_company_rules")
    assert [r["id"] for r in got["rules"]] == ["r1", "r2", "r3"] and "note" not in got
    price, liability, escrow = got["rules"]
    assert (price["name"], price["words"], price["approver"], price["on"]) == ("Price validity", "Prices are valid for 90 days.", "VP of Sales", True)
    assert "no_exceptions" not in price and "approver" not in escrow and escrow["no_exceptions"] is True
    [only] = price["conflicts"]
    assert only == {"conflict_id": card_of(ctx, "r1")["id"], "title": "Prices valid for 120 days; our rule: prices valid for 90 days", "status": "open"}
    assert [len(r["conflicts"]) for r in got["rules"]] == [1, 1, 1]
    assert ctx.conflict_ids == []  # nothing narrowed: no cards under the reply


async def test_include_off_adds_the_rules_switched_off(ctx):
    got = await use(ctx, "get_company_rules", include_off=True)
    assert [(r["id"], r["on"]) for r in got["rules"]] == [("r1", True), ("r2", True), ("r3", True), ("r4", False)]
    assert got["rules"][3]["conflicts"] == []


async def test_naming_rules_gives_only_those_and_shows_this_bids_open_cards_for_them(ctx):
    got = await use(ctx, "get_company_rules", rule_ids=["r2", "r2"])
    assert [r["id"] for r in got["rules"]] == ["r2"]
    assert ctx.conflict_ids == [card_of(ctx, "r2")["id"]]
    await use(ctx, "get_company_rules", rule_ids=["r2"])
    assert ctx.conflict_ids == [card_of(ctx, "r2")["id"]]  # once


async def test_a_named_rule_that_is_off_is_given_with_its_switch(ctx):
    got = await use(ctx, "get_company_rules", rule_ids=["r4"])
    assert [(r["id"], r["on"]) for r in got["rules"]] == [("r4", False)]


async def test_an_answered_card_says_who_and_when_and_is_not_shown_again(ctx):
    cid = card_of(ctx, "r1")["id"]
    ctx.ledger.resolve(cid, None, "", options=[0], source="ui", remark=Remark(acting_as="VP of Sales"))
    got = await use(ctx, "get_company_rules", rule_ids=["r1"])
    [c] = got["rules"][0]["conflicts"]
    assert (c["status"], c["answer"]["label"], c["answer"]["who"]) == ("resolved", "Approved by VP of Sales: accept prices valid for 120 days", "VP of Sales")
    assert c["answer"]["when"] and "asked_buyer" not in c
    assert ctx.conflict_ids == []


async def test_a_card_the_buyer_was_asked_about_says_so_and_is_still_shown(ctx):
    cid = card_of(ctx, "r2")["id"]
    ctx.ledger.resolve(cid, None, "", options=[2], source="ui")
    [c] = (await use(ctx, "get_company_rules", rule_ids=["r2"]))["rules"][0]["conflicts"]
    assert (c["status"], c["asked_buyer"]) == ("open", True) and "answer" not in c
    assert ctx.conflict_ids == [cid]


async def test_the_approver_is_matched_in_any_letter_case_and_leaves_out_rules_that_are_off(ctx):
    got = await use(ctx, "get_company_rules", approver="vp OF  sales")
    assert [r["id"] for r in got["rules"]] == ["r1"]
    assert ctx.conflict_ids == [card_of(ctx, "r1")["id"]]  # a role's open cards are shown under the reply, as named rules' are
    assert [r["id"] for r in (await use(ctx, "get_company_rules", approver="VP of Sales", include_off=True))["rules"]] == ["r1", "r4"]


async def test_an_unknown_rule_id_is_refused_naming_the_ids_there_are(ctx):
    with pytest.raises(ToolError, match=r"no company rule r9, r10; the rule IDs are: r1, r2, r3, r4"):
        await use(ctx, "get_company_rules", rule_ids=["r1", "r9", "r10"])


async def test_an_approver_no_rule_uses_is_refused_naming_the_roles(ctx):
    with pytest.raises(ToolError, match=r"no company rule has the approver Finance; the roles are: VP of Sales, Legal Director"):
        await use(ctx, "get_company_rules", approver="Finance")


async def test_with_no_rules_at_all_the_answer_says_where_they_are_added(tmp_path):
    ctx = ctx_of(Ledger(make_bid(tmp_path, [])), ModelHolder(Scripted()))
    got = await use(ctx, "get_company_rules")
    assert got["rules"] == [] and "Company rules page" in got["note"]
    with pytest.raises(ToolError, match="the rule IDs are: none"):
        await use(ctx, "get_company_rules", rule_ids=["r1"])


async def test_when_every_rule_of_a_role_is_off_the_note_says_so(tmp_path):
    layout = Layout(tmp_path / "runs")
    book = add_rules(layout)
    ctx = ctx_of(Ledger(make_bid(tmp_path, [], name="empty", runs=layout.root)), ModelHolder(Scripted()))
    book.change("r1", name="Price validity", words="w", approver="VP of Sales", no_exceptions=False, on=False)
    got = await use(ctx, "get_company_rules", approver="VP of Sales")
    assert got["rules"] == [] and "include_off" in got["note"]


async def test_the_tool_reads_only_and_is_labelled(ctx):
    assert BY_NAME["get_company_rules"].changes == () and "get_company_rules" in READ_TOOLS
    before = len(ctx.ledger.log())
    run = await run_tool(ctx, call("get_company_rules", rule_ids=["r1"]))
    assert run.event == {"type": "tool", "name": "get_company_rules", "label": "Read the company rules", "ok": True} and not run.changed
    assert len(ctx.ledger.log()) == before
    bad = await run_tool(ctx, call("get_company_rules", approver="Finance"))
    assert bad.event["ok"] is False and "the roles are: VP of Sales, Legal Director" in bad.result["error"]
    wrong = await run_tool(ctx, call("get_company_rules", names=["r1"]))
    assert wrong.event["ok"] is False


def test_the_how_to_is_in_the_skill_and_the_always_sent_text_keeps_that_only_a_click_answers_a_card():
    d = BY_NAME["get_company_rules"].description
    assert "only reads" in d and "checked_against_current_rules" in d and "Company rules page" in d
    skill = SKILLS["company-rules"].body
    assert "Company rules page" not in skill and "person's click on its card" in skill and "never call resolve_conflict" in skill
    assert "click" in BY_NAME["resolve_conflict"].description and "never resolved here" in BY_NAME["resolve_conflict"].description


# --- list_conflicts by origin ---------------------------------------------------------------------------------


async def test_list_conflicts_filters_by_origin_and_shows_the_rule(ctx):
    got = await use(ctx, "list_conflicts", origin="policy", status="open")
    assert len(got["conflicts"]) == 3 and {c["origin"] for c in got["conflicts"]} == {"policy"}
    first = got["conflicts"][0]
    assert first["rule"] == {"id": "r1", "name": "Price validity", "approver": "VP of Sales", "no_exceptions": False}
    escrow = next(c for c in got["conflicts"] if c["rule"]["id"] == "r3")
    assert escrow["rule"]["no_exceptions"] is True
    assert (await use(ctx, "list_conflicts", origin="team"))["conflicts"] == []


async def test_list_conflicts_refuses_an_origin_it_does_not_have(ctx):
    with pytest.raises(ToolError, match=r"origin company is not one of: check, xref, relate, ladder, pair, consistency, key, raised, team, policy"):
        await use(ctx, "list_conflicts", origin="company")


async def test_with_a_role_picked_any_read_of_the_rules_shows_that_roles_open_cards(ctx):
    ctx.acting_as = "vp of  SALES"
    await use(ctx, "get_company_rules")
    assert ctx.conflict_ids == [card_of(ctx, "r1")["id"]]  # only the rules that role approves, though every rule was read
