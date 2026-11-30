#!/usr/bin/env bash
# Plants a fourth document, an addendum, left `extracting` with no result: what a read cut off by a server stop leaves.
source "$(dirname "$0")/../lib.sh"
fresh_copy K06
cat > "$S/Addendum 2 - schedule change.md" <<'DOC'
# Addendum 2 to the Request for Proposals

Issued 3 June 2024.

## Changes

Section 2.1, Schedule: the date for partner presentations is replaced. Presentations will be held in the week of 4 October.

All other terms of the Request for Proposals remain unchanged.
DOC
py - "$RUNS" "$S/Addendum 2 - schedule change.md" <<'PY'
import sys
from pathlib import Path
from fact_extractor.bid import intake
from fact_extractor.bid.manifest import Bid
from fact_extractor.store import Layout

bid = Bid(Layout(Path(sys.argv[1])), "durham")
path = Path(sys.argv[2])
doc = intake.add_document(bid, path.read_bytes(), path.name)
intake.update_document(bid, doc.no, playbook="change-addendum", issue_number=2, issue_date="2024-06-03", confirmed=True)
bid.change(doc.no, lambda _m, d: setattr(d, "status", "extracting"))
PY
ready
