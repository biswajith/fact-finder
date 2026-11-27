#!/usr/bin/env bash
# Plants the call as uploaded and typed but not yet extracted, with its speakers proposed and not confirmed.
source "$(dirname "$0")/../lib.sh"
fresh_copy K08
manifest '(.documents[] | select(.no == 1)) |= (.result = "" | .status = "confirmed" | .speakers_confirmed = false | .speakers |= map(.side = ""))'
py - "$RUNS" <<'PY'
import sys
from pathlib import Path
from fact_extractor.bid.build import build
from fact_extractor.bid.manifest import Bid
from fact_extractor.store import Layout

build(Bid(Layout(Path(sys.argv[1])), "durham"))  # the bid's fact list without the call
PY
ready
