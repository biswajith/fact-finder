#!/usr/bin/env bash
# No planted change: the copy is left without the RFP upload, as the stored Durham bid is.
source "$(dirname "$0")/../lib.sh"
fresh_copy K11 --no-pdf
ready
