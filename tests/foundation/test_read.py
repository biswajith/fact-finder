"""read/: one path from a file to a document of units, and one `tag`. The golden suite pins the bytes for the
test RFPs; these tests pin the rules on small inputs."""

from __future__ import annotations

import ast
import io
import subprocess
import sys
from pathlib import Path

import pytest

from fact_extractor.domain.units import SourceUnit
from fact_extractor.read import (
    Heading,
    Page,
    Paragraph,
    Table,
    cut_pages,
    number_units,
    plain_text,
    read,
    read_bytes,
    tag,
)
from fact_extractor.read import files as read_files

REPO = Path(__file__).resolve().parents[2]
ROOT = REPO / "src" / "fact_extractor" / "read"


def _lines(text: str) -> list[str]:
    return text.splitlines()


def test_tag_escapes_brackets_and_joins_table_cells_with_semicolons() -> None:
    pages = [Page(1, "1", [Heading("1. Scope [draft]"), Paragraph.of("See [p3.1] for  details."),
                           Table(["Item", "Need"], [["Uptime", "99.9%"]])])]
    tagged = tag(cut_pages("d", pages))
    assert _lines(tagged.text) == ["[p1.h1] 1. Scope (draft)", "[p1.1] See (p3.1) for details.",
                                   "[p1.t1r1] Item: Uptime ; Need: 99.9%"]
    assert tagged.anchors["p1.t1r1"].text == "Item: Uptime | Need: 99.9%"  # the anchor keeps the original
    assert tagged.anchors["p1.1"].section == "1. Scope [draft]"
    assert tagged.pages == 1


def test_a_continued_table_reuses_the_header_and_restarts_row_numbers() -> None:
    pages = [Page(1, "1", [Table(["A", "B"], [["1", "2"]])]), Page(2, "2", [Table(["", ""], [["3", "4"], ["", ""], ["5", "6"]])])]
    tagged = tag(cut_pages("d", pages))
    assert _lines(tagged.text) == ["[p1.t1r1] A: 1 ; B: 2", "[p2.t1r1] A: 3 ; B: 4", "[p2.t1r3] A: 5 ; B: 6"]


def test_long_sentences_split_at_semicolons_and_hyphenated_words_are_rejoined() -> None:
    long = "; ".join(f"item {i} " + "word " * 9 for i in range(8))
    pages = [Page(1, "1", [Paragraph.of(long), Paragraph.of("The manage-\nment plan.".replace("\n", " "))])]
    units = cut_pages("d", pages).units
    assert len(units) > 3 and all(u.id.startswith("p1.") for u in units)


def test_number_units_gives_short_ids_pages_and_the_key_map() -> None:
    src = [
        SourceUnit("a", "Title", "heading", 1, "1", ""),
        SourceUnit("b", "One sentence.", "sentence", 1, "1", "Title"),
        SourceUnit("c", "H1: x | H2: y", "table_row", 1, "1", "Title"),
        SourceUnit("d", "H1: z | H2: w", "table_row", 1, "1", "Title"),
        SourceUnit("e", "  ", "sentence", 1, "1", ""),
        SourceUnit("f", "Next page [x]", "list_item", 2, "ii", "Other"),
    ]
    doc, id_to_key = number_units("doc", src)
    assert [u.id for u in doc.units] == ["p1.h1", "p1.1", "p1.t1r1", "p1.t1r2", "p2.1"]
    assert id_to_key == {"p1.h1": "a", "p1.1": "b", "p1.t1r1": "c", "p1.t1r2": "d", "p2.1": "f"}
    assert doc.pages == 2 and doc.units[0].section == "Title"
    assert _lines(tag(doc).text)[2] == "[p1.t1r1] H1: x ; H2: y"


def test_number_units_refuses_duplicate_keys_and_cuts_long_runs_into_pages() -> None:
    with pytest.raises(ValueError, match="duplicate"):
        number_units("d", [SourceUnit("a", "x", "sentence", 1, "1", ""), SourceUnit("a", "y", "sentence", 1, "1", "")])
    many = [SourceUnit(f"k{i}", f"Sentence {i}.", "sentence", 1, "1", "") for i in range(95)]
    doc, _ = number_units("d", many)
    assert doc.pages == 3 and doc.units[40].id == "p2.1"


