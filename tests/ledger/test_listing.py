"""The pure functions behind the fact lists: views, filters, items, computed fields, the overview counts, the timeline and the
CSV. No file, no model."""

import csv
import io

import pytest

from fact_extractor.ledger import document_order, listing, normalize
from fact_extractor.ledger.records import id_position


def fact(cat, text, cites=(), flags=(), status="valid", **kw):
    return {
        "fact_id": kw.pop("fact_id", f"f_{text[:6]}"), "doc_id": "rfp-1", "run_id": "run_x",
        "category": cat, "text": text, "flags": list(flags), "status": status, "note": kw.pop("note", ""),
        "source_call": kw.pop("source_call", "A"), "problems": kw.pop("problems", []),
        "conflicts": kw.pop("conflicts", []), "unresolved_ids": [],
        "citations": [
            {"id": i, "page": p, "page_label": str(p), "section": f"S{p}", "text": t, "bbox": [10, 10, 100, 20]}
            for i, p, t in cites
        ],
        **kw,
    }


RECORDS = normalize([
    fact("R", "Vendor must keep 24/7 support", [("p3.10", 3, "The vendor must provide support.")],
         flags=["mandatory"], problems=["number 24 not in cited text"], status="needs_review"),
    fact("D", "Proposals due 2027-03-03", [("p1.2", 1, "Proposals are due March 3, 2027.")]),
    fact("C", "Unlimited liability", [("p3.4", 3, "Liability is unlimited.")], flags=["risk"]),
    fact("Q", "Due date 2027-03-03 vs 2027-03-05",
         [("p1.2", 1, "Proposals are due March 3, 2027."), ("p5.1", 5, "Due March 5, 2027.")], status="valid"),
    fact("D", "Due 2027-03-05", [("p5.1", 5, "Due March 5, 2027.")], status="conflict", flags=["unclear"]),
    fact("R", "Heading fact", [("p3.h1", 3, "3. Requirements")]),
    fact("G", "Must be licensed in NY", [("p2.t1r2", 2, "License: NY | Required: Yes")]),
    fact("X", "Late proposals rejected", [("p3.4", 3, "Liability is unlimited.")]),
])


def texts(rs):
    return [r["text"] for r in rs]


def keep(records, **kw):
    return listing.filtered(records, listing.Filters(**kw))


# --- normalize and the document order (they moved to ledger/records.py with the listing) ---------------------


def test_normalize_fills_missing_fields():
    (r,) = normalize([{"category": "B", "text": "t", "citations": [{"id": "p1.1", "page": 1}]}])
    assert r["flags"] == [] and r["status"] == "valid" and r["fact_id"] == "1" and r["note"] == ""
    assert r["citations"][0]["page_label"] == "1" and r["citations"][0]["bbox"] is None


def test_normalize_gives_every_citation_a_document_and_the_new_fields():
    (r,) = normalize([{
        "category": "B", "text": "t", "doc_id": "RFP-1",
        "citations": [{"id": "p1.1", "page": 1}, {"id": "p2.1", "page": 2, "doc_id": "ADD-1", "speaker": "Ann", "side": "buyer", "level": 2}],
    }])
    a, b = r["citations"]
    assert (a["doc_id"], a["doc_no"], a["speaker"], a["side"], a["level"], a["visibility"]) == ("RFP-1", 0, "", "", 0, "external")
    assert (b["doc_id"], b["speaker"], b["side"], b["level"]) == ("ADD-1", "Ann", "buyer", 2)


def test_document_order():
    order = texts(document_order(RECORDS))
    assert order.index("Proposals due 2027-03-03") < order.index("Must be licensed in NY")
    # p3.h1 before p3.4 before p3.10 (numeric, not text order)
    assert order.index("Heading fact") < order.index("Unlimited liability") < order.index("Vendor must keep 24/7 support")
    uncited = normalize([{"category": "R", "text": "none", "citations": []}])
    assert texts(document_order(uncited + RECORDS))[-1] == "none"
    assert id_position("p12.4") < id_position("p12.10") < id_position("p12.h10") < id_position("p12.t10r1")


def test_document_order_puts_the_document_first_in_a_bid():
    later = normalize([fact("D", "from the second", [("p1.1", 1, "x")], doc_no=2)])
    first = normalize([fact("D", "from the first", [("p9.1", 9, "x")], doc_no=1)])
    assert texts(document_order(later + first)) == ["from the second", "from the first"]  # by the order the documents appear


