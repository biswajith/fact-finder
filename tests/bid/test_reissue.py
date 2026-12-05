"""Reissued RFPs (reissue.py): alignment, carried labels, the fact ID map and the bid's fact list."""

import dataclasses
import json

from bidkit import FAST as BASE
from bidkit import new_bid, pdf, put, read
from conftest import ScriptedClient, task_name

from fact_extractor.bid import reissue
from fact_extractor.bid.build import build
from fact_extractor.bid.stored import stored_of
from fact_extractor.ledger import Ledger
from fact_extractor.read import Heading, Page, Paragraph, cut_pages, tag

FAST = dataclasses.replace(BASE, votes=1)
RULES = {"must provide": "R", "due": "D", "shall submit": "X"}


def handler(req):
    kind = task_name(req)
    if kind not in ("LABEL", "STATE"):
        return "END|0\n"
    ids = [i.strip() for i in req.task.splitlines()[2].split(",")]
    lines = {ln[1:].partition("] ")[0]: ln.partition("] ")[2] for ln in req.document.splitlines() if ln.startswith("[")}
    out = []
    for i in ids:
        label = next((v for k, v in RULES.items() if k in lines[i]), "-")
        out.append(f"{i}|{label if kind == 'LABEL' else (lines[i] if label != '-' else '-')}")
    return "\n".join(out) + f"\nEND|{len(ids)}\n"


def asked(client) -> list[str]:
    """The unit IDs of every LABEL request."""
    return [i.strip() for r in client.requests if task_name(r) == "LABEL" for i in r.task.splitlines()[2].split(",")]


def doc_of(*sentences: str):
    return tag(cut_pages("d", [Page(1, "1", [Heading("1. Scope"), *(Paragraph.of(s) for s in sentences)])]))


def test_a_repeated_sentence_pairs_in_sequence():
    a, b = "The vendor must provide support.", "Proposals are due March 3."
    old = doc_of(a, b, a)
    new = doc_of(a, "A new sentence is here.", b, a)
    ou, nu = list(old.anchors.values()), list(new.anchors.values())
    got = reissue._match(old, new)[0]
    texts = [x.text for x in nu]
    first, second = [n for n, x in enumerate(nu) if x.text == a]
    assert got[nu[first].id] == [x.id for x in ou if x.text == a][0]
    assert got[nu[second].id] == [x.id for x in ou if x.text == a][1]
    assert nu[texts.index("A new sentence is here.")].id not in got and len(got) == len(nu) - 1


def test_merge_maps_chains_reissues():
    assert reissue.merge_maps([{"A": "B"}, {"B": "C", "X": "Y"}]) == {"A": "C", "B": "C", "X": "Y"}


OLD = ("The vendor must provide 24/7 support.", "Proposals are due March 3, 2027.",
       "Bidders shall submit a bond.", "The vendor must provide training.")
NEW = ("The vendor must provide 24/7 support.", "Proposals are due March 9, 2027.",
       "Bidders shall submit a bond.")


async def two_versions(tmp_path):
    bid = new_bid(tmp_path)
    old = put(bid, pdf(*OLD), "RFP-1.pdf", issue_date="2026-07-20")
    await read(bid, old.no, ScriptedClient(handler), FAST)
    return bid, old


async def reissue_it(bid, old, lines=NEW, client=None):
    new = put(bid, pdf(*lines), "RFP-1-reissued.pdf", playbook="reissued-rfp", previous=old.doc_id, issue_date="2026-08-20")
    client = client or ScriptedClient(handler)
    saved = await read(bid, new.no, client, FAST)
    return new, saved, client


