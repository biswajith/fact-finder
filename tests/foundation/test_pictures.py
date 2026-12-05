"""Pictures as units (DECISIONS 1.14): Word and PDF pictures are kept, small ones and logos are not, and the IDs of
the text around a picture never move."""

from __future__ import annotations

import io

import docx
import pymupdf
from docx.oxml.ns import qn
from docx.shared import Cm

from fact_extractor.domain.units import SourceUnit
from fact_extractor.read import number_units, plain_text, read_bytes, tag
from fact_extractor.store.documents import tagged_from_rows, unit_rows


def _png(w: int = 200, h: int = 100, shade: int = 0) -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, w, h), False)
    pix.set_rect(pix.irect, (shade, 120, 200))
    return bytes(pix.tobytes("png"))


def _word(pictures: bool, alt: str = "") -> bytes:
    d = docx.Document()
    d.add_heading("Delivery", 1)
    d.add_paragraph("The plan runs for twelve weeks. Go-live is in week 12.")
    if pictures:
        d.add_picture(io.BytesIO(_png()), width=Cm(8))
        if alt:
            d.inline_shapes[-1]._inline.find(qn("wp:docPr")).set("descr", alt)
        d.add_picture(io.BytesIO(_png(20, 20, 50)), width=Cm(0.4))  # an icon: left out
    d.add_paragraph("Figure 1: Mobilisation plan.", style="Caption")
    t = d.add_table(rows=2, cols=2)
    for c, v in zip(t.rows[0].cells + t.rows[1].cells, ["Week", "Task", "1", "Kick-off"]):
        c.text = v
    out = io.BytesIO()
    d.save(out)
    return out.getvalue()


def _pdf(*, with_images: bool) -> bytes:
    doc = pymupdf.open()
    logo, chart = _png(80, 40, 10), _png(400, 200, 90)
    for n in range(4):
        page = doc.new_page()
        rule = ["two hours", "four hours", "one day", "five days"][n]  # differs by page: not a running header
        page.insert_text((72, 200), f"Priority {n + 1} work is attended within {rule}.")
        page.insert_text((72, 460), f"Priority {n + 1} times run from the first call, {n + 2} calls a week.")
        if with_images:
            page.insert_image(pymupdf.Rect(480, 20, 560, 60), stream=logo)  # on every page: a logo
            if n == 1:
                page.insert_image(pymupdf.Rect(72, 220, 472, 420), stream=chart)
                page.insert_image(pymupdf.Rect(72, 425, 82, 435), stream=chart)  # 10 pt: a bullet
    return bytes(doc.tobytes())


def test_a_word_picture_is_a_unit_with_its_part_in_the_file_and_an_icon_is_not() -> None:
    doc = read_bytes(_word(True, alt="Gantt chart of the twelve weeks"), "plan.docx")
    pictures = [u for u in doc.units if u.kind == "picture"]
    assert [(u.id, u.text, u.ref) for u in pictures] == [
        ("p1.f1", "(picture: Gantt chart of the twelve weeks)", "word/media/image1.png")]
    assert pictures[0].section == "Delivery"


def test_a_picture_never_moves_the_ids_of_the_text_around_it() -> None:
    def text_ids(data: bytes, name: str) -> list[tuple[str, str]]:
        return [(u.id, u.text) for u in read_bytes(data, name).units if u.kind != "picture"]

    assert text_ids(_word(True), "a.docx") == text_ids(_word(False), "a.docx")
    assert text_ids(_pdf(with_images=True), "a.pdf") == text_ids(_pdf(with_images=False), "a.pdf")


def test_a_pdf_picture_is_placed_by_page_and_box_and_logos_and_bullets_are_left_out() -> None:
    doc = read_bytes(_pdf(with_images=True), "rfp.pdf")
    pictures = [u for u in doc.units if u.kind == "picture"]
    assert [(u.id, u.page, u.text, u.ref) for u in pictures] == [("p2.f1", 2, "(picture)", "")]
    assert pictures[0].bbox == (72.0, 220.0, 472.0, 420.0)
    assert [u.id for u in doc.units if u.page == 2] == ["p2.1", "p2.f1", "p2.2"]  # in reading order


def test_picture_units_are_tagged_stored_and_read_back_with_their_ref() -> None:
    tagged = tag(read_bytes(_word(True), "plan.docx"))
    assert "[p1.f1] (picture)\n" in tagged.text
    again = tagged_from_rows(unit_rows(tagged), tagged.doc_id)
    assert again is not None and again.anchors == tagged.anchors


def test_a_word_file_with_a_bare_file_name_as_alt_text_has_no_alt_text() -> None:
    doc = read_bytes(_word(True, alt="image1.png"), "plan.docx")
    assert [u.text for u in doc.units if u.kind == "picture"] == ["(picture)"]


def test_pictures_are_not_in_the_plain_text_a_document_is_classified_by() -> None:
    assert "(picture" not in plain_text(_word(True), "plan.docx")


def test_number_units_gives_pictures_their_own_counter_and_their_ref_by_key() -> None:
    units = [SourceUnit("a", "First.", "sentence", 1, "1", ""), SourceUnit("b", "(picture)", "picture", 1, "1", ""),
             SourceUnit("c", "Second.", "sentence", 1, "1", "")]
    doc, keys = number_units("d", units, refs={"b": "word/media/image9.png"})
    assert [(u.id, u.ref) for u in doc.units] == [("p1.1", ""), ("p1.f1", "word/media/image9.png"), ("p1.2", "")]
    assert keys["p1.f1"] == "b"
