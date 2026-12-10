"""chat/contents.py and its uses: the contents page, where a list item or table row sits, the rest of its list, and the check on a
plan that says nothing was found. Plain data, no model."""

import pytest
from chatkit import ctx_of, summaries, use
from ledger_kit import make_ledger
from ledger_kit import FACTS

from fact_extractor.chat import contents as CT
from fact_extractor.chat.errors import ToolError
from fact_extractor.chat.points import DocInfo
from fact_extractor.chat.search import Corpus, Query, search_one
from fact_extractor.domain.units import Unit
from fact_extractor.matrix.model import Block, Part
from fact_extractor.structure import build_map

DOCS = {1: DocInfo("rfp.pdf", "rfp"), 2: DocInfo("notes.md", "deal-notes")}


def unit(uid, kind, text="A sentence."):
    return Unit(uid, kind, text, int(uid[1:].split(".")[0]), "", "")


def rfp():
    """A document: a lead, a scope section with a sentence, a list of 3 items, then a table of 2 rows."""
    return build_map([unit("p1.1", "sentence"), unit("p1.h1", "heading", "3. Scope"), unit("p1.2", "sentence"),
                      unit("p1.h2", "heading", "3.17. Proposal Format"), unit("p1.3", "sentence", "Include:"),
                      unit("p2.1", "list_item", "1. Contact"), unit("p2.2", "list_item", "2. Legal"),
                      unit("p3.1", "list_item", "3. Price"), unit("p3.t1r1", "table_row", "Item: A | Cost: 1"),
                      unit("p3.t1r2", "table_row", "Item: B | Cost: 2")])


def test_contents_page_lines():
    page = CT.contents_text({1: rfp(), 2: build_map([unit("p1.1", "sentence"), unit("p1.2", "sentence")])}, DOCS)
    assert page.splitlines() == [
        CT.HEADER,
        "d1 RFP · rfp.pdf",
        "(no heading) · p1 · 1 sentence",
        "3 Scope · p1 · 1 sentence",
        "  3.17 Proposal Format · p1–3 · a list of 3 items, a table of 2 rows, 1 sentence",
        "d2 deal notes · notes.md",
        "(no heading) · p1 · 2 sentences",
    ]


def purposes_of_rfp():
    """What BLOCKS found in rfp(): three blocks, and a PART line citing the second item of the list."""
    blocks = (Block("rfp|front", 1, "Front matter", "background", "p1.1", ("p1.1",)),
              Block("rfp|3", 1, "3 Scope", "scope", "p1.h1", ("p1.h1", "p1.2")),
              Block("rfp|3.17", 1, "3.17 Proposal Format", "instructions", "p1.h2",
                    ("p1.h2", "p1.3", "p2.1", "p2.2", "p3.1", "p3.t1r1", "p3.t1r2")))
    return CT.DocPurposes(blocks, (Part("Section 1", "", "Section 1", "Contact", "", 1, "p2.2"),))


def test_each_section_line_says_what_its_block_is_for_and_whether_it_names_the_proposals_parts():
    page = CT.contents_text({1: rfp(), 2: build_map([unit("p1.1", "sentence")])}, DOCS, {1: purposes_of_rfp()})
    assert page.splitlines() == [
        CT.HEADER,
        "d1 RFP · rfp.pdf",
        "(no heading) · p1 · 1 sentence · background",
        "3 Scope · p1 · 1 sentence · scope",
        "  3.17 Proposal Format · p1–3 · a list of 3 items, a table of 2 rows, 1 sentence · instructions · names the proposal's parts",
        "d2 deal notes · notes.md",
        "(no heading) · p1 · 1 sentence",
    ]


def test_a_section_inside_a_block_has_the_kind_of_the_block_it_sits_in():
    units = [unit("p1.h1", "heading", "4. Evaluation"), unit("p1.1", "sentence"), unit("p1.h2", "heading", "4.1. Price"), unit("p1.2", "sentence")]
    blocks = (Block("rfp|4", 1, "4. Evaluation", "evaluation", "p1.h1", ("p1.h1", "p1.1", "p1.h2", "p1.2")),)
    page = CT.contents_text({1: build_map(units)}, DOCS, {1: CT.DocPurposes(blocks, ())})
    assert page.splitlines()[2:] == ["4 Evaluation · p1 · 1 sentence · evaluation", "  4.1 Price · p1 · 1 sentence · evaluation"]


