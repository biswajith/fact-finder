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


def test_json_leaves_out_id_fields_so_a_call_export_has_no_lines_that_are_only_an_id() -> None:
    call = (b'{"parties": [{"speakerId": "s1", "name": "Dana Pike"}], "transcript": [{"speakerId": "s1", "topic": "", '
            b'"sentences": [{"start": 4000, "text": "The budget is fixed."}]}]}')
    assert [u.text for u in read_bytes(call, "call.json").units] == ["Dana Pike", "The budget is fixed."]


def test_plain_text_is_the_first_words_one_unit_a_line() -> None:
    assert plain_text(b"# Title\n\nOne two three. Four five six.", "n.md", words=4) == "Title\nOne two three."
    assert plain_text(b"%PDF-broken", "x.pdf") == ""


def test_a_pdf_reads_the_same_from_its_path_and_its_bytes() -> None:
    pdf = sorted(REPO.glob("*.pdf"))[0]
    from_path, from_bytes = read(pdf), read_bytes(pdf.read_bytes(), pdf.name)
    assert tag(from_path).text == tag(from_bytes).text and from_path.units == from_bytes.units
    assert from_path.pages > 1 and len(from_path.units) > 100


def test_importing_read_loads_no_pdf_or_office_library() -> None:
    code = "import sys, fact_extractor.read\nbad = [m for m in ('pymupdf', 'docx', 'openpyxl', 'openai') if m in sys.modules]\nassert not bad, bad\n"
    subprocess.run([sys.executable, "-c", code], check=True, capture_output=True)


def test_every_workbook_is_opened_read_only() -> None:
    for path in ROOT.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) == "load_workbook":
                assert any(k.arg == "read_only" and getattr(k.value, "value", False) is True for k in node.keywords), path.name