async def test_a_changed_sentence_is_labelled_again_and_its_neighbours_are_not(tmp_path):
    bid, old = await two_versions(tmp_path)
    new, saved, client = await reissue_it(bid, old)
    a = json.loads(saved.paths.alignment.read_text())
    nu = saved.tagged()
    changed = [nu.anchors[u].text for u in a["changed"]]
    assert changed == ["Proposals are due March 9, 2027."] and a["new"] == []
    old_doc = stored_of(bid.layout, bid.document(old.no)).tagged()
    assert [old_doc.anchors[u].text for u in a["removed"]] == ["The vendor must provide training."]
    assert asked(client) == a["changed"]  # only the changed unit went to LABEL
    assert not [r for r in client.requests if task_name(r) == "RELATE"]
    facts = {f["source_text"]: f for f in saved.facts()}
    assert facts["Proposals are due March 9, 2027."]["category"] == "D"
    assert facts["The vendor must provide 24/7 support."]["text_from"] == "model"
    assert len(a["facts"]) == 2 and saved.report()["reissue"]["changed"] == 1


async def test_nothing_changed_makes_no_label_call(tmp_path):
    bid, old = await two_versions(tmp_path)
    client = ScriptedClient(lambda r: "END|0\n")
    _, saved, client = await reissue_it(bid, old, lines=OLD, client=client)
    assert asked(client) == [] and not [r for r in client.requests if task_name(r) in ("LABEL", "STATE")]
    assert len(saved.facts()) == 4 and len(json.loads(saved.paths.alignment.read_text())["facts"]) == 4


async def test_the_bid_drops_carried_facts_and_flags_the_rest(tmp_path):
    bid, old = await two_versions(tmp_path)
    new, saved, _ = await reissue_it(bid, old)
    facts = build(bid)
    by_text = {f["source_text"]: f for f in facts}
    assert [f["doc_id"] for f in facts].count(old.doc_id) == 2
    mine = [f for f in facts if f["doc_id"] == old.doc_id]
    assert {f["source_text"] for f in mine} == {"Proposals are due March 3, 2027.", "The vendor must provide training."}
    assert all("replaced" in f["flags"] and f["replaced_by"] == "" and f["stale"] == "not in the reissued RFP" for f in mine)
    assert by_text["Bidders shall submit a bond."]["doc_id"] == new.doc_id
    rep = json.loads(bid.paths.report.read_text())
    assert rep["reissues"][0]["changed"] == 1 and rep["reissues"][0]["removed"] == 1


async def test_a_user_edit_on_an_old_fact_shows_on_the_new_fact(tmp_path):
    bid, old = await two_versions(tmp_path)
    build(bid)
    ws = Ledger(bid)
    before = next(f for f in ws.state().facts if f["source_text"] == "Bidders shall submit a bond.")
    ws.edit_fact(before["fact_id"], {"text": "A bid bond is required."})
    log_before = bid.paths.corrections.read_text()
    new, saved, _ = await reissue_it(bid, old)
    build(bid)
    ws = Ledger(bid)
    got = next(f for f in ws.state().facts if f["source_text"] == "Bidders shall submit a bond.")
    assert got["doc_id"] == new.doc_id and got["fact_id"] != before["fact_id"]
    assert got["text"] == "A bid bond is required." and got["edited"]
    assert bid.paths.corrections.read_text() == log_before  # the log file is not rewritten
    assert reissue.bid_map(bid)[before["fact_id"]] == got["fact_id"]


def test_map_entry_follows_raise_fields_and_option_changes():
    e = {"op": "raise", "fact_id": None, "fields": {"fact_ids": ["a", "z"], "options": [{"changes": [{"fact_id": "a"}]}]}}
    got = reissue.map_entry(e, {"a": "b"})
    assert got["fields"]["fact_ids"] == ["b", "z"] and got["fields"]["options"][0]["changes"][0]["fact_id"] == "b"
    assert e["fields"]["fact_ids"] == ["a", "z"]


async def test_a_continuation_whose_coded_unit_changed_is_labelled_again(tmp_path):
    RULES["Further"] = "="
    try:
        bid = new_bid(tmp_path)
        old = put(bid, pdf("The vendor must provide support.", "Further, the support is remote.", "Bidders shall submit a bond."), "A.pdf",
                  issue_date="2026-07-20")
        await read(bid, old.no, ScriptedClient(handler), FAST)
        new, saved, client = await reissue_it(
            bid, old, lines=("The vendor must provide onsite support.", "Further, the support is remote.", "Bidders shall submit a bond."))
        a = json.loads(saved.paths.alignment.read_text())
        assert asked(client) == ["p1.1", "p1.2"] and list(a["facts"]) and len(a["facts"]) == 1  # only the bond fact is carried
    finally:
        RULES.pop("Further")


