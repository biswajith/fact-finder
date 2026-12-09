"""The chat's value tools: get_values reads the current value of a key with where it comes from, set_value changes it and tells
the model what it left behind (DECISIONS 8.3). No model is called."""

import sys
from pathlib import Path

import pytest
from chatkit import ctx_of, make_ledger, summaries, use
from ledger_kit import cite, fact

from fact_extractor.bid import keys as K
from fact_extractor.bid.conflicts import conflict_json
from fact_extractor.chat.errors import ToolError
from fact_extractor.chat.tools_read import NEEDS_REVIEW_NOTE, SEVERAL_NOTE, UNDER_REVIEW_NOTE, UNDER_REVIEW_NOTE_RESTRICTED
from fact_extractor.chat.tools_write import KEPT_NOTE, OPEN_CONFLICT_NOTE, RECORDS_NOTE

sys.path.insert(0, str(Path(__file__).parents[1] / "ledger"))
from test_team_corrections import LATER, REASON, award  # noqa: E402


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
    got = await use(ctx, "set_value", key="contract.term", value="3 years", kind="update")
    assert got == {"ok": True, "unchanged": True, "note": "The key already holds that value; nothing was written."}
    assert ledger.log() == []


async def test_a_new_key_has_no_old_value_and_no_records(tmp_path):
    got = await use(ctx_of(bid(tmp_path), summaries()), "set_value", key="contract.start", value="2025-01-01", kind="update", new=True)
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
        await use(ctx, "set_value", key="payroll.users", value="75", kind="update")
    assert ledger.log() == []  # nothing was changed
    ctx.said = "The payroll users are now 75."
    assert (await use(ctx, "set_value", key="payroll.users", value="75", kind="update"))["new"] == "75"


async def test_get_values_on_a_value_in_an_open_conflict_says_how_to_settle_it_and_setting_the_shown_value_closes_it(tmp_path):
    ledger = bid(tmp_path)
    ctx = ctx_of(ledger, summaries())
    got = await use(ctx, "get_values", keys=["portal.users"])
    assert got["values"][0]["status"] == "needs_review" and got["note"] == NEEDS_REVIEW_NOTE
    assert "note" not in await use(ctx, "get_values", keys=["contract.term"])
    key_conflict = next(c for c in ledger.state().conflicts if c["origin"] == "key")
    assert key_conflict["status"] == "open"
    ctx.said = "Keep the RFP's 40."
    await use(ctx, "set_value", key="portal.users", value="40", kind="decision", reason="the customer chose 40")
    after = ledger.state()
    assert next(c for c in after.conflicts if c["id"] == key_conflict["id"])["status"] == "resolved"
    assert next(v for v in after.values if v["key"] == "portal.users")["status"] == "decided"


async def test_the_chat_eval_counts_a_key_conflict_settled_by_its_value_as_resolved_not_as_added(tmp_path):
    from fact_extractor.eval import chat_eval as E
    ledger = bid(tmp_path)
    ctx = ctx_of(ledger, summaries())
    ctx.said = "Keep the RFP's 40."
    await use(ctx, "set_value", key="portal.users", value="40", kind="decision", reason="the customer chose 40")
    fact_id = next(c for c in ledger.state().conflicts if c["origin"] == "key")["fact_ids"][0]
    want = {"answer": [], "asks": False, "edits": [], "deletes": [], "may_edit": [], "adds": {}, "matrix": [], "chart": "",
            "resolves": {"min": 1, "max": 1, "fact_id": fact_id}}
    assert E.check(want, ledger, reply="", asked_first=False) == []


# --- team corrections against documents (DECISIONS 7.5) and a key one document gives several values (8.11) ------------