def test_document_order_with_some_records_lacking_a_doc_no_puts_those_first_then_the_documents_in_order():
    recs = normalize([
        {"category": "B", "text": "b", "citations": [{"id": "p2.1", "page": 2}]},
        {"category": "B", "text": "none", "citations": []},
        {"category": "B", "text": "a", "citations": [{"id": "p1.10", "page": 1}]},
        {"category": "B", "text": "c", "citations": [{"id": "p1.2", "page": 1}]},
    ])
    assert texts(document_order(recs)) == ["c", "a", "b", "none"]
    recs[0]["doc_no"], recs[2]["doc_no"] = 5, 7
    assert texts(document_order(recs)) == ["c", "none", "b", "a"]


# --- filters ----------------------------------------------------------------------------------------------------


def test_filter_each_alone():
    assert set(texts(keep(RECORDS, categories=("D",)))) == {"Proposals due 2027-03-03", "Due 2027-03-05"}
    assert texts(keep(RECORDS, statuses=("needs_review",))) == ["Vendor must keep 24/7 support"]
    assert set(texts(keep(RECORDS, flags=("risk", "unclear")))) == {"Unlimited liability", "Due 2027-03-05"}
    # search covers the cited text, case-insensitively
    assert set(texts(keep(RECORDS, q="LIABILITY"))) == {"Unlimited liability", "Late proposals rejected"}
    assert set(texts(keep(RECORDS, pages=(5, 5)))) == {"Due date 2027-03-03 vs 2027-03-05", "Due 2027-03-05"}
    assert len(keep(RECORDS)) == len(RECORDS)
    assert texts(keep(RECORDS, categories=())) == texts(document_order(RECORDS))  # empty means no filter


def test_search_is_trimmed_and_an_empty_search_does_not_filter():
    assert len(keep(RECORDS, q="   ")) == len(RECORDS)
    assert texts(keep(RECORDS, q="  heading  ")) == ["Heading fact"]
    assert keep(RECORDS, q="no such words anywhere") == []


def test_filter_combined():
    got = keep(RECORDS, categories=("D", "Q"), statuses=("valid",), q="due", pages=(1, 1))
    assert set(texts(got)) == {"Proposals due 2027-03-03", "Due date 2027-03-03 vs 2027-03-05"}
    assert keep(RECORDS, categories=("R",), flags=("risk",)) == []


def test_filter_pages_match_any_citation_and_skip_uncited_facts():
    uncited = normalize([{"category": "R", "text": "none", "citations": []}])
    assert keep(uncited, pages=(1, 99)) == []
    assert keep(uncited) == uncited
    assert "Due date 2027-03-03 vs 2027-03-05" in texts(keep(RECORDS, pages=(5, 9)))  # its second citation is on page 5


def test_categories_filter_can_be_left_out_for_the_counts():
    f = listing.Filters(categories=("D",), statuses=("valid",))
    assert len(listing.filtered(RECORDS, f)) == 1
    others = listing.filtered(RECORDS, f, with_categories=False)
    assert {r["category"] for r in others} > {"D"} and all(r["status"] == "valid" for r in others)


def test_deleted_edited_split_docs_and_levels():
    recs = normalize([  # the ledger gives every fact its origin ("extracted" unless a person added it)
        fact("R", "gone", fact_id="a", deleted=True, origin="extracted"),
        fact("R", "edited", fact_id="b", edited=True, origin="extracted"),
        fact("R", "added", fact_id="c", origin="user"),
        fact("R", "extracted", fact_id="d", origin="extracted"),
        fact("R", "split", fact_id="e", votes=["R", "C"], origin="extracted"),
        fact("R", "unanimous", fact_id="f", votes=["R", "R"], origin="extracted"),
        fact("R", "doc2", fact_id="g", doc_no=2, level=3, origin="extracted"),
    ])
    ids = lambda **kw: sorted(r["fact_id"] for r in keep(recs, **kw))
    assert ids() == ["b", "c", "d", "e", "f", "g"]  # deleted ones are hidden
    assert ids(include_deleted=True) == ["a", "b", "c", "d", "e", "f", "g"]
    assert ids(edited=True) == ["b", "c"]  # edited, or added by a person
    assert ids(split_only=True) == ["e"] and listing.is_split(recs[4]) and not listing.is_split(recs[5])
    assert ids(docs=(2,)) == ["g"] and ids(levels=(3,)) == ["g"] and ids(docs=(1, 3)) == []


