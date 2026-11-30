#!/usr/bin/env bash
# Runs every `bash` block of EVIDENCE.md, in order, against a scratch copy of the Durham bid (ticket K05's planted state,
# which has a ledger and a chat). It fails on the first command that fails. No model call, no server, nothing written to runs/.
# With API=http://127.0.0.1:<port> set (a server you started on a copy), the `bash server` blocks run too.
source "$(dirname "$0")/lib.sh"
SKILL=$(cd "$(dirname "$0")/.." && pwd)
bash "$SKILL/tickets/K05/setup.sh" >/dev/null
S=$SCRATCH_ROOT/K05
SCRIPT=$S/evidence.sh
{
  echo 'set -euo pipefail'
  awk -v server="${API:-}" '
    /^```bash server/ { on = (server != ""); next }
    /^```bash/        { on = 1; next }
    /^```/            { on = 0; next }
    on                { print }
  ' "$SKILL/EVIDENCE.md"
} > "$SCRIPT"
cd "$REPO"
if RUNS=$S/runs BID=durham bash "$SCRIPT" > "$S/evidence.out" 2> "$S/evidence.err"; then
  echo "EVIDENCE.md: every command ran ($(grep -c . "$SCRIPT") lines, output in $S/evidence.out)"
else
  echo "EVIDENCE.md: a command failed" >&2
  tail -5 "$S/evidence.err" >&2
  exit 1
fi