async def test_a_reissue_records_the_wordings_of_the_votes_it_kept(tmp_path):
    bid, old = await two_versions(tmp_path)
    before = json.loads(stored_of(bid.layout, bid.document(old.no)).paths.meta.read_text())["prompts"]
    new, saved, _ = await reissue_it(bid, old)
    meta = json.loads(saved.paths.meta.read_text())
    assert meta["carried_prompts"] == {k: [before[k]] for k in meta["prompts"] if k in before} | {
        k: ["unknown"] for k in meta["prompts"] if k not in before}
    third = put(bid, pdf(*NEW), "RFP-1-again.pdf", playbook="reissued-rfp", previous=new.doc_id, issue_date="2026-09-20")
    again = await read(bid, third.no, ScriptedClient(handler), FAST)
    assert json.loads(again.paths.meta.read_text())["carried_prompts"] == meta["carried_prompts"]  # the same wordings, carried on


async def test_a_reissue_of_a_result_stored_before_wordings_were_recorded_carries_unknown(tmp_path):
    bid, old = await two_versions(tmp_path)
    meta_path = stored_of(bid.layout, bid.document(old.no)).paths.meta
    meta = json.loads(meta_path.read_text())
    meta_path.write_text(json.dumps({k: v for k, v in meta.items() if k != "prompts"}))  # an old result
    _, saved, _ = await reissue_it(bid, old)
    carried = json.loads(saved.paths.meta.read_text())["carried_prompts"]
    assert carried and all(v == ["unknown"] for v in carried.values())


HOURS = ("The vendor must provide 40 hours of training.", "The vendor must provide more on request.",
         "Proposals are due March 3, 2027.")
MORE = "The vendor must provide more than 40 hours of training on request."


def naming(req):
    """`handler`, except that the "more on request" unit is stated with the hours of the unit before it, which it names."""
    out = []
    before = ""
    for line in handler(req).splitlines():
        uid, _, rest = line.partition("|")
        out.append(f"{uid}|{MORE}|{before}" if task_name(req) == "STATE" and rest == HOURS[1] else line)
        before = uid
    return "\n".join(out) + "\n"


async def hours_then_reissue(tmp_path, lines):
    bid = new_bid(tmp_path)
    old = put(bid, pdf(*HOURS), "RFP-1.pdf", issue_date="2026-07-20")
    before = await read(bid, old.no, ScriptedClient(naming), FAST)
    was = {f["source_text"]: f for f in before.facts()}[HOURS[1]]
    assert was["text"] == MORE and [u["text"] for u in was["uses"]] == [HOURS[0]]
    _, saved, _ = await reissue_it(bid, old, lines=lines, client=ScriptedClient(naming))
    return saved


async def test_a_carried_statement_keeps_the_units_it_uses(tmp_path):
    saved = await hours_then_reissue(tmp_path, (*HOURS[:2], "Proposals are due March 9, 2027."))
    fact = {f["source_text"]: f for f in saved.facts()}[HOURS[1]]
    assert fact["text"] == MORE and fact["text_from"] == "model"
    assert [(u["doc_id"], u["text"]) for u in fact["uses"]] == [(saved.doc_id, HOURS[0])]
    assert saved.report()["statements_refused"] == []


async def test_a_carried_statement_whose_used_unit_changed_shows_the_source_words(tmp_path):
    saved = await hours_then_reissue(tmp_path, ("The vendor must provide 60 hours of training.", *HOURS[1:]))
    fact = {f["source_text"]: f for f in saved.facts()}[HOURS[1]]
    assert fact["text"] == HOURS[1] and fact["text_from"] == "rfp" and "uses" not in fact
    assert [r["reason"] for r in saved.report()["statements_refused"]] == ["figure not in its units: 40"]
