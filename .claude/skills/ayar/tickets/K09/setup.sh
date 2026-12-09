#!/usr/bin/env bash
# Plants a failed write of the contract card: the error is kept beside the earlier answer.
source "$(dirname "$0")/../lib.sh"
fresh_copy K09
py - "$RUNS" <<'PY'
import sys
from pathlib import Path
from fact_extractor.bid.manifest import Bid
from fact_extractor.chat.card_state import document_marks
from fact_extractor.store import Layout
from fact_extractor.summaries import card_results as cr
from fact_extractor.summaries.answer_hash import inputs_for

bid = Bid(Layout(Path(sys.argv[1])), "durham")
card = cr.card_of(bid, "contract")
inputs = inputs_for((), {}, documents=document_marks(bid), prompt=card.prompt)
cr.save_result(bid, "contract", cr.CardResult("run_1", "after_read", "The contract runs for three years.", (), inputs, inputs.digest(),
                                              started_at="2026-11-24T03:42:10Z", finished_at="2026-11-24T03:43:03Z",
                                              error="CallFailed: rate limited too many times"))
PY
ready
