"""The page image route: a PDF page of a document of the bid, with the words a fact cites highlighted. The renderer is a fake
(it records what it was asked for) except in the tests that name `MupdfRenderer`."""

import os

import pytest
from apikit import PNG, FakeRenderer, bid_with_pdf, client, create_app, make_pdf, make_services, settings_for
from apikit_facts import ALL_NO_BID, two_documents
from ledger_kit import MORE, cite, fact

from fact_extractor.api.services import MupdfRenderer
from fact_extractor.bid.manifest import Bid
from fact_extractor.read.mupdf import render_page
from fact_extractor.store import Layout

BID = "/api/bids/b1"
PAGE = f"{BID}/documents/1/pages"


async def test_page_image(c, renderer, root):
    r = await c.get(f"{PAGE}/1.png")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.content == PNG
    assert [(p.name, page, list(boxes)) for p, page, boxes in renderer.calls] == [("1_doc.pdf", 1, [])]
    assert renderer.calls[0][0] == Bid(Layout(root), "b1").paths.file("1_doc.pdf")  # the PDF the bid holds for document 1


async def test_page_image_highlights_the_cited_words(c, renderer):
    ok = await c.get(f"{PAGE}/3.png", params={"fact_id": "f_r1"})
    assert ok.status_code == 200 and ok.content == PNG
    assert [(page, list(boxes)) for _, page, boxes in renderer.calls] == [(3, [(1.0, 2.0, 30.0, 40.0)])]  # the fact's bbox on that page


async def test_a_fact_with_nothing_on_the_page_gets_the_plain_page(c, renderer):
    ok = await c.get(f"{PAGE}/2.png", params={"fact_id": "f_r1"})  # f_r1 cites page 3 only
    assert ok.status_code == 200 and list(renderer.calls[-1][2]) == []
    again = await c.get(f"{PAGE}/2.png", params={"fact_id": ""})  # an empty fact id is no fact
    assert again.status_code == 200


async def test_a_fact_that_cites_the_page_twice_highlights_both(tmp_path):
    twice = fact("f_two", "R", "Two places", [cite("p3.1", 3, "a"), {**cite("p3.2", 3, "b"), "bbox": [5, 6, 7, 8]},
                                              {**cite("p3.3", 3, "c"), "bbox": None}, cite("p2.1", 2, "elsewhere")])
    bid_with_pdf(tmp_path, [*MORE, twice])
    root, renderer = tmp_path / "runs", FakeRenderer()
    async with client(create_app(settings_for(root), make_services(root, renderer=renderer))) as c:
        assert (await c.get(f"{PAGE}/3.png", params={"fact_id": "f_two"})).status_code == 200
        assert list(renderer.calls[-1][2]) == [(1.0, 2.0, 30.0, 40.0), (5.0, 6.0, 7.0, 8.0), None]  # a citation without a box is None
        assert (await c.get(f"{PAGE}/2.png", params={"fact_id": "f_two"})).status_code == 200
        assert list(renderer.calls[-1][2]) == [(1.0, 2.0, 30.0, 40.0)]


async def test_citations_of_another_document_are_not_drawn(tmp_path):
    other = fact("f_other", "R", "From another file", [cite("p3.1", 3, "x")])
    other["citations"][0]["doc_id"] = "elsewhere"
    bid_with_pdf(tmp_path, [*MORE, other])
    root, renderer = tmp_path / "runs", FakeRenderer()
    async with client(create_app(settings_for(root), make_services(root, renderer=renderer))) as c:
        assert (await c.get(f"{PAGE}/3.png", params={"fact_id": "f_other"})).status_code == 200
        assert list(renderer.calls[-1][2]) == []


async def test_a_deleted_fact_still_draws_its_highlight(c, renderer):
    await c.delete(f"{BID}/facts/f_r1")
    assert (await c.get(f"{PAGE}/3.png", params={"fact_id": "f_r1"})).status_code == 200
    assert list(renderer.calls[-1][2]) == [(1.0, 2.0, 30.0, 40.0)]