def test_bid_and_after_award_views():
    def rec(text, *flags, cat="C"):
        return normalize([{"category": cat, "text": text, "citations": [], "flags": list(flags)}])[0]

    gate = rec("Hold an NC licence at submission", cat="G")
    cert = rec("Send the certificate of insurance after award", "post-award")
    limit = rec("Maintain general liability of $1,000,000 per occurrence", "post-award")
    indemnity = rec("Indemnify the City without limit", "risk", "post-award")
    recs = [gate, cert, limit, indemnity]
    assert keep(recs, view="Bid") == [gate, limit, indemnity]  # amounts and risks stay in the bid view
    assert keep(recs, view="After award") == [cert, limit, indemnity]
    assert keep(recs, view="All") == recs
    assert [r["text"] for r in recs if listing.affects_bid(r)] == [limit["text"], indemnity["text"]]
    assert [listing.in_view(r, "Bid") for r in recs] == [True, False, True, True]
    # A build made before the flag existed: the bid view hides nothing.
    assert keep(RECORDS, view="Bid") == document_order(RECORDS) and keep(RECORDS, view="After award") == []


def test_with_computed_adds_the_three_booleans():
    post = normalize([fact("O", "Winner pays tax of $5,000", flags=["post-award", "risk"], votes=["O", "R"])])[0]
    plain = normalize([fact("D", "Due 2027-03-05")])[0]
    got = listing.with_computed(post)
    assert (got["post_award"], got["affects_bid"], got["split"]) == (True, True, True)
    assert got["text"] == post["text"] and "post_award" not in post  # the record itself is not changed
    got = listing.with_computed(plain)
    assert (got["post_award"], got["affects_bid"], got["split"]) == (False, False, False)


# --- items ------------------------------------------------------------------------------------------------------


def grouped(text, page, gid="", kind="", title="", **kw):
    r = fact("R", text, [(f"p{page}.1", page, text)])
    return normalize([{**r, "group_id": gid, "group_kind": kind, "group_title": title, **kw}])[0]


def test_items_collapse_groups_in_place():
    a = grouped("Provide a bond", 1)
    b = grouped("Scope includes module A", 2, "g1", "list", "Modules in scope")
    c = grouped("Questions due 2027-03-01", 3, "g2", "same", "Questions due 2027-03-01")
    d = grouped("Scope includes module B", 4, "g1", "list", "Modules in scope")
    e = grouped("Questions due 2027-03-01", 5, "g2", "same", "Questions due 2027-03-01")
    got = listing.make_items([a, b, c, d, e])
    assert [(i.kind, i.title, len(i.facts)) for i in got] == [
        ("fact", "Provide a bond", 1), ("list", "Modules in scope", 2), ("same", "Questions due 2027-03-01", 2)]
    assert [listing.page_labels(f) for f in got[1].facts] == ["2", "4"]  # was `Item.pages()`: a method of the old item
    # With the other members filtered out, a grouped fact is shown as the plain fact it is.
    assert [(i.kind, len(i.facts)) for i in listing.make_items([a, b, c])] == [("fact", 1), ("fact", 1), ("fact", 1)]
    assert listing.make_items([]) == []


def test_a_group_without_a_kind_is_a_list_titled_by_its_first_fact():
    a, b = grouped("one", 1, "g"), grouped("two", 2, "g")
    (item,) = listing.make_items([a, b])
    assert (item.kind, item.title) == ("list", "one")


def test_a_group_shows_its_governing_member_first():
    old = grouped("Due March 3", 1, "g", "same", "Due date", doc_no=1, level=3)
    new = grouped("Due March 9", 1, "g", "same", "Due date", doc_no=2, level=3)
    top = grouped("Due March 5", 1, "g", "same", "Due date", doc_no=3, level=1)
    old["flags"] = ["replaced"]
    (item,) = listing.make_items([old, new, top])
    assert [f["text"] for f in item.facts] == ["Due March 5", "Due March 9", "Due March 3"]  # level, then the later document; replaced last


def test_a_group_whose_members_are_all_replaced_is_shown_as_plain_facts():
    a = grouped("Due March 3", 1, "g", "same", "Due date", doc_no=1, level=3)
    b = grouped("Due March 4", 2, "g", "same", "Due date", doc_no=2, level=3)
    a["flags"] = b["flags"] = ["replaced"]
    assert [(i.kind, len(i.facts)) for i in listing.make_items([a, b])] == [("fact", 1), ("fact", 1)]


# --- overview ---------------------------------------------------------------------------------------------------