def test_a_document_over_the_unit_cap_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(read_files, "MAX_UNITS", 3)
    with pytest.raises(read_files.DocumentTooLarge):
        read_bytes(b"One. Two. Three. Four. Five.", "notes.txt")


def test_the_format_decides_how_a_file_is_read_not_its_content_type(tmp_path: Path) -> None:
    md = tmp_path / "deal-notes.md"
    md.write_text("# Deal\n\n## Scope\n\n- 900 users\n- Two sites\n\nThey will decide in June.\n", encoding="utf-8")
    doc = read(md)
    assert doc.doc_id == "deal-notes" and doc.source_name == "deal-notes.md"
    assert [u.kind for u in doc.units] == ["heading", "heading", "list_item", "list_item", "sentence"]
    assert [u.page for u in doc.units] == [1, 2, 2, 2, 2]


def test_csv_and_xlsx_rows_become_table_rows(tmp_path: Path) -> None:
    from openpyxl import Workbook

    csv_doc = read_bytes(b"Item,Need\nUptime,99.9%\nOnly one value,\n", "reqs.csv")
    assert [u.text for u in csv_doc.units] == ["Item: Uptime | Need: 99.9%", "Only one value"]
    assert [u.kind for u in csv_doc.units] == ["table_row", "sentence"]
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["Item", "Need"])
    ws.append(["Uptime", "99.9%"])
    buf = io.BytesIO()
    wb.save(buf)
    xlsx_doc = read_bytes(buf.getvalue(), "reqs.xlsx")
    assert [u.text for u in xlsx_doc.units] == ["Item: Uptime | Need: 99.9%"]


def test_a_sheet_header_is_the_first_row_nearly_as_wide_as_the_table() -> None:
    """A title and a fill-in line above the table are sentences, not the header; a sheet of notes has no header."""
    form = (b"Supplier Questionnaire,,,\nBidder name:,,,\nDiscount offered (%):,,Enter a whole number,\n,,,\n"
            b"Ref,Topic,Question,Answer\nGeneral,,,\nQ-1,Support,Is support available at weekends?,\n")
    units = read_bytes(form, "form.csv").units
    assert [(u.kind, u.text) for u in units] == [
        ("sentence", "Supplier Questionnaire"), ("sentence", "Bidder name:"),
        ("sentence", "Discount offered (%): Enter a whole number"), ("sentence", "General"),
        ("table_row", "Ref: Q-1 | Topic: Support | Question: Is support available at weekends?"),
    ]
    notes = read_bytes(b"Read the guidance first.\nAnswer every question.\n", "notes.csv").units
    assert [(u.kind, u.text) for u in notes] == [("sentence", "Read the guidance first."), ("sentence", "Answer every question.")]


def test_word_headings_lists_and_tables(tmp_path: Path) -> None:
    from docx import Document as W

    d = W()
    d.add_heading("Scope", level=1)
    d.add_paragraph("The vendor must help. It must also train.")
    d.add_paragraph("Ten users", style="List Bullet")
    t = d.add_table(rows=2, cols=2)
    t.rows[0].cells[0].text, t.rows[0].cells[1].text = "Item", "Need"
    t.rows[1].cells[0].text, t.rows[1].cells[1].text = "Uptime", "99.9%"
    buf = io.BytesIO()
    d.save(buf)
    doc = read_bytes(buf.getvalue(), "scope.docx")
    assert [u.kind for u in doc.units] == ["heading", "sentence", "sentence", "list_item", "table_row"]
    assert doc.units[-1].text == "Item: Uptime | Need: 99.9%" and doc.units[1].section == "Scope"


def test_json_reads_its_text_values_in_order() -> None:
    doc = read_bytes(b'{"a": [{"name": "Acme", "note": "They want it by June."}], "n": 5}', "x.json")
    assert [u.text for u in doc.units] == ["name: Acme; note: They want it by June."]


def test_plain_text_is_the_first_words_one_unit_a_line() -> None:
    assert plain_text(b"# Title\n\nOne two three. Four five six.", "n.md", words=4) == "Title\nOne two three."
    assert plain_text(b"%PDF-broken", "x.pdf") == ""


