"""What the pages show besides text (DECISIONS 1.17), through the API on a really read Word document: a picture taken
from the file, a document's pictures and their readings, a whole table joined over a page break, citation kinds, and the
pictures and tables an Overview row's facts come from."""

import io
import json

import docx
import pymupdf
import pytest
from apikit import client, create_app, make_services, settings_for
from conftest import ScriptedClient, task_name
from docx.shared import Cm

from fact_extractor.bid import intake, process
from fact_extractor.bid.manifest import create_bid
from fact_extractor.store import Layout, ResultStore

from fact_extractor.api.exhibits import row_exhibits, table_view
from fact_extractor.domain.units import Unit
from fact_extractor.extract.pictures import PictureReader
from fact_extractor.llm import Scripted

READING = json.dumps({"kind": "chart", "carries_information": True, "title": "Spend by year",
                      "lines": ["2025: 40,000 dollars", "2026: 50,000 dollars"]})
LOGO = json.dumps({"kind": "logo_or_decoration", "carries_information": False, "title": "Buyer logo", "lines": []})


def _png(shade: int) -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 300, 150), False)
    pix.set_rect(pix.irect, (shade, 100, 160))
    return bytes(pix.tobytes("png"))


def _word() -> bytes:
    d = docx.Document()
    d.add_paragraph("Their budget is 90,000 dollars.")
    d.add_picture(io.BytesIO(_png(20)), width=Cm(8))
    d.add_picture(io.BytesIO(_png(200)), width=Cm(3))
    d.add_paragraph("Table 2: User counts by module.")
    t = d.add_table(rows=3, cols=3)
    for c, v in zip([c for r in t.rows for c in r.cells], ["Module", "Users", "Limited", "Billing", "40", "50", "Payroll", "12", ""]):
        c.text = v
    out = io.BytesIO()
    d.save(out)
    return out.getvalue()


def _no_points(req) -> str:
    """Every unit states no point: enough for a document to be read and stored."""
    if task_name(req) != "LABEL":
        return "END|0\n"
    ids = [i.strip() for i in req.task.splitlines()[2].split(",")]
    return "".join(f"{i}|-\n" for i in ids) + f"END|{len(ids)}\n"


@pytest.fixture
async def api(tmp_path):
    bid = create_bid(Layout(tmp_path), "Exhibits", "deal-1")
    d = intake.add_document(bid, _word(), "rfp.docx")
    intake.update_document(bid, d.no, confirmed=True, playbook="deal-notes", issue_date="2026-08-14")
    opts = process.Options(pictures=PictureReader(Scripted(readings=[READING, LOGO]), bid.layout))
    await process.Reader(bid, ScriptedClient(_no_points), ResultStore(bid.layout), opts=opts).extract(d.no)
    async with client(create_app(settings_for(tmp_path), make_services(tmp_path))) as c:
        yield c, f"/api/bids/{bid.bid_id}/documents/{d.no}"


async def test_a_picture_is_served_from_the_file_and_a_reading_gives_its_picture(api):
    c, doc = api
    r = await c.get(f"{doc}/pictures/p1.f1.png")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.content == _png(20)
    again = await c.get(f"{doc}/pictures/p1.f1.2.png")  # a reading line's ID gives its picture
    assert again.status_code == 200 and again.content == r.content
    assert (await c.get(f"{doc}/pictures/p1.f9.png")).status_code == 404
    assert (await c.get(f"{doc}/pictures/p1.1.png")).status_code == 404


async def test_a_picture_of_a_document_whose_uploaded_file_is_gone_is_a_404_that_says_so(api, tmp_path):
    c, doc = api
    [uploaded] = tmp_path.rglob("*rfp.docx")
    uploaded.unlink()
    r = await c.get(f"{doc}/pictures/p1.f1.png")
    assert r.status_code == 404 and r.json()["detail"] == "the uploaded file of this document is missing"