async def test_pages_are_cached(c, renderer):
    first = await c.get(f"{PAGE}/3.png", params={"fact_id": "f_r1"})
    again = await c.get(f"{PAGE}/3.png", params={"fact_id": "f_r1"})
    assert again.content == first.content and len(renderer.calls) == 1
    await c.get(f"{PAGE}/3.png")  # without the highlight it is another image
    await c.get(f"{PAGE}/3.png")
    assert len(renderer.calls) == 2
    await c.get(f"{PAGE}/2.png")
    assert len(renderer.calls) == 3


async def test_the_cache_keeps_only_the_latest_pages(c, renderer):
    # the test services keep two images
    for page in (1, 2, 3):
        await c.get(f"{PAGE}/{page}.png")
    assert len(renderer.calls) == 3
    await c.get(f"{PAGE}/3.png")
    await c.get(f"{PAGE}/2.png")
    assert len(renderer.calls) == 3  # still held
    await c.get(f"{PAGE}/1.png")
    assert len(renderer.calls) == 4  # the oldest was dropped


async def test_a_page_is_drawn_again_when_the_file_changes(c, renderer, root):
    await c.get(f"{PAGE}/1.png")
    pdf = Bid(Layout(root), "b1").paths.file("1_doc.pdf")
    stat = pdf.stat()
    os.utime(pdf, ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000_000))
    await c.get(f"{PAGE}/1.png")
    assert len(renderer.calls) == 2


@pytest.mark.parametrize("page", [0, 4, 9, 1000])
async def test_a_page_out_of_range_is_404(c, page):
    r = await c.get(f"{PAGE}/{page}.png")
    assert r.status_code == 404 and r.json() == {"detail": f"no page {page}"}
    assert (await c.get(f"{PAGE}/{page}.png", params={"fact_id": "f_d2"})).status_code == 404


async def test_a_page_out_of_range_is_not_cached(c, renderer):
    await c.get(f"{PAGE}/9.png")
    await c.get(f"{PAGE}/9.png")
    assert renderer.calls == []  # the fake refuses it before it records


async def test_an_unknown_fact_is_404(c, renderer):
    r = await c.get(f"{PAGE}/1.png", params={"fact_id": "nope"})
    assert r.status_code == 404 and r.json() == {"detail": "no fact nope"}
    assert renderer.calls == []


@pytest.mark.parametrize("name", ["x.png", "1", "1.jpg", "1.png.png", "-1.png", "1.PNG", ".png", "1.5.png", "a1.png", "1.png%20", "%2e%2e",
                                  "..%2f1.png"])
async def test_a_page_file_name_that_is_not_a_page_number_is_404(c, renderer, name):
    r = await c.get(f"{PAGE}/{name}")
    assert r.status_code == 404 and "detail" in r.json()
    assert renderer.calls == []


async def test_a_malformed_page_file_name_says_no_such_page(c):
    assert (await c.get(f"{PAGE}/x.png")).json() == {"detail": "no such page"}


async def test_an_unknown_document_number_is_404(c, renderer):
    r = await c.get(f"{BID}/documents/9/pages/1.png")
    assert r.status_code == 404 and r.json() == {"detail": "the bid has no document 9"}
    assert (await c.get(f"{BID}/documents/0/pages/1.png")).status_code == 404
    assert (await c.get(f"{BID}/documents/-1/pages/1.png")).status_code == 404
    assert renderer.calls == []


async def test_a_document_number_that_is_not_a_number_is_a_bad_request(c):
    r = await c.get(f"{BID}/documents/doc/pages/1.png")
    assert r.status_code == 400 and r.json()["detail"].startswith("invalid request: no")


