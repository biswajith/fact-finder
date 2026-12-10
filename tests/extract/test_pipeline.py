"""The pipeline (extract/pipeline.py): which calls it plans, what each is sent, and what comes back."""

import dataclasses

from conftest import task_name
from kit import FAST, LABELS, RFP, ids_of, run, scripted, tag_pages  # noqa: F401

from fact_extractor import playbooks
from fact_extractor.extract import Carry, chunks
from fact_extractor.extract.label import Voted
from fact_extractor.read import Heading, Page, Paragraph


def big(pages: int, per_page: int):
    return tag_pages("big", [Page(n, str(n), [Paragraph.of(" ".join(f"Sentence {n}-{k}." for k in range(per_page)))]) for n in range(1, pages + 1)])


def test_label_and_state_calls_take_whole_pages_and_check_and_xref_are_not_chunked():
    d = big(10, 30)
    parts = chunks(d, 60)
    assert [len(p) for p in parts] == [60, 60, 60, 60, 60]  # two whole pages of 30 each
    assert all(d.anchors[p[0]].page != d.anchors[parts[0][-1]].page for p in parts[1:])
    # a page is never cut, even when it is larger than the size
    assert [len(p) for p in chunks(big(3, 50), 40)] == [50, 50, 50]
    assert chunks(tag_pages("empty", []), 60) == []


async def test_the_round_is_label_times_votes_then_state_then_check_and_xref():
    d = big(4, 30)  # 120 units: 2 label calls of 60, 3 state calls of 40 (rounded to whole pages: 60, 60)
    client = scripted(labels={}, statements={})
    res = await run(d, client, dataclasses.replace(FAST, votes=2))
    names = [c["name"] for c in res.report["calls"]]
    assert names == ["LABEL1#1", "LABEL2#1", "LABEL1#2", "LABEL2#2", "STATE1", "STATE2", "CHECK", "XREF"]
    sent = {task_name(r): r for r in client.requests}
    # CHECK and XREF read the whole document in one call, with a medium effort; label and state calls are low
    assert sent["CHECK"].effort == "medium" and sent["XREF"].effort == "medium" and sent["LABEL"].effort == "low"
    assert (sent["LABEL"].max_output_tokens, sent["STATE"].max_output_tokens) == (4000, 6000)
    assert (sent["CHECK"].max_output_tokens, sent["XREF"].max_output_tokens) == (8000, 12000)
    assert "mode" not in res.report and "by_layer" not in res.report and "layers" not in res.report
    assert all(r.schema is None for r in client.requests)
    assert len({(r.system, r.document, r.cache_key) for r in client.requests}) == 1  # one cached prefix for the whole round
    assert client.requests[0].cache_key is not None and client.requests[0].cache_key.startswith("fx-")
    assert {r.task.split("\n", 1)[0] for r in client.requests} == {"TASK LABEL", "TASK STATE", "TASK CHECK", "TASK XREF"}


async def test_a_playbook_and_the_settings_decide_which_calls_run(doc):
    for cfg, expect in (
        (dataclasses.replace(FAST, statements=False), {"LABEL", "CHECK", "XREF"}),
        (dataclasses.replace(FAST, check=False, xref=False), {"LABEL", "STATE"}),
    ):
        client = scripted()
        await run(doc, client, cfg)
        assert {task_name(r) for r in client.requests} == expect
    client = scripted()
    await run(doc, client, pb=playbooks.load("call-transcript"))
    assert {task_name(r) for r in client.requests} == {"LABEL", "STATE"}  # that playbook asks for neither CHECK nor XREF


async def test_the_other_documents_keys_are_shown_to_the_label_calls(doc):
    client = scripted()
    await run(doc, client, known_keys={"proposal.due": "2024-06-10"})
    label_tasks = [r.task for r in client.requests if task_name(r) == "LABEL"]
    assert label_tasks and all("proposal.due=2024-06-10" in t for t in label_tasks)
    assert not any("proposal.due=2024" in r.task for r in client.requests if task_name(r) != "LABEL")


REFS = (
    "REF|p1.1|Section 3.15 of the RFP|none|section\nREF|p1.2|Section 9 below|none|section\nEND|2\n"
)


def refs_doc():
    return tag_pages("add", [Page(1, "1", [Heading("Addendum 1"), Paragraph.of("Section 3.15 of the RFP is deleted."),
                                            Paragraph.of("See Section 9 below.")])])


async def test_section_references_with_no_target_are_held_for_relate_on_a_change_document():
    d = refs_doc()
    ids = list(d.anchors)
    refs = REFS.replace("p1.1", ids[1]).replace("p1.2", ids[2])
    res = await run(d, scripted(labels={}, xref=refs), hold_section_refs=True)
    assert [h["unit"] for h in res.held_refs] == [ids[1], ids[2]] and {h["rule"] for h in res.held_refs} == {"absent"}
    assert not [f for f in res.facts if f["category"] == "Q"] and res.report["xref_conflicts"] == 0
    assert res.section_units == [ids[1], ids[2]]
    plain = await run(d, scripted(labels={}, xref=refs))  # on an RFP they are contradictions
    assert plain.held_refs == [] and len([f for f in plain.facts if f["category"] == "Q"]) == 2


async def test_a_reissue_asks_only_about_the_units_it_did_not_carry(doc):
    units = list(doc.anchors)
    carried = {u: Voted("R", None, [], ["R", "R", "R"]) for u in units[:10]}
    client = scripted()
    res = await run(doc, client, carry=Carry(units[10:], carried, {units[0]: "Carried statement"}))
    asked = {u for r in client.requests if task_name(r) in ("LABEL", "STATE") for u in ids_of(r)}
    assert asked == set(units[10:])
    by_unit = {f["citations"][0]["id"]: f for f in res.facts if f["category"] != "Q"}
    assert by_unit[units[1]]["category"] == "R" and by_unit[units[1]]["agreement"] == "3/3"  # carried votes
    assert len(res.labels) == len(units)


async def test_a_document_with_no_units_makes_no_label_call():
    client = scripted()
    res = await run(tag_pages("empty", []), client)
    assert res.facts == [] and res.labels == [] and not [r for r in client.requests if task_name(r) in ("LABEL", "STATE")]


async def test_the_report_counts_what_happened(doc):
    res = await run(doc, scripted(), run_id="r9")
    r = res.report
    assert (r["run_id"], r["deal_id"], r["doc_id"], r["ids"], r["pages"], r["votes"], r["playbook"]) == ("r9", "d", "rfp-001", len(doc.anchors), 3, 3, "rfp@1")
    assert r["facts"] == len(res.facts) and sum(r["by_category"].values()) == len(res.facts)
    assert r["units_coded"] == len(LABELS) - 1 and r["facts_with_statement"] + r["facts_in_rfp_words"] == r["facts"] - 1
    assert r["failed_calls"] == r["cut_calls"] == r["incomplete_calls"] == r["retried_calls"] == []
    assert r["xref"]["status"] == "ok" and r["output_tokens"] == sum(c["usage"]["output_tokens"] for c in r["calls"])
    assert res.units is doc and res.alignment == {}


async def test_the_default_run_id_has_the_old_shape(doc):
    import re

    res = await run(doc, scripted())
    assert re.fullmatch(r"run_\d{4}_\d{2}_\d{2}_[0-9a-f]{6}", res.run_id)
