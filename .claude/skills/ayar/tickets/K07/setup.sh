#!/usr/bin/env bash
# Plants a fourth document: a two-page PDF whose pages are images of text (a scan), marked failed as a real read would.
source "$(dirname "$0")/../lib.sh"
fresh_copy K07
py - "$RUNS" "$S/Scanned RFP 2027-01.pdf" <<'PY'
import sys
from pathlib import Path
import pymupdf
from fact_extractor.bid import intake
from fact_extractor.bid.manifest import Bid
from fact_extractor.store import Layout

path = Path(sys.argv[2])
typed = pymupdf.open()
page = typed.new_page()
page.insert_text((72, 100), "Request for Proposals 2027-01", fontsize=18)
page.insert_text((72, 140), "Proposals are due on 4 March 2027 at 3:00 pm.", fontsize=12)
image = page.get_pixmap(dpi=100)
scan = pymupdf.open()
for _ in range(2):
    p = scan.new_page()
    p.insert_image(p.rect, pixmap=image)
scan.save(path)

bid = Bid(Layout(Path(sys.argv[1])), "durham")
doc = intake.add_document(bid, path.read_bytes(), path.name)
intake.update_document(bid, doc.no, playbook="rfp", issue_date="2027-01-15", confirmed=True)

def failed(_m, d):
    d.status, d.error = "failed", "the document has no text"

bid.change(doc.no, failed)
PY
ready