async def test_a_team_value_under_review_names_its_conflict_and_the_documents_value_and_says_how_to_settle_it(tmp_path, monkeypatch):
    k = award(tmp_path, monkeypatch)  # Addendum 1 was issued before the team's change: it asks
    [c] = k.team()
    ctx = ctx_of(k.ledger, summaries())
    got = await use(ctx, "get_values", keys=["award.date"])
    [v] = got["values"]
    assert (v["value"], v["status"]) == ("2027-01-02", "under_review")
    assert v["under_review"] == {"conflict_id": c["id"], "title": c["title"], "document_value": "2027-01-22"}
    assert got["note"] == UNDER_REVIEW_NOTE
    assert [x["key"] for x in (await use(ctx, "get_values", open=True))["values"]] == ["award.date"]  # a person must settle it
    ctx.offered = frozenset({"get_values", "search", "edit_fact"})  # a turn that cannot resolve a conflict is not sent to resolve_conflict
    restricted = (await use(ctx, "get_values", keys=["award.date"]))["note"]
    assert restricted == UNDER_REVIEW_NOTE_RESTRICTED and "resolve_conflict" not in restricted and "your closing line" in restricted


async def test_a_team_value_a_document_retired_is_in_the_history_with_who_when_why_and_the_document(tmp_path, monkeypatch):
    k = award(tmp_path, monkeypatch, **LATER)
    k.at("2026-12-07T10:00:05Z").ledger.apply_documents()
    [v] = (await use(ctx_of(k.ledger, summaries()), "get_values", keys=["award.date"]))["values"]
    assert (v["value"], "status" in v, "under_review" in v) == ("2027-01-22", False, False)
    assert v["earlier_values"] == [{"value": "2027-01-02", "set_by": "the bid team", "on": "2026-12-05", "why": REASON,
                                    "retired_by": "Addendum 1"}]


async def test_a_key_one_document_gives_several_values_has_no_value_lists_them_and_is_no_dispute(tmp_path):
    ledger = make_ledger(tmp_path, [keyed("f_s1", "proposal.page-limit", "10 pages"), keyed("f_s2", "proposal.page-limit", "2 pages")])
    ctx = ctx_of(ledger, summaries())
    got = await use(ctx, "get_values", keys=["proposal.page-limit"])
    [v] = got["values"]
    assert (v["value"], v["status"], got["note"]) == ("", "several", SEVERAL_NOTE)
    assert {o["value"] for o in v["other_values"]} == {"10 pages", "2 pages"}
    assert all(o["why"].startswith("one buyer document gives this key several values") for o in v["other_values"])
    assert "open_conflicts" not in v and (await use(ctx, "get_values", open=True))["values"] == []
    assert all(f["value_now"] is None for f in ledger.state().facts)  # the key has no current value, so no fact says one
    for fid in ("f_s1", "f_s2"):
        got = await use(ctx, "get_fact", fact_id=fid)
        assert (got["key"], "current_value" in got, "disputed_value" in got) == ("proposal.page-limit", False, False)


async def test_setting_a_team_value_under_review_again_chooses_keep_ours_and_says_so(tmp_path, monkeypatch):
    k = award(tmp_path, monkeypatch)  # the team set 2 Jan; Addendum 1, issued before the change, says 22 Jan: it asks
    [c] = k.team()
    ctx = ctx_of(k.ledger, summaries())
    ctx.said = "Keep the award date at 2 January."
    got = await use(ctx, "set_value", key="award.date", value="2027-01-02", kind="update", reason="the customer keeps it")
    assert got == {"ok": True, "key": "award.date", "value": "2027-01-02", "kept_conflict": c["id"], "note": KEPT_NOTE}
    assert (k.ledger.log()[-1]["op"], k.ledger.log()[-1]["source"], k.ledger.log()[-1]["reason"]) == ("resolve", "chat", "the customer keeps it")
    assert k.ledger.state().conflict(c["id"])["resolution"]["label"] == "Keep ours"
    [v] = (await use(ctx, "get_values", keys=["award.date"]))["values"]
    assert (v["value"], v["status"], "under_review" in v) == ("2027-01-02", "decided", False)


async def test_get_values_refuses_a_key_no_value_has_and_names_it(tmp_path):
    ctx = ctx_of(bid(tmp_path), summaries())
    with pytest.raises(ToolError, match=r"^keys: no value has the key nope\.key; "):
        await use(ctx, "get_values", keys=["contract.term", "nope.key"])
    with pytest.raises(ToolError, match=r"^keys: no value has the keys a\.b, c\.d; "):
        await use(ctx, "get_values", keys=["contract.term", "A.b", "c.d", "a.b"])