def test_a_document_with_no_headings_lists_its_blocks_instead_of_one_line():
    units = [unit("p1.1", "sentence"), unit("p1.2", "sentence"), unit("p4.t1r1", "table_row", "Item: B-1 | Price: 1"),
             unit("p4.t1r2", "table_row", "Item: B-2 | Price: 2")]
    blocks = (Block("form|cover", 1, "Cover", "background", "p1.1", ("p1.1", "p1.2")),
              Block("form|B", 1, "Attachment B. Price Form", "return form", "p4.t1r1", ("p4.t1r1", "p4.t1r2")))
    holds = {"form|cover": "2 sentences", "form|B": "a table of 2 rows"}
    page = CT.contents_text({1: build_map(units)}, DOCS, {1: CT.DocPurposes(blocks, (), holds)})
    assert page.splitlines()[1:] == ["d1 RFP · rfp.pdf", "Cover · background · 2 sentences", "Attachment B. Price Form · return form · a table of 2 rows"]
    assert CT.contents_text({1: build_map(units)}, DOCS, {1: CT.DocPurposes((), ())}).splitlines()[2] == "(no heading) · p1–4 · a table of 2 rows, 2 sentences"


def test_with_no_blocks_stored_the_page_is_as_before():
    maps = {1: rfp()}
    assert CT.contents_text(maps, DOCS, {}) == CT.contents_text(maps, DOCS) == CT.contents_text(maps, DOCS, None)
    assert "instructions" not in CT.contents_text(maps, DOCS, {})


def test_contents_page_of_a_bid_with_no_maps_is_empty():
    assert CT.contents_text({}, DOCS) == ""


def test_a_long_bid_shows_only_the_top_two_levels():
    units = [unit(f"p{n}.h1", "heading", f"{n}.1.1 Deep {n}") for n in range(1, 60)]
    units += [unit(f"p{n}.h2", "heading", f"{n}.1 Mid {n}") for n in range(60, 120)]
    units += [unit(f"p{n}.h3", "heading", f"{n} Top {n}") for n in range(120, 180)]
    page = CT.contents_text({1: build_map(units)}, DOCS)
    assert "Top 120" in page and "Mid 60" in page and "Deep 1" not in page
    assert page.splitlines()[-1] == "(59 deeper sections are not listed.)"


def test_a_short_bid_shows_every_level():
    page = CT.contents_text({1: build_map([unit("p1.h1", "heading", "1.1.1 Deep")])}, DOCS)
    assert "    1.1.1 Deep · p1 · empty" in page and "deeper" not in page


def test_a_bid_with_no_documents_has_no_maps(tmp_path):
    assert CT.maps_of(make_ledger(tmp_path)) == {}


# --- where, and the rest of the list ---------------------------------------------------------------------------------------


def fact(fid, uid, text, *, doc_no=1, category="R"):
    cite = {"id": uid, "page": 2, "page_label": "2", "section": "3.17. Proposal Format", "text": text, "doc_no": doc_no}
    return {"fact_id": fid, "category": category, "text": text, "citations": [cite], "flags": [], "status": "valid", "edited": False,
            "deleted": False, "relations": [], "group_id": "", "group_kind": "", "group_title": "", "doc_no": doc_no}


ITEMS = [fact("f_1", "p2.1", "1. Contact", category="S"), fact("f_2", "p2.2", "2. Legal", category="R"),
         fact("f_3", "p3.1", "3. Price", category="C"), fact("f_a", "p3.t1r1", "Item A costs 1"), fact("f_x", "p1.2", "A scope fact")]


def corpus(facts, places):
    return Corpus(list(facts), list(facts), [], {}, DOCS, places)


def hits(query="", sent=None, section="Proposal Format"):
    c = corpus(ITEMS, CT.places_of({1: rfp()}))
    res = search_one(c, Query(query=query, section=section), sent if sent is not None else set())
    return {h["fact_id"]: h for h in res["hits"]}


def test_a_hit_at_a_list_item_or_table_row_says_where():
    found = hits("")
    assert found["f_2"]["where"] == "item 2 of 3 in 3.17 Proposal Format"
    assert found["f_a"]["where"] == "row 1 of 2 in 3.17 Proposal Format"


def test_a_fact_that_is_not_an_item_or_row_has_no_where():
    assert "where" not in hits("scope", section="")["f_x"]


