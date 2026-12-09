"""Reading pictures (DECISIONS 1.15): one call a picture, a stored reading reused by the hash of the image, reading
units after their picture, and a picture that cannot be read left as it was."""

from __future__ import annotations

import io
import json

import docx
import pymupdf
from docx.shared import Cm

from fact_extractor.extract.check import UNIT_ID
from fact_extractor.extract.pictures import PictureReader, parse_reading, telling
from fact_extractor.domain.units import id_position
from fact_extractor.llm import CallFailed, RateLimited, RetryPolicy, Scripted
from fact_extractor.read import read_bytes, tag
from fact_extractor.store import Layout, tagged_from_rows, unit_rows

SCOPE = json.dumps({"kind": "diagram", "carries_information": True, "title": "Scope of the service",
                    "lines": ["Process 1: Planned maintenance", "Process 2: Reactive repairs", "Repairs report to the helpdesk"]})
LOGO = json.dumps({"kind": "logo_or_decoration", "carries_information": False, "title": "Buyer logo", "lines": ["ignored"]})


def _png(shade: int) -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 300, 150), False)
    pix.set_rect(pix.irect, (shade, 100, 160))
    return bytes(pix.tobytes("png"))


def _word(*shades: int) -> bytes:
    d = docx.Document()
    d.add_heading("Scope", 1)
    d.add_paragraph("The service covers the work shown below.")
    for s in shades:
        d.add_picture(io.BytesIO(_png(s)), width=Cm(8))
    d.add_paragraph("Each process has its own service levels.")
    out = io.BytesIO()
    d.save(out)
    return out.getvalue()


async def _read(data: bytes, client: Scripted, layout: Layout, name: str = "rfp.docx"):
    return await PictureReader(client, layout, policy=RetryPolicy(backoff_base=0, timeout=1e9)).read(read_bytes(data, name), data, name)


async def test_a_picture_is_read_once_and_its_lines_follow_it_as_reading_units(tmp_path) -> None:
    client = Scripted(readings=[SCOPE])
    doc, report = await _read(_word(10), client, Layout(tmp_path))
    units = [(u.id, u.kind, u.text) for u in doc.units]
    assert units[2:6] == [
        ("p1.f1", "picture", "(picture, diagram: Scope of the service)"),
        ("p1.f1.1", "reading", "Process 1: Planned maintenance"),
        ("p1.f1.2", "reading", "Process 2: Reactive repairs"),
        ("p1.f1.3", "reading", "Repairs report to the helpdesk"),
    ]
    assert units[6] == ("p1.2", "sentence", "Each process has its own service levels.")  # the text after it keeps its ID
    assert (report.pictures, report.read, report.reused, report.failed) == (1, 1, 0, [])
    call = client.pictures[0]
    assert call.mime == "image/png" and call.image[:4] == b"\x89PNG" and call.schema["required"]
    assert 'section "Scope"' in call.task and "covers the work shown below" in call.task and "own service levels" in call.task


async def test_a_stored_reading_is_reused_without_a_call_in_any_document_with_the_same_image(tmp_path) -> None:
    layout = Layout(tmp_path)
    await _read(_word(10), Scripted(readings=[SCOPE]), layout)
    again = Scripted(readings=[])  # any call fails the test
    doc, report = await _read(_word(10), again, layout, name="other.docx")
    assert again.pictures == [] and (report.read, report.reused) == (0, 1)
    assert [u.id for u in doc.units if u.kind == "reading"] == ["p1.f1.1", "p1.f1.2", "p1.f1.3"]


async def test_a_picture_with_no_information_gets_its_kind_and_no_lines(tmp_path) -> None:
    doc, _ = await _read(_word(10), Scripted(readings=[LOGO]), Layout(tmp_path))
    assert [(u.kind, u.text) for u in doc.units if u.kind in ("picture", "reading")] == [
        ("picture", "(picture, logo or decoration: Buyer logo)")]


async def test_a_bad_answer_leaves_the_picture_unread_and_stores_nothing_and_is_not_asked_again(tmp_path) -> None:
    client = Scripted(readings=["not json"])
    doc, report = await _read(_word(10), client, Layout(tmp_path))
    assert [u.text for u in doc.units if u.kind == "picture"] == ["(picture)"]
    assert report.read == 0 and report.failed == ["p1.f1: the answer is not a reading"] and len(client.pictures) == 1
    assert not (tmp_path / "_pictures").exists()


async def test_a_rate_limited_picture_is_asked_again_and_read(tmp_path) -> None:
    client = Scripted(readings=[RateLimited("slow down"), SCOPE])
    doc, report = await _read(_word(10), client, Layout(tmp_path))
    assert (report.read, report.failed, len(client.pictures)) == (1, [], 2)
    assert [u.id for u in doc.units if u.kind == "reading"] == ["p1.f1.1", "p1.f1.2", "p1.f1.3"]


