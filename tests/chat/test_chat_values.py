"""The chat's value tools: get_values reads the current value of a key with where it comes from, set_value changes it and tells
the model what it left behind (DECISIONS 8.6). No model is called."""

import pytest
from chatkit import ctx_of, make_ledger, summaries, use
from ledger_kit import cite, fact

from fact_extractor.bid import keys as K
from fact_extractor.bid.conflicts import conflict_json
from fact_extractor.chat.errors import ToolError
from fact_extractor.chat.tools_write import OPEN_CONFLICT_NOTE, RECORDS_NOTE


def keyed(fid, key, value, level=1, **kw):
    return {**fact(fid, "D", f"{key} is {value}", [cite(fid, 1, value)], **kw), "key": key, "value": value, "level": level, "doc_id": "doc"}


FACTS = [
    keyed("f_t1", "contract.term", "3 years"), keyed("f_t2", "contract.term", "three years", level=4),
    keyed("f_u1", "portal.users", "40"), keyed("f_u2", "portal.users", "60", level=2),  # buyer against buyer: needs a person
    keyed("f_p1", "payroll.users", "10"),
    keyed("f_c1", "buyer.contact", "Ann Lee"), keyed("f_c2", "buyer.contact", "Raj Patel", level=4),
]


def bid(tmp_path):
    return make_ledger(tmp_path, FACTS, [conflict_json(c) for c in K.key_conflicts(K.values(FACTS))])


async def test_get_values_gives_a_value_with_its_sources_and_the_sentences_it_comes_from(tmp_path):
    ctx = ctx_of(bid(tmp_path), summaries())
    [v] = (await use(ctx, "get_values", keys=["Contract.Term"]))["values"]  # a key is matched without regard to case
    assert (v["key"], v["value"], v["sources"], v["stated_as"]) == (
        "contract.term", "3 years", ["[f_t1]", "[f_t2]"], ["contract.term is 3 years", "contract.term is three years"])
    assert "status" not in v and "other_values" not in v
    assert (await use(ctx, "get_values", query="zzz"))["note"].startswith("No keyed value matches")


async def test_a_value_two_buyer_sources_disagree_on_shows_the_other_side_and_the_open_conflict(tmp_path):
    ctx = ctx_of(bid(tmp_path), summaries())
    [v] = (await use(ctx, "get_values", open=True))["values"]  # only the values a person must settle
    assert (v["key"], v["value"], v["status"]) == ("portal.users", "40", "needs_review")
    assert v["other_values"] == [{"value": "60", "why": "disagrees: a person must choose", "sources": ["[f_u2]"]}]
    assert v["open_conflicts"] == ["Two values for portal users: 40 or 60"]


async def test_a_value_another_source_lists_is_also_stated_and_an_outranked_one_is_not_a_choice(tmp_path):
    ctx = ctx_of(bid(tmp_path), summaries())
    [v] = (await use(ctx, "get_values", keys=["buyer.contact"]))["values"]
    assert v["also_stated"] == ["Raj Patel"] and "other_values" not in v  # no figures to compare: listed, not disputed


async def test_set_value_changes_the_key_and_says_the_facts_that_state_it_stay_as_records(tmp_path):
    ledger = bid(tmp_path)
    ctx = ctx_of(ledger, summaries())
    ctx.said = "Make the contract term 5 years."
    got = await use(ctx, "set_value", key="contract.term", value="5 years", kind="correction", reason="the customer said")
    assert (got["old"], got["new"], got["facts_left_as_records"], got["note"]) == ("3 years", "5 years", ["f_t1", "f_t2"], RECORDS_NOTE)
    assert "open_conflicts" not in got
    assert ledger.state().value("contract.term")["value"] == "5 years"
    assert [f["text"] for f in ledger.state().facts if f["key"] == "contract.term"] == ["contract.term is 3 years", "contract.term is three years"]


async def test_set_value_to_the_value_it_already_holds_writes_nothing(tmp_path):
    ledger = bid(tmp_path)
    ctx = ctx_of(ledger, summaries())
    got = await use(ctx, "set_value", key="contract.term", value="3 years")
    assert got == {"ok": True, "unchanged": True, "note": "The key already holds that value; nothing was written."}
    assert ledger.log() == []


async def test_a_new_key_has_no_old_value_and_no_records(tmp_path):
    got = await use(ctx_of(bid(tmp_path), summaries()), "set_value", key="contract.start", value="2025-01-01", new=True)
    assert got == {"ok": True, "key": "contract.start", "old": None, "new": "2025-01-01"}


async def test_deciding_a_value_that_an_open_conflict_covers_points_at_the_conflict_to_resolve_too(tmp_path):
    ledger = make_ledger(tmp_path, [keyed("f_1", "portal.users", "40"), keyed("f_2", "portal.users", "40", level=2)])
    raised = ledger.raise_conflict("Portal users unclear", "Which is right?", ["f_1", "f_2"],
                                   options=[{"label": "A", "changes": []}, {"label": "B", "changes": []}], source="chat")
    ctx = ctx_of(ledger, summaries())
    ctx.said = "The portal users are 50."
    got = await use(ctx, "set_value", key="portal.users", value="50", kind="decision")
    assert got["open_conflicts"] == [raised["id"]] and got["note"] == f"{RECORDS_NOTE} {OPEN_CONFLICT_NOTE}"


async def test_an_update_leaves_the_open_conflict_note_out(tmp_path):
    ledger = make_ledger(tmp_path, [keyed("f_1", "portal.users", "40"), keyed("f_2", "portal.users", "40", level=2)])
    ledger.raise_conflict("Portal users unclear", "Which is right?", ["f_1", "f_2"],
                          options=[{"label": "A", "changes": []}, {"label": "B", "changes": []}], source="chat")
    ctx = ctx_of(ledger, summaries())
    ctx.said = "The portal users are 50."
    got = await use(ctx, "set_value", key="portal.users", value="50", kind="update")
    assert "open_conflicts" not in got and got["note"] == RECORDS_NOTE


async def test_set_value_asks_which_value_when_the_customer_named_none_of_several_of_a_kind(tmp_path):
    ledger = bid(tmp_path)
    ctx = ctx_of(ledger, summaries())
    ctx.said = "Update the user count to 75."
    with pytest.raises(ToolError, match=r"Ambiguous.*payroll\.users = 10; portal\.users = 40"):
        await use(ctx, "set_value", key="payroll.users", value="75")
    assert ledger.log() == []  # nothing was changed
    ctx.said = "The payroll users are now 75."
    assert (await use(ctx, "set_value", key="payroll.users", value="75"))["new"] == "75"
