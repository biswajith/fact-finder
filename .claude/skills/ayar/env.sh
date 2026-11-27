# Source this before the commands in EVIDENCE.md and TICKETS.md:
#     source .claude/skills/ayar/env.sh <runs folder> <bid id>
# It sets RUNS, BID and B (the bid's folder), and defines `doc <no>`: the result folder of document <no>.
# It only sets variables. It reads nothing and writes nothing.
RUNS=${1:?usage: source env.sh <runs folder> <bid id>}
BID=${2:?usage: source env.sh <runs folder> <bid id>}
B=$RUNS/_bids/$BID

doc() {
  # The stored result of document <no>: runs/_docs/<doc>/<result>. Empty (and status 1) when it was never extracted.
  local result
  result=$(jq -r --argjson n "$1" '.documents[] | select(.no == $n) | .result' "$B/bid.json")
  [ -n "$result" ] && ls -d "$RUNS"/_docs/*/"$result"
}
