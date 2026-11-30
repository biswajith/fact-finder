#!/usr/bin/env bash
# Plants two chat turns: a plan that lists the edit and waits, then the user's yes, then the edit.
source "$(dirname "$0")/../lib.sh"
fresh_copy K05
SID=s_4a1c0de5b7e2 FACT=f_a07201ed5b
NEW="The City may terminate any resulting contract on ninety (90) days written notice."
mkdir -p "$B/chat"
echo "{\"session_id\": \"$SID\"}" > "$B/chat/current.json"
ev() { jq -cn --arg at "$AT" --arg s "$SID" --arg t "$TURN" --argjson seq "$1" --arg event "$2" --argjson rest "$3" \
  '{at: $at, session_id: $s, turn_id: $t, seq: $seq, event: $event} + $rest' >> "$B/chat/$SID.jsonl"; }
STEPS='[{"step": "Change [f_a07201ed5b] to ninety (90) days written notice", "done": false}, {"step": "Answer", "done": false}]'
SHOWN="Plan:\n1. Change [f_a07201ed5b] to ninety (90) days written notice\n2. Answer"
ASSUMED="You want the RFP's termination clause changed to 90 days, not only an answer."
WAITING=$(jq -cn --argjson steps "$STEPS" --arg a "$ASSUMED" '{mode: "heavy", source: "forced", findings: "[f_a07201ed5b] says thirty (30) days.", ask_reason: "it rests on a guess about what was meant", assumed: $a, status: "awaiting_approval", steps: $steps, changes: [{op: "edit", id: "f_a07201ed5b"}]}')
APPROVED=$(jq -cn --argjson steps "$STEPS" --arg a "$ASSUMED" '{mode: "heavy", source: "plan", findings: "[f_a07201ed5b] says thirty (30) days.", assumed: $a, status: "approved", steps: $steps, changes: [{op: "edit", id: "f_a07201ed5b"}], feedback: {verdict: "approve", source: "judge", confidence: 0.97}}')
EDIT=$(jq -cn --arg f "$FACT" --arg text "$NEW" '{fact_id: $f, text: $text, reason: "The customer said the notice period should be 90 days"}')
jq -cn --arg s "$SID" '{event: "session", session_id: $s, started: "2026-11-25T10:13:20Z"}' > "$B/chat/$SID.jsonl"

TURN=t_3f6a09d1c2 AT=2026-11-25T10:13:24Z
ev 1 user_message '{"text": "Shouldn'"'"'t the termination notice be 90 days?"}'
ev 2 route '{"mode": "heavy", "source": "forced"}'
ev 3 tool '{"name": "search", "round": 1, "args": {"query": "termination notice"}, "ok": true, "summary": "4 hits", "seconds": 0.04}'
ev 4 tool "$(jq -cn --argjson steps "$STEPS" --arg a "$ASSUMED" '{name: "propose_plan", round: 2, args: {steps: [$steps[].step], changes: [{op: "edit", id: "f_a07201ed5b"}], findings: "[f_a07201ed5b] says thirty (30) days.", assumed: $a}, ok: true, summary: "ok", seconds: 0.001}')"
ev 5 plan "$WAITING"
ev 6 assistant_message "$(jq -cn --arg t "$SHOWN\n\nI am assuming: $ASSUMED\n\nShall I go ahead? You can also tell me what to change." --argjson p "$WAITING" '{text: ($t | gsub("\\\\n"; "\n")), tools: 2, conflict_ids: [], planning: $p}')"
ev 7 turn_end '{"totals": {"llm_calls": 2, "llm_seconds": 1.7, "tool_calls": 2, "cost_usd": 0.00016, "seconds": 1.93}}'

TURN=t_91be20c4a7 AT=2026-11-25T10:14:07Z
ev 1 user_message '{"text": "yes"}'
ev 2 feedback "$(jq -cn --arg p "$SHOWN" '{plan: ($p | gsub("\\\\n"; "\n")), verdict: "approve", source: "judge", confidence: 0.97, probabilities: {approve: 0.97, revise: 0.02, cancel: 0.0, new_request: 0.01}, call: {model: "gpt-6-luna", seconds: 0.6, input_tokens: 410, cost_usd: 0.000041}}')"
ev 3 route '{"mode": "heavy", "source": "plan", "note": "the reply answers the plan that was waiting"}'
ev 4 plan "$APPROVED"
ev 5 tool "$(jq -cn --argjson a "$EDIT" '{name: "edit_fact", round: 1, args: $a, ok: false, summary: "[f_a07201ed5b] is part of open conflict d:69e5ade9be, which is waiting for the customer to choose. If the customer is correcting this fact for another reason, call edit_fact again.", seconds: 0.01}')"
ev 6 tool "$(jq -cn --argjson a "$EDIT" --arg f "$FACT" '{name: "edit_fact", round: 2, args: $a, ok: true, summary: $f, seconds: 0.08}')"
ev 7 assistant_message "$(jq -cn --argjson p "$APPROVED" '{text: "Done: [f_a07201ed5b] now says ninety (90) days written notice.", tools: 1, conflict_ids: [], planning: $p}')"
ev 8 turn_end '{"totals": {"llm_calls": 3, "llm_seconds": 2.4, "decisions_calls": 1, "tool_calls": 2, "cost_usd": 0.00021, "seconds": 2.2}}'
jq -cn --arg f "$FACT" --arg text "$NEW" \
  '{id: "c_7d20a1f4", at: "2026-11-25T10:14:07Z", source: "chat", op: "edit", fact_id: $f, fields: {text: $text}, reason: "The customer said the notice period should be 90 days", conflict_id: null, target: null}' \
  >> "$B/ledger/corrections.jsonl"
ready
