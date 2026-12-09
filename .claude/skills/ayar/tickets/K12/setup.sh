#!/usr/bin/env bash
# Plants a Key dates card that was fresh, then an edit on screen that no rewrite followed.
source "$(dirname "$0")/../lib.sh"
fresh_copy K12
py - "$RUNS" <<'PY'
import sys
from pathlib import Path
from fact_extractor.bid.manifest import Bid
from fact_extractor.chat.card_state import document_marks, facts_by_id
from fact_extractor.ledger import Ledger
from fact_extractor.store import Layout
from fact_extractor.summaries import card_results as cr
from fact_extractor.summaries.answer_hash import inputs_for

bid = Bid(Layout(Path(sys.argv[1])), "durham")
card = cr.card_of(bid, "dates")
fact = "f_816716ee8a"  # the card is fresh: its hash is that of the fact and the documents as they are now
inputs = inputs_for((fact,), facts_by_id(Ledger(bid)), documents=document_marks(bid), prompt=card.prompt)
cr.save_result(bid, "dates", cr.CardResult("run_1", "after_read", f"Proposals are due 2024-06-10 at 2 pm ET. [[source:{fact}]]", (fact,), inputs,
                                           inputs.digest(), started_at="2026-11-24T03:42:10Z", finished_at="2026-11-24T03:43:03Z"))
PY
jq -cn '{id: "c_5b81e0c3", at: "2026-11-25T15:30:41Z", source: "ui", op: "edit", fact_id: "f_816716ee8a", fields: {text: "Proposals due: 2024-06-10 at 3 pm ET."}, reason: "", conflict_id: null, target: null}' \
  >> "$B/ledger/corrections.jsonl"
ready