def test_a_list_item_comes_with_the_other_items_of_every_category():
    got = hits("legal", section="")["f_2"]
    assert got["list_items"] == [{"fact_id": "f_1", "text": "1. Contact"}, {"fact_id": "f_3", "text": "3. Price"}]
    assert "list_items" not in hits("costs", section="")["f_a"]  # a table row is not a list item


def test_items_that_are_hits_of_the_same_result_are_not_repeated():
    assert all("list_items" not in h for h in hits().values())  # a section read whole: every item is a hit


def test_items_sent_before_are_only_their_id():
    got = hits("legal", sent={"f_1"}, section="")["f_2"]
    assert got["list_items"] == [{"fact_id": "f_1", "sent_before": True}, {"fact_id": "f_3", "text": "3. Price"}]


def test_a_long_list_gives_the_nearest_fifteen_in_order_and_says_how_many_more():
    big = build_map([unit("p1.h1", "heading", "1. L")] + [unit(f"p1.{n}", "list_item", f"{n}. x") for n in range(1, 41)])
    facts = [fact(f"f_{n}", f"p1.{n}", f"{n}. x") for n in range(1, 41)]
    out = CT.list_items(CT.places_of({1: big}), facts[19], by_unit=CT.facts_by_unit(facts), sent=set())
    ids = [r["fact_id"] for r in out["list_items"]]
    assert len(ids) == 15 and ids == sorted(ids, key=lambda i: int(i[2:])) and "f_20" not in ids
    assert {"f_13", "f_27"} <= set(ids) and out["more_list_items"] == 24


async def test_get_fact_has_where_and_the_list(tmp_path):
    ledger = make_ledger(tmp_path, ITEMS)
    ctx = ctx_of(ledger, summaries())
    ctx.places = CT.places_of({1: rfp()})
    got = await use(ctx, "get_fact", fact_id="f_2")
    assert got["where"] == "item 2 of 3 in 3.17 Proposal Format"
    assert [r["fact_id"] for r in got["list_items"]] == ["f_1", "f_3"]
    both = await use(ctx, "get_fact", fact_ids=["f_1", "f_2"])
    assert [r["fact_id"] for r in both["facts"][0]["list_items"]] == ["f_3"]  # f_2 is read in the same call


# --- the check on found --------------------------------------------------------------------------------------------------------

STEPS = {"steps": ["Answer from the lookups"], "changes": [], "answer_only": True}


def exploring(tmp_path):
    ctx = ctx_of(make_ledger(tmp_path, FACTS), summaries())
    ctx.exploring = True
    return ctx


async def test_nothing_found_is_refused_until_a_section_was_read(tmp_path):
    ctx = exploring(tmp_path)
    await use(ctx, "search", query="outline")
    with pytest.raises(ToolError, match="search and section=<its title>"):
        await use(ctx, "propose_plan", found=False, **STEPS)
    assert ctx.proposed is None


async def test_nothing_found_is_accepted_after_a_section_was_read(tmp_path):
    ctx = exploring(tmp_path)
    await use(ctx, "search", section="Schedule")
    assert (await use(ctx, "propose_plan", found=False, **STEPS))["ok"] is True


async def test_a_section_that_has_no_rows_is_not_a_read(tmp_path):
    ctx = exploring(tmp_path)
    await use(ctx, "search", section="No such heading")
    with pytest.raises(ToolError):
        await use(ctx, "propose_plan", found=False, **STEPS)


@pytest.mark.parametrize("given", [{"found": True}, {}])
async def test_found_true_or_absent_needs_no_section(tmp_path, given):
    assert (await use(exploring(tmp_path), "propose_plan", **given, **STEPS))["ok"] is True


async def test_the_last_round_before_the_plan_is_not_refused(tmp_path):
    ctx = exploring(tmp_path)
    ctx.proposing = True  # only propose_plan runs: nothing could be read
    assert (await use(ctx, "propose_plan", found=False, **STEPS))["ok"] is True


def test_a_section_named_as_the_contents_page_writes_it_finds_the_document_heading():
    from fact_extractor.chat.search import heading_key

    assert heading_key("3.17 Proposal Format") in heading_key("3.17. Proposal Format")
    assert heading_key("Proposal Format") in heading_key("3.17. Proposal Format")
    assert heading_key("5.3 Volume 1: Technical") in heading_key("5.3 Volume 1: Technical and Management Proposal")
    assert heading_key("Pricing") not in heading_key("3.17. Proposal Format")
