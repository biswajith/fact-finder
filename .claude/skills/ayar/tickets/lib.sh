# Shared by every ticket's setup.sh. Builds a scratch copy of the Durham bid; the real runs folder is never touched.
#
#     source "$(dirname "$0")/../lib.sh"
#     fresh_copy K01            # sets S (the scratch folder), RUNS (S/runs) and B (the bid's folder)
#
# Where the copy comes from:
#   - $AYAR_RUNS, or the repository's runs/, when it holds a built Durham bid;
#   - else the committed test fixture (tests/fixtures/golden), converted and built with no model call.
# Where it goes: $AYAR_SCRATCH/<name>, default ${TMPDIR:-/tmp}/ayar/<name>.
set -euo pipefail

REPO=$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)
SCRATCH_ROOT=${AYAR_SCRATCH:-${TMPDIR:-/tmp}/ayar}
PDF="RFP24 0031 for Oracle ERP Implementation Partner - Addendum 1.pdf"
PDF_STORED="3_RFP24_0031_for_Oracle_ERP_Implementation_Partner_-_Addendum_1.pdf"

# Python of this repository with no API key: an empty value also stops the CLI reading the key from .env.
py() { (cd "$REPO" && env OPENAI_API_KEY= uv run --quiet python "$@"); }
cli() { (cd "$REPO" && env OPENAI_API_KEY= uv run --quiet fact-extractor "$@"); }

_from_runs() {
  local src=$1 result folder
  mkdir -p "$RUNS/_bids" "$RUNS/_docs"
  cp -r "$src/_bids/durham" "$RUNS/_bids/durham"
  cp "$src/_docs/index.json" "$RUNS/_docs/index.json"
  for result in $(jq -r '.documents[].result' "$src/_bids/durham/bid.json"); do
    folder=$(ls -d "$src"/_docs/*/"$result")
    mkdir -p "$RUNS/_docs/$(basename "$(dirname "$folder")")"
    cp -r "$folder" "$RUNS/_docs/$(basename "$(dirname "$folder")")/$result"
  done
}

_from_fixture() {
  py -c "import sys; sys.path.insert(0, 'tests/fixtures/golden'); import load; load.new_runs_copy(sys.argv[1])" "$S"
  cli bid run durham --store "$RUNS" >/dev/null 2>&1   # no key and nothing waiting: builds from what is stored
}

fresh_copy() {
  local name=${1:?fresh_copy <name> [--no-pdf]} src=${AYAR_RUNS:-$REPO/runs}
  S=$SCRATCH_ROOT/$name
  RUNS=$S/runs
  B=$RUNS/_bids/durham
  rm -rf "${S:?}"
  mkdir -p "$S"
  if [ -z "${AYAR_FROM_FIXTURE:-}" ] && [ -f "$src/_bids/durham/build/facts.json" ]; then
    _from_runs "$src"
  else
    _from_fixture
  fi
  rm -rf "$B/chat" "$B/ledger/corrections.jsonl"   # a ticket starts from the bid as extracted
  if [ "${2:-}" != "--no-pdf" ]; then
    cp "$REPO/$PDF" "$B/files/$PDF_STORED"         # the stored Durham bid lacks its RFP upload; same sha256 as the manifest
  fi
}

# Change the manifest with jq:  manifest '(.documents[] | select(.no == 3)).status = "extracting"'
manifest() {
  jq "$1" "$B/bid.json" > "$B/bid.json.tmp" && mv "$B/bid.json.tmp" "$B/bid.json"
}

ready() {
  echo "Scratch copy ready: $RUNS"
  echo "  source .claude/skills/ayar/env.sh \"$RUNS\" durham"
}
