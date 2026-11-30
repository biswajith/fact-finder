"""GROUP across a bid (bid/group.py). No model call is ever made except the scripted one."""

import ast
from pathlib import Path

from bidkit import fact
from conftest import ScriptedClient, task_name

from fact_extractor.bid import group as G
from fact_extractor.bid import pairs
from fact_extractor.extract import Config
from fact_extractor.llm import CallFailed
from fact_extractor.ledger import listing

FAST = Config(backoff_base=0, warmup_timeout=1)


# --- GROUP's task -----------------------------------------------------------------------------


def test_group_task_is_unchanged_without_document_labels():
    facts = [fact(1, "A", "p1.1", "A|b"), fact(1, "A", "p1.2", "c")]
    facts[1]["citations"] = []
    assert G.group_task("D", facts) == "TASK GROUP\nCategory: D = dates\n\n1|1|A/b\n2||c"  # captured before WP5
    assert G.group_task("D", facts, {facts[0]["fact_id"]: "d2", facts[1]["fact_id"]: "d3"}) == (
        "TASK GROUP\nCategory: D = dates\n\n1|d2 p.1|A/b\n2|d3|c"
    )


def test_bid_group_and_pairs_do_not_import_the_web_at_module_level():
    for module in (G, pairs):
        tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
        names = [n.module or "" for n in tree.body if isinstance(n, ast.ImportFrom)] + [a.name for n in tree.body if isinstance(n, ast.Import) for a in n.names]
        assert not any("web" in n.split(".") for n in names)


def test_parse_groups_keeps_a_line_in_one_group():
    got = G.parse_groups("SAME|1,2\nLIST|Modules in scope|3, 4,5,9\nLIST||6,7\nSAME|2,8\nnoise\nSAME|6,7\nEND|4", 8)
    assert got == [("same", "", [1, 2]), ("list", "Modules in scope", [3, 4, 5]), ("same", "", [6, 7])]


def test_a_group_never_removes_a_fact_and_a_same_group_with_other_numbers_is_kept_as_a_list():
    def rec(fid, text):
        return {"fact_id": fid, "text": text, "category": "R", "group_id": "x", "group_kind": "x", "group_title": "x"}

    a, b, c, d, e = (rec("f1", "Support 500 concurrent users"), rec("f2", "Keep data for 7 years"),
                     rec("f3", "Send questions by email"), rec("f4", "Keep proposals to 50 pages"), rec("f5", "Alone"))
    records = [a, b, c, d, e]
    G.apply_groups(records, [("list", "Capacity and retention", [a, b]), ("same", "", [c, d])], "doc")
    assert len(records) == 5  # grouping removes nothing
    assert a["group_id"] == b["group_id"] != "" and a["group_kind"] == "list" and a["group_title"] == "Capacity and retention"
    # "Same" with different numbers is not the same point: kept visible, as a list.
    assert c["group_id"] == d["group_id"] and c["group_kind"] == "list" and c["group_title"] == "Related statements"
    assert e["group_id"] == e["group_kind"] == e["group_title"] == ""  # every fact is reset first


# --- GROUP over the bid --------------------------------------------------------------------------

FONT = "Font no smaller than 11 point"


def style_facts():
    """The RFP's page limit and font rule are replaced by Addendum 1, which states the font rule again."""
    return [
        fact(1, "RFP", "p3.1", "Page limit: 30 pages", "S", flags=["replaced"], replaced_by="f_ADD1_p2.1"),
        fact(1, "RFP", "p3.2", FONT, "S", flags=["replaced"], replaced_by="f_ADD1_p2.2"),
        fact(1, "RFP", "p3.3", "Bind the copies with a staple", "S"),
        fact(1, "RFP", "p3.4", "Number every page", "S"),
        fact(2, "ADD1", "p2.1", "Page limit: 40 pages, excluding resumes", "S"),
        fact(2, "ADD1", "p2.2", FONT, "S"),
    ]


def group_handler(req):
    lines = req.task.split("\n\n", 1)[1].splitlines()
    same = [ln.split("|")[0] for ln in lines if FONT in ln]
    return f"SAME|{','.join(same)}\nEND|1" if len(same) == 2 else "END|0"


async def test_a_restated_rule_is_one_same_group_shown_under_the_addendums_fact():
    facts = style_facts()
    client = ScriptedClient(group_handler)
    report = await G.group_bid(facts, "ulster", client, cfg=FAST)
    assert [task_name(r) for r in client.requests] == ["GROUP"]
    assert "|d1 p.1|" in client.requests[0].task and "|d2 p.1|" in client.requests[0].task  # each line names its document
    assert report["asked"] == ["S"] and report["calls"][0]["name"] == "GROUP.S"
    [g] = report["categories"]["S"]["groups"]
    assert (g["kind"], g["fact_ids"]) == ("same", ["f_RFP_p3.2", "f_ADD1_p2.2"])
    G.apply_stored_groups(facts, report, "ulster")
    grouped = [f for f in facts if f["group_id"]]
    assert {f["group_kind"] for f in grouped} == {"same"} and len({f["group_id"] for f in grouped}) == 1
    [item] = [it for it in listing.make_items(facts) if it.kind == "same"]
    assert item.first["fact_id"] == "f_ADD1_p2.2" and [f["doc_no"] for f in item.facts] == [2, 1]
    assert "replaced" in item.facts[1]["flags"] and "replaced" not in item.first["flags"]