async def test_a_picture_call_that_fails_twice_stays_unread(tmp_path) -> None:
    client = Scripted(readings=[CallFailed("timeout"), CallFailed("timeout")])
    doc, report = await _read(_word(10), client, Layout(tmp_path))
    assert [u.text for u in doc.units if u.kind == "picture"] == ["(picture)"]
    assert report.read == 0 and report.failed == ["p1.f1: CallFailed: timeout"] and len(client.pictures) == 2
    assert not (tmp_path / "_pictures").exists()


async def test_a_picture_that_raises_is_unreadable_and_the_document_still_reads(tmp_path, monkeypatch) -> None:
    def boom(*args, **kwargs):
        raise RuntimeError("corrupt image")

    monkeypatch.setattr("fact_extractor.extract.pictures.picture_image", boom)
    client = Scripted(readings=[])
    doc, report = await _read(_word(10), client, Layout(tmp_path))
    assert report.unreadable == 1 and report.read == 0 and report.failed == [] and client.pictures == []
    assert not [u for u in doc.units if u.kind == "reading"]
    assert [u.text for u in doc.units if u.kind == "picture"] == ["(picture)"]


async def test_a_pdf_picture_is_sent_as_the_rendered_box(tmp_path) -> None:
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 200), "The site plan is below.")
    page.insert_image(pymupdf.Rect(72, 220, 472, 420), stream=_png(90))
    data = bytes(pdf.tobytes())
    client = Scripted(readings=[SCOPE])
    doc, report = await _read(data, client, Layout(tmp_path), name="rfp.pdf")
    assert report.read == 1 and client.pictures[0].image[:4] == b"\x89PNG"
    assert [u.id for u in doc.units if u.kind == "reading"] == ["p1.f1.1", "p1.f1.2", "p1.f1.3"]
    assert all(u.bbox == (72.0, 220.0, 472.0, 420.0) for u in doc.units if u.kind == "reading")


async def test_reading_units_are_tagged_stored_and_read_back(tmp_path) -> None:
    doc, _ = await _read(_word(10), Scripted(readings=[SCOPE]), Layout(tmp_path))
    tagged = tag(doc)
    assert "[p1.f1] (picture, diagram: Scope of the service)\n[p1.f1.1] Process 1: Planned maintenance\n" in tagged.text
    again = tagged_from_rows(unit_rows(tagged), tagged.doc_id)
    assert again is not None and again.anchors == tagged.anchors


def test_a_reading_must_be_a_known_kind_with_a_yes_or_no() -> None:
    assert parse_reading(SCOPE) is not None
    assert parse_reading(json.dumps({"kind": "poster", "carries_information": True, "title": "", "lines": []})) is None
    assert parse_reading(json.dumps({"kind": "chart", "carries_information": "yes", "title": "", "lines": []})) is None
    got = parse_reading(json.dumps({"kind": "chart", "carries_information": True, "title": " Calls ", "lines": ["", " a  b ", 3]}))
    assert got is not None and got.title == "Calls" and got.lines == ("a b",)


def test_picture_and_reading_ids_are_understood_and_sorted_in_place() -> None:
    assert all(UNIT_ID.match(i) for i in ("p4.f1", "p4.f1.12", "p4.3", "p4.t1r2", "p4.h1"))
    ids = ["p4.f1.2", "p4.2", "p4.f1", "p4.1", "p4.f1.1", "p3.f2"]
    assert sorted(ids, key=id_position) == ["p3.f2", "p4.1", "p4.f1", "p4.f1.1", "p4.f1.2", "p4.2"]


def test_a_line_whose_words_stand_inside_another_line_is_not_a_unit() -> None:
    lines = ["Suppliers", "Inputs", "Suppliers send Inputs to Billing", "Billing: 40 users", "billing: 40 users",
             "40", "Supplier", "Billing"]
    assert telling(lines) == ["Suppliers send Inputs to Billing", "Billing: 40 users", "Supplier"]  # a word, not part of one
    assert telling(["Record to Report", "Hire to Retire"]) == ["Record to Report", "Hire to Retire"]


async def test_a_reading_stores_the_wording_it_was_asked_with_and_one_stored_without_is_still_reused(tmp_path) -> None:
    from fact_extractor.extract.pictures import READ_VERSION, reading_prompt

    layout = Layout(tmp_path)
    await _read(_word(10), Scripted(readings=[SCOPE]), layout)
    [path] = list(layout.picture_reading(READ_VERSION, "x").parent.glob("*.json"))
    saved = json.loads(path.read_text())
    assert saved["prompt"] == reading_prompt() and parse_reading(json.dumps(saved)) == parse_reading(SCOPE)
    path.write_text(json.dumps({k: v for k, v in saved.items() if k != "prompt"}))  # stored before wordings were recorded
    doc, report = await _read(_word(10), Scripted(readings=[]), layout, name="again.docx")
    assert (report.read, report.reused) == (0, 1)
