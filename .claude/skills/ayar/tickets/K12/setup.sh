#!/usr/bin/env bash
# Plants summaries that were fresh, then an edit on screen that no rebuild followed.
source "$(dirname "$0")/../lib.sh"
fresh_copy K12
py - "$RUNS" <<'PY'
import sys
from pathlib import Path
from fact_extractor.bid.manifest import Bid
from fact_extractor.ledger import Ledger
from fact_extractor.store import Layout
from fact_extractor.summaries import SECTIONS, decisions, input_hash, section_facts
from fact_extractor.summaries import stored

bid = Bid(Layout(Path(sys.argv[1])), "durham")
state = Ledger(bid).state()
for s in SECTIONS:  # every section is fresh: its fingerprint is that of the facts as they are now
    facts = section_facts(s, state.facts)
    stored.save_section(bid, s.key, {"input_hash": input_hash(facts, decisions(state, facts))})
PY
jq -cn '{id: "c_5b81e0c3", at: "2026-11-25T15:30:41Z", source: "ui", op: "edit", fact_id: "f_816716ee8a", fields: {text: "Proposals due: 2024-06-10 at 3 pm ET."}, reason: "", conflict_id: null, target: null}' \
  >> "$B/ledger/corrections.jsonl"
ready