async def test_a_documents_pictures_come_with_their_reading_and_state(api):
    c, doc = api
    got = (await c.get(f"{doc}/pictures")).json()["pictures"]
    assert [(p["id"], p["state"], p["kind"], p["title"], [line["id"] for line in p["lines"]]) for p in got] == [
        ("p1.f1", "read", "chart", "Spend by year", ["p1.f1.1", "p1.f1.2"]),
        ("p1.f2", "set_aside", "logo_or_decoration", "Buyer logo", []),
    ]


async def test_the_whole_table_comes_with_its_caption_and_cells(api):
    c, doc = api
    got = (await c.get(f"{doc}/tables/p1.t1r2")).json()
    assert got["caption"] == "Table 2: User counts by module."
    assert got["header"] == ["Module", "Users", "Limited"]
    assert [(r["id"], r["cells"]) for r in got["rows"]] == [("p1.t1r1", ["Billing", "40", "50"]), ("p1.t1r2", ["Payroll", "12", ""])]
    assert (await c.get(f"{doc}/tables/p1.1")).status_code == 404


def _row(uid: str, page: int, text: str) -> Unit:
    return Unit(uid, "table_row", text, page, str(page), "Users")


def test_a_table_continued_on_the_next_page_is_one_table_and_the_next_table_is_not() -> None:
    units = [
        Unit("p7.1", "sentence", "Table 2: User Counts", 7, "7", "Users"),
        _row("p7.t1r1", 7, "Module: Finance | Users: 35"), _row("p7.t1r2", 7, "Module: Payroll | Users: 100"),
        Unit("p8.f1", "picture", "(picture)", 8, "8", "Users"),
        _row("p8.t1r1", 8, "Module: Billing | Users: 40 | Limited: 50"),
        Unit("p8.1", "sentence", "Table 3: Employees", 8, "8", "Users"),
        _row("p8.t2r1", 8, "Employee: Full time | Count: 2,459"),
    ]
    got = table_view(units, "p8.t1r1")
    assert [r.id for r in got.rows] == ["p7.t1r1", "p7.t1r2", "p8.t1r1"] and got.pages == [7, 8]
    assert got.header == ["Module", "Users", "Limited"] and got.rows[0].cells == ["Finance", "35", ""]
    assert got.caption == "Table 2: User Counts"
    assert [r.id for r in table_view(units, "p8.t2r1").rows] == ["p8.t2r1"]


def test_an_overview_row_shows_the_pictures_its_facts_were_read_from_and_tables_with_two_cited_rows() -> None:
    units = [_row("p7.t1r1", 7, "Module: Finance | Users: 35"), _row("p7.t1r2", 7, "Module: Payroll | Users: 100"),
             _row("p8.t1r1", 8, "Module: Billing | Users: 40")]
    cite = lambda uid, no=1: {"id": uid, "doc_no": no, "page_label": uid[1]}  # noqa: E731
    facts = [{"citations": [cite("p4.f1.5"), cite("p4.f1.6"), cite("p7.t1r2")]}, {"citations": [cite("p8.t1r1"), cite("p2.3")]},
             {"citations": [cite("p3.t1r1", 2)]}]
    assert row_exhibits(facts, lambda no: units if no == 1 else []) == [
        {"kind": "picture", "doc_no": 1, "picture": "p4.f1", "page_label": "4"},
        {"kind": "table", "doc_no": 1, "row": "p7.t1r1", "rows_cited": 2},  # two cited rows, one table over two pages
    ]


def test_a_citation_says_what_its_unit_is_and_a_readings_picture() -> None:
    from fact_extractor.api.views import fact_view
    from ledger_kit import cite, fact

    f = fact("f_1", "B", "Scope", [cite(uid, 4, "x") for uid in ("p4.12", "p4.f1", "p4.f1.3", "p8.t1r2", "p4.h1", "odd")])
    got = [(c.id, c.kind, c.picture) for c in fact_view(f).citations]
    assert got == [("p4.12", "sentence", ""), ("p4.f1", "picture", "p4.f1"), ("p4.f1.3", "reading", "p4.f1"),
                   ("p8.t1r2", "table_row", ""), ("p4.h1", "heading", ""), ("odd", "", "")]