async def test_a_document_that_is_not_a_pdf_has_no_page_images(tmp_path):
    two_documents(tmp_path)
    root, renderer = tmp_path / "runs", FakeRenderer()
    async with client(create_app(settings_for(root), make_services(root, renderer=renderer))) as c:
        assert (await c.get(f"{BID}/documents/1/pages/1.png")).status_code == 200
        r = await c.get(f"{BID}/documents/2/pages/1.png")
        assert r.status_code == 404 and r.json() == {"detail": "this document has no page images"}
        with_fact = await c.get(f"{BID}/documents/2/pages/1.png", params={"fact_id": "f_b1"})
        assert with_fact.status_code == 404
        assert len(renderer.calls) == 1


async def test_a_document_whose_file_is_missing_has_no_page_images(tmp_path):
    bid = bid_with_pdf(tmp_path)
    bid.paths.file("1_doc.pdf").unlink()
    root, renderer = tmp_path / "runs", FakeRenderer()
    async with client(create_app(settings_for(root), make_services(root, renderer=renderer))) as c:
        r = await c.get(f"{PAGE}/1.png")
        assert r.status_code == 404 and r.json() == {"detail": "this document has no page images"}


async def test_a_bid_without_documents_has_no_pages(tmp_path):
    from ledger_kit import make_bid

    make_bid(tmp_path, MORE, name="x")
    root = tmp_path / "runs"
    async with client(create_app(settings_for(root), make_services(root))) as c:
        assert (await c.get("/api/bids/x/documents/1/pages/1.png")).status_code == 404


async def test_a_renderer_that_breaks_is_not_hidden(tmp_path):
    class Broken(FakeRenderer):
        def render(self, pdf, page, boxes):
            raise RuntimeError("the file is damaged")

    bid_with_pdf(tmp_path)
    root = tmp_path / "runs"
    app = create_app(settings_for(root), make_services(root, renderer=Broken()))
    async with client(app) as c:
        with pytest.raises(RuntimeError):
            await c.get(f"{PAGE}/1.png")


@pytest.mark.parametrize("bid", ALL_NO_BID)
async def test_the_page_of_a_bid_that_does_not_exist_is_404(c, renderer, bid):
    r = await c.get(f"/api/bids/{bid}/documents/1/pages/1.png")
    assert r.status_code == 404 and "detail" in r.json()
    assert renderer.calls == []


# --- the real renderer ---------------------------------------------------------------------------------------------


async def test_the_real_renderer_gives_a_png(tmp_path):
    bid = bid_with_pdf(tmp_path)
    root = tmp_path / "runs"
    before = bid.paths.file("1_doc.pdf").read_bytes()
    app = create_app(settings_for(root), make_services(root, renderer=MupdfRenderer()))
    async with client(app) as c:
        plain = await c.get(f"{PAGE}/2.png")
        assert plain.status_code == 200 and plain.headers["content-type"] == "image/png"
        assert plain.content.startswith(b"\x89PNG\r\n\x1a\n") and len(plain.content) > 500
        marked = await c.get(f"{PAGE}/3.png", params={"fact_id": "f_r1"})
        assert marked.content.startswith(b"\x89PNG\r\n\x1a\n") and marked.content != (await c.get(f"{PAGE}/3.png")).content
        assert (await c.get(f"{PAGE}/9.png")).status_code == 404  # the PDF has 3 pages
        assert (await c.get(f"{PAGE}/0.png")).status_code == 404
    assert bid.paths.file("1_doc.pdf").read_bytes() == before  # the PDF is never written


# --- render_page itself (ported from the old test_web_runs) --------------------------------------------------------


def test_render_page_png_and_pdf_untouched(tmp_path):
    pdf = tmp_path / "t.pdf"
    make_pdf(pdf, 2)
    before = pdf.read_bytes()
    png = render_page(pdf, 2, [(70, 88, 400, 104), None])  # a citation with bbox null is skipped
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    plain = render_page(pdf, 2, [])
    assert png != plain  # the highlight is drawn
    assert render_page(pdf, 2, [None]) == plain
    assert pdf.read_bytes() == before
    with pytest.raises(IndexError):
        render_page(pdf, 3, [])
    with pytest.raises(IndexError):
        render_page(pdf, 0, [])