def test_overview_sections():
    def rec(cat, text, page, fid, **kw):
        r = fact(cat, text, [(f"p{page}.1", page, text)])
        return normalize([{**r, "fact_id": fid, **kw}])[0]

    recs = [
        rec("B", "The buyer is the City of Springfield", 1, "b1"),
        rec("B", "There are 500 users", 2, "b2"),
        rec("G", "Hold an NC licence", 3, "g1"),
        rec("X", "Late proposals are not opened", 3, "x1"),
        rec("E", "Price: 30 points", 4, "e1", group_id="g", group_kind="list", group_title="Evaluation criteria"),
        rec("E", "Experience: 70 points", 4, "e2", group_id="g", group_kind="list", group_title="Evaluation criteria"),
        rec("E", "Presentation scored", 4, "e3"),
        rec("D", "Proposals due: 2027-03-05 14:00 ET", 5, "d1"),
        rec("D", "Questions due: 2027-02-10", 5, "d2"),
        rec("D", "Award: 30 days after presentations", 6, "d3"),
        rec("C", "Pay the stated wage", 7, "c1", flags=["unclear"]),
        rec("Q", "Unclear contradiction", 7, "q0", flags=["unclear"]),
        rec("S", "Email one PDF to the buyer", 7, "s1"),
        rec("Q", "Due 2027-03-03 vs 2027-03-05", 8, "q1"),
    ]
    recs[-1]["citations"].append({**recs[-1]["citations"][0], "id": "p9.1", "page": 9, "page_label": "9"})
    o = listing.overview(recs)
    assert set(o) == {"buyer_facts", "gates", "disqualifiers", "submission", "contradictions", "unclear", "scoring", "dates"}
    assert "summary" not in o and "buyer" not in o  # the row summaries come from the summaries API
    assert [e["text"] for e in o["buyer_facts"]] == ["The buyer is the City of Springfield", "There are 500 users"]
    assert [e["text"] for e in o["gates"]] == ["Hold an NC licence"]
    assert [e["text"] for e in o["disqualifiers"]] == ["Late proposals are not opened"]
    assert o["scoring"] == [  # a list of criteria first, then the single ones
        {"text": "Evaluation criteria", "page": "4", "children": [
            {"text": "Price: 30 points", "page": "4"}, {"text": "Experience: 70 points", "page": "4"}]},
        {"text": "Presentation scored", "page": "4", "children": []}]
    assert [e["text"] for e in o["unclear"]] == ["Pay the stated wage"]  # a contradiction is listed with the contradictions
    assert [e["text"] for e in o["submission"]] == ["Email one PDF to the buyer"]
    assert o["contradictions"] == [  # document order; the pages of a contradiction are the pages it sets against each other
        {"text": "Unclear contradiction", "page": "7", "children": []},
        {"text": "Due 2027-03-03 vs 2027-03-05", "page": "8 vs 9", "children": []}]
    assert [e["text"] for e in o["dates"]] == [  # the facts behind the Key dates summary, in document order
        "Proposals due: 2027-03-05 14:00 ET", "Questions due: 2027-02-10", "Award: 30 days after presentations"]
    assert listing.overview([]) == {k: [] for k in o}


# --- timeline ---------------------------------------------------------------------------------------------------


def test_timeline_rows_come_from_the_stored_text_in_time_order():
    recs = normalize([
        fact("D", "Award expected 30 days after presentations", [("p5.1", 5, "x")], fact_id="f_u"),
        fact("D", "Proposals due Thu 24 Jun 2027 at 14:00", [("p1.2", 1, "x")], flags=["replaced"], fact_id="f_a"),
        fact("D", "Questions close 2027-03-01 and answers follow 2027-03-09", [("p2.1", 2, "x")], fact_id="f_b"),
        fact("D", "Revised proposals due 24 Jun 2027", [("p3.1", 3, "x")], fact_id="f_c"),
    ])
    recs[2]["citations"][0].update(doc_no=2, visibility="internal")
    rows = listing.timeline(recs)
    assert [r["fact_id"] for r in rows] == ["f_b", "f_a", "f_c", "f_u"]  # earliest date; undated last
    b, a, _, u = rows
    assert (b["date"], b["label"], b["time"], b["page"]) == ("2027-03-01", "Mon 1 Mar 2027", "", "2")
    assert (a["date"], a["label"], a["time"], a["replaced"]) == ("2027-06-24", "Thu 24 Jun 2027", "14:00", True)
    assert (b["doc_no"], b["internal"], a["doc_no"], a["internal"]) == (2, True, 0, False)
    assert (u["date"], u["label"], u["time"]) == ("", "", "")
    assert set(b) == {"fact_id", "date", "label", "time", "text", "page", "replaced", "doc_no", "internal"}