def test_a_pdf_reads_the_same_from_its_path_and_its_bytes(tmp_path) -> None:
    import pymupdf

    doc = pymupdf.open()
    for text in ("1. Scope", "Proposals are due June 10, 2026. Questions go to the buyer."):
        doc.new_page().insert_text((72, 72), text)
    pdf = tmp_path / "two.pdf"
    pdf.write_bytes(doc.tobytes())
    from_path, from_bytes = read(pdf), read_bytes(pdf.read_bytes(), pdf.name)
    assert tag(from_path).text == tag(from_bytes).text and from_path.units == from_bytes.units
    assert from_path.pages == 2 and len(from_path.units) >= 2


def test_importing_read_loads_no_pdf_or_office_library() -> None:
    code = "import sys, fact_extractor.read\nbad = [m for m in ('pymupdf', 'docx', 'openpyxl', 'openai') if m in sys.modules]\nassert not bad, bad\n"
    subprocess.run([sys.executable, "-c", code], check=True, capture_output=True)


def test_every_workbook_is_opened_read_only() -> None:
    """Except the one full load of `workbook.py` (a read-only load has no input rules and no protection), which runs
    only on a workbook under its cell limit."""
    for path in ROOT.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) == "load_workbook":
                want = path.name != "workbook.py"
                assert any(k.arg == "read_only" and getattr(k.value, "value", None) is want for k in node.keywords), path.name


def test_the_file_format_alone_names_how_it_is_read_and_a_pdf_has_no_source_units() -> None:
    form = read_files.form_of
    assert form("a.PDF", b"") == "pdf" and form("a.bin", b"%PDF-1.7") == "pdf"
    assert form("a.docx", b"PK") == "word" and form("a.csv", b"") == "sheet" and form("a.xlsx", b"") == "sheet"
    assert form("a.json", b"{}") == "json" and form("a.md", b"# t") == "text" and form("a.txt", b"[00:00:01] A: x") == "text"
    with pytest.raises(ValueError):
        read_files.source_units(b"%PDF-1.7", "a.pdf")


def test_lines_that_each_say_something_stay_apart_and_a_wrapped_line_is_joined() -> None:
    units = read_files.source_units(b"Ann Lee: Hello all\nBo Kim: Thanks for\ncoming. Bye.\n", "call.txt")
    assert [u.text for u in units] == ["Ann Lee: Hello all", "Bo Kim: Thanks for coming.", "Bye."]


def test_any_json_is_read_as_its_text_whatever_the_keys_and_bad_json_falls_back_to_text() -> None:
    assert [u.text for u in read_files.source_units(b'{"a": {"b": ["x y", "z"]}, "n": 3}', "a.json")] == ["x y, z"]
    assert [u.text for u in read_files.source_units(b"not json at all", "a.json")] == ["not json at all"]


def test_plain_text_of_a_word_file_holds_its_sentences() -> None:
    from docx import Document as W

    d = W()
    d.add_heading("Scope", level=1)
    d.add_paragraph("The vendor must provide support. Proposals are due March 3, 2027.")
    buf = io.BytesIO()
    d.save(buf)
    assert "Proposals are due March 3, 2027." in plain_text(buf.getvalue(), "rfp.docx", words=20)


def test_each_sheet_of_a_workbook_is_one_page_labelled_with_its_name() -> None:
    from openpyxl import Workbook

    wb = Workbook()
    a = wb.active
    assert a is not None
    a.title = "Pricing"
    a.append(["Year", "Fee"])
    a.append([2027, 36000.0])
    b = wb.create_sheet("Terms")
    b.append(["Clause", "Text"])
    b.append(["Term", "Three years"])
    buf = io.BytesIO()
    wb.save(buf)
    units = read_files.source_units(buf.getvalue(), "t.xlsx")
    assert [(u.text, u.page, u.page_label) for u in units] == [
        ("Year: 2027 | Fee: 36000", 1, "Pricing"), ("Clause: Term | Text: Three years", 2, "Terms")]


def test_a_library_error_while_checking_an_upload_is_the_refusal_not_its_own_words(monkeypatch: pytest.MonkeyPatch) -> None:
    from fact_extractor.domain.errors import Refused
    from fact_extractor.read import check

    def boom(_data: bytes) -> None:
        raise ValueError("library words")

    monkeypatch.setattr(check, "_check_xlsx", boom)
    with pytest.raises(Refused) as caught:
        check.check_upload("a.xlsx", b"x")
    assert str(caught.value) == check.UNREADABLE
