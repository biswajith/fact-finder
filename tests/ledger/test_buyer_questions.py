"""The buyer questions: which conflicts make a row, what each row holds, and the two files built from the rows."""

import csv
import io
from datetime import date

from docx import Document

from fact_extractor.ledger import buyer_questions as bq

ASKED = {"label": "Ask the buyer", "text": "", "at": "t"}


def conflict(cid, title, *, status="open", asked=None):
    return {"id": cid, "title": title, "status": status, "asked": asked}


def src(doc, section, page):
    return {"doc_label": doc, "section": section, "page": page}


def test_only_open_asked_conflicts_make_rows_in_order_numbered_from_one():
    found = [conflict("a", "First", asked={**ASKED, "text": "Which date?"}), conflict("b", "Not asked"),
             conflict("c", "Closed", status="resolved", asked={**ASKED}), conflict("d", "Third", asked={**ASKED})]
    got = bq.rows(found, lambda c: [src("RFP", "Schedule", "3")])
    assert [(r["No."], r["Question"]) for r in got] == [("1", "Which date?"), ("2", "Third")]  # no words: the title


def test_document_section_and_page_are_distinct_values_in_first_seen_order():
    c = conflict("a", "T", asked=ASKED)
    sources = [src("RFP", "Term", "11"), src("Addendum 1", "", "12"), src("RFP", "Term", "11"), src("RFP", "Schedule", "14")]
    [row] = bq.rows([c], lambda _: sources)
    assert row["Document"] == "RFP; Addendum 1" and row["Section"] == "Term; Schedule" and row["Page"] == "11; 12; 14"


def test_a_conflict_with_no_sources_has_empty_places():
    [row] = bq.rows([conflict("a", "T", asked=ASKED)], lambda _: [])
    assert (row["Document"], row["Section"], row["Page"]) == ("", "", "")


def test_the_csv_is_utf8_with_a_header_row_even_with_no_rows():
    assert bq.to_csv([]).decode("utf-8").strip() == "No.,Document,Section,Page,Question"
    rows = [{"No.": "1", "Document": "RFP", "Section": "S", "Page": "2", "Question": "Né, which?"}]
    assert list(csv.reader(io.StringIO(bq.to_csv(rows).decode("utf-8"))))[1] == ["1", "RFP", "S", "2", "Né, which?"]


def test_the_docx_has_a_heading_a_line_with_the_bid_and_date_and_one_table():
    rows = [{"No.": "1", "Document": "RFP", "Section": "S", "Page": "2", "Question": "Which?"}]
    doc = Document(io.BytesIO(bq.to_docx(rows, "Bid A", date(2026, 12, 13))))
    assert [p.text for p in doc.paragraphs][:2] == ["Questions for the buyer", "Bid A, 2026-12-13"]
    [table] = doc.tables
    assert [[c.text for c in r.cells] for r in table.rows] == [list(bq.COLUMNS), ["1", "RFP", "S", "2", "Which?"]]