def test_timeline_of_nothing_and_of_an_uncited_fact():
    assert listing.timeline([]) == []
    (row,) = listing.timeline(normalize([fact("D", "Due 2027-03-05")]))
    assert row["internal"] is False and row["doc_no"] == 0 and row["page"] == ""


def test_when_reads_the_first_date_and_a_time_only_for_a_single_date():
    assert listing.when("Due 2027-03-05 at 14:00") == ("2027-03-05", "Fri 5 Mar 2027", "14:00")
    assert listing.when("Between 2027-03-05 and 2027-03-09 at 14:00")[2] == ""
    assert listing.when("no date here") == ("", "", "")


# --- the CSV ----------------------------------------------------------------------------------------------------


def test_csv_columns_and_encoding():
    cafe = normalize([fact("B", "Café — Zürich", [("p1.1", 1, "a"), ("p2.1", 2, "b")])])[0]
    raw = listing.to_csv([RECORDS[0], cafe])
    assert raw.startswith(b"\xef\xbb\xbf")
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    assert tuple(rows[0]) == (*listing.CSV_COLUMNS, *listing.BID_COLUMNS)  # a bid's CSV also names the document, level, visibility
    assert listing.BID_COLUMNS == ("document", "level", "visibility")
    assert rows[0]["category_name"] == "requirement" and rows[0]["flags"] == "mandatory"
    assert rows[0]["problems"] == "number 24 not in cited text"
    assert rows[1]["text"] == "Café — Zürich"
    assert rows[1]["page_labels"] == "1; 2" and rows[1]["citation_ids"] == "p1.1; p2.1"
    assert rows[1]["source_text"] == "a / b" and rows[1]["sections"] == "S1; S2"
    assert rows[1]["document"] == "rfp-1" and rows[1]["level"] == "" and rows[1]["visibility"] == "external"


def test_csv_of_no_facts_is_the_header_alone():
    raw = listing.to_csv([])
    assert raw.startswith(b"\xef\xbb\xbf") and len(raw.decode("utf-8-sig").splitlines()) == 1


def test_csv_quotes_commas_quotes_and_newlines():
    odd = normalize([fact("S", 'Submit by post, "sealed"\nin two copies')])
    (row,) = csv.DictReader(io.StringIO(listing.to_csv(odd).decode("utf-8-sig")))
    assert row["text"] == 'Submit by post, "sealed"\nin two copies'


def test_csv_row_marks_a_fact_with_an_internal_citation_and_gives_the_level():
    r = normalize([fact("D", "Due", [("p1.1", 1, "x"), ("p2.1", 2, "y")], level=2)])[0]
    r["citations"][1]["visibility"] = "internal"
    assert listing.csv_row(r)["visibility"] == "internal" and listing.csv_row(r)["level"] == "2"


def test_external_view_drops_internal_citations_and_the_facts_that_cite_only_those():
    def with_cites(fid, *visibilities):
        r = normalize([fact("D", f"fact {fid}", [(f"p{i}.1", i, f"source {i}") for i, _ in enumerate(visibilities, 1)], fact_id=fid)])[0]
        for c, v in zip(r["citations"], visibilities, strict=True):
            c["visibility"] = v
        return r

    both, internal, external = with_cites("m", "external", "internal"), with_cites("i", "internal"), with_cites("e", "external")
    none = normalize([fact("D", "no citation", fact_id="n")])[0]
    got = listing.external_view([both, internal, external, none])
    assert [r["fact_id"] for r in got] == ["m", "e", "n"]  # a fact that never had a citation stays
    assert [c["id"] for c in got[0]["citations"]] == ["p1.1"]
    assert len(both["citations"]) == 2  # the input is not changed
    assert got[1] is external and got[2] is none  # a fact with nothing to drop is passed as it is
    assert listing.external_view([]) == []
    text = listing.to_csv(got).decode("utf-8-sig")
    assert "source 2" not in text and "internal" not in text and "source 1" in text


@pytest.mark.parametrize("view", ["Bid", "After award"])
def test_views_split_the_counts_the_lists_and_the_csv_the_same_way(view):
    recs = normalize([fact("O", "Winner pays tax of $5,000", flags=["post-award", "risk"], fact_id="p"),
                      fact("D", "Due 2027-03-05", fact_id="d"), fact("O", "Send the certificate", flags=["post-award"], fact_id="c")])
    got = keep(recs, view=view)
    assert len(list(csv.DictReader(io.StringIO(listing.to_csv(got).decode("utf-8-sig"))))) == len(got)
    assert {r["fact_id"] for r in got} == ({"p", "d"} if view == "Bid" else {"p", "c"})
