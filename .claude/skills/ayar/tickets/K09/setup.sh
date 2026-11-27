#!/usr/bin/env bash
# Plants a failed rebuild of the contract section: the error is kept beside the old rows.
source "$(dirname "$0")/../lib.sh"
fresh_copy K09
jq '.sections.contract.error = "CallFailed: rate limited too many times"' "$B/ledger/summaries.json" > "$B/ledger/summaries.json.tmp"
mv "$B/ledger/summaries.json.tmp" "$B/ledger/summaries.json"
ready