def test_a_group_whose_members_are_all_replaced_shows_as_plain_facts():
    a = fact(1, "RFP", "p1.1", "Rule", flags=["replaced"])
    b = fact(2, "ADD1", "p1.1", "Rule", flags=["replaced"])
    a.update(group_id="g_1", group_kind="same"), b.update(group_id="g_1", group_kind="same")
    assert [(it.kind, len(it.facts)) for it in listing.make_items([a, b])] == [("fact", 1), ("fact", 1)]


def test_items_keep_the_order_of_records_without_a_level():
    a, b, c = (dict(fact(0, "R", f"p1.{i}", t), level=0, doc_no=0) for i, t in enumerate(["x", "y", "z"], start=1))
    for f in (a, b, c):
        f["flags"] = ["replaced"] if f is b else []
        f.update(group_id="g_1", group_kind="list", group_title="T")
        del f["level"]
    [item] = listing.make_items([a, b, c])
    assert [f["text"] for f in item.facts] == ["x", "y", "z"]


async def test_a_category_is_not_asked_again_until_its_facts_change():
    facts = style_facts()
    first = await G.group_bid(facts, "ulster", ScriptedClient(group_handler), cfg=FAST)
    again = ScriptedClient(group_handler)
    second = await G.group_bid(facts, "ulster", again, cfg=FAST, stored=first)
    assert again.requests == [] and second["categories"] == first["categories"] and second["asked"] == []
    more = [*facts, fact(2, "ADD1", "p2.3", "Print on both sides", "S")]
    third = await G.group_bid(more, "ulster", again, cfg=FAST, stored=first)
    assert len(again.requests) == 1 and third["asked"] == ["S"]
    assert third["categories"]["S"]["fact_ids"] == sorted(f["fact_id"] for f in more)


async def test_a_failed_call_stores_nothing_and_is_asked_again():
    facts = style_facts()
    failing = ScriptedClient(lambda r: CallFailed("down"))
    report = await G.group_bid(facts, "ulster", failing, cfg=FAST)
    assert report["categories"] == {} and report["asked"] == []
    retry = ScriptedClient(group_handler)
    assert (await G.group_bid(facts, "ulster", retry, cfg=FAST, stored=report))["asked"] == ["S"]


async def test_a_category_needs_four_current_facts_from_two_documents():
    client = ScriptedClient(group_handler)
    one_doc = [fact(1, "RFP", f"p1.{i}", f"Rule {i}", "S") for i in range(5)]
    three = [fact(1, "RFP", "p1.1", "a", "S"), fact(1, "RFP", "p1.2", "b", "S"), fact(1, "RFP", "p1.3", "c", "S"), fact(2, "ADD1", "p1.1", "d", "S")]
    three[0]["flags"] = ["replaced"]
    assert (await G.group_bid(one_doc, "b", client, cfg=FAST))["categories"] == {}
    assert (await G.group_bid(three, "b", client, cfg=FAST))["categories"] == {}
    assert client.requests == []


async def test_a_same_group_whose_values_differ_is_related_statements_and_lists_a_pair():
    facts = [
        fact(1, "RFP", "p1.1", "Proposals are due June 10, 2:00 pm.", "D"), fact(1, "RFP", "p1.2", "Questions are due May 20.", "D"),
        fact(2, "ADD1", "p1.1", "Proposals are due June 24, 2:00 pm.", "D"), fact(2, "ADD1", "p1.2", "A site visit is held.", "D"),
    ]
    client = ScriptedClient(lambda r: "SAME|1,3\nEND|1")
    report = await G.group_bid(facts, "ulster", client, cfg=FAST)
    G.apply_stored_groups(facts, report, "ulster")
    assert {(f["group_kind"], f["group_title"]) for f in facts if f["group_id"]} == {("list", "Related statements")}
    [p] = pairs.pairs(facts)
    assert (p.reason, p.old, p.new) == ("related", "f_RFP_p1.1", "f_ADD1_p1.1") and p.id.startswith("p_")


def test_group_ids_differ_between_two_bids_with_the_same_facts():
    facts = style_facts()
    report = {"categories": {"S": {"groups": [{"kind": "same", "title": "", "fact_ids": ["f_RFP_p3.2", "f_ADD1_p2.2"]}]}}}
    ids = []
    for bid_id in ("ulster", "dutchess"):
        G.apply_stored_groups(facts, report, bid_id)
        ids.append({f["group_id"] for f in facts if f["group_id"]})
    assert len(ids[0]) == len(ids[1]) == 1 and ids[0] != ids[1]
