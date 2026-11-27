#!/usr/bin/env bash
# Plants a chat turn whose plan lists no change, and an edit by the chat in the same second.
source "$(dirname "$0")/../lib.sh"
fresh_copy K04
SID=s_4a1c0de5b7e2 TURN=t_91be20c4a7 AT=2026-11-25T10:14:07Z FACT=f_a07201ed5b
NEW="The City may terminate any resulting contract on ninety (90) days written notice."
mkdir -p "$B/chat"
echo "{\"session_id\": \"$SID\"}" > "$B/chat/current.json"
ev() { jq -cn --arg at "$AT" --arg s "$SID" --arg t "$TURN" --argjson seq "$1" --arg event "$2" --argjson rest "$3" \
  '{at: $at, session_id: $s, turn_id: $t, seq: $seq, event: $event} + $rest' >> "$B/chat/$SID.jsonl"; }
Q="What is the termination notice period?"
PLAN='{"mode": "heavy", "source": "forced", "findings": "[f_a07201ed5b] gives the notice period.", "steps": [{"step": "Look up the termination notice period", "done": false}, {"step": "Answer", "done": false}], "changes": []}'
EDIT=$(jq -cn --arg f "$FACT" --arg text "$NEW" '{fact_id: $f, text: $text, reason: "The customer asked about the notice period"}')
jq -cn --arg s "$SID" '{event: "session", session_id: $s, started: "2026-11-25T10:14:02Z"}' > "$B/chat/$SID.jsonl"
ev 1 user_message "$(jq -cn --arg q "$Q" '{text: $q}')"
ev 2 route '{"mode": "heavy", "source": "forced"}'
ev 3 llm_call '{"purpose": "plan_explore", "round": 1, "messages": 4, "tools_offered": 16, "tools_allowed": true, "tool_calls": [{"name": "search", "args": {"query": "termination notice"}}], "text_chars": 0, "seconds": 0.9, "input_tokens": 3120, "cached_tokens": 2816, "output_tokens": 24, "model": "gpt-6-luna", "cost_usd": 0.00007056}'
ev 4 tool '{"name": "search", "round": 1, "args": {"query": "termination notice"}, "ok": true, "summary": "4 hits", "seconds": 0.04}'
ev 5 tool '{"name": "propose_plan", "round": 2, "args": {"steps": ["Look up the termination notice period", "Answer"], "changes": [], "findings": "[f_a07201ed5b] gives the notice period."}, "ok": true, "summary": "ok", "seconds": 0.001}'
ev 6 plan "$PLAN"
ev 7 llm_call "$(jq -cn --argjson a "$EDIT" '{purpose: "loop", round: 1, messages: 10, tools_offered: 16, tools_allowed: true, tool_calls: [{name: "edit_fact", args: $a}], text_chars: 0, seconds: 1.1, input_tokens: 4410, cached_tokens: 3968, output_tokens: 61, model: "gpt-6-luna", cost_usd: 0.00011438}')"
ev 8 tool "$(jq -cn --argjson a "$EDIT" --arg f "$FACT" '{name: "edit_fact", round: 1, args: $a, ok: true, summary: $f, seconds: 0.08}')"
ev 9 assistant_message "$(jq -cn --argjson p "$PLAN" '{text: "Plan:\n1. Look up the termination notice period\n2. Answer\n\nThe City may terminate on ninety (90) days written notice [f_a07201ed5b].", tools: 3, conflict_ids: [], planning: $p}')"
ev 10 turn_end '{"totals": {"llm_calls": 2, "llm_seconds": 2.0, "tool_calls": 3, "input_tokens": 7530, "cached_tokens": 6784, "output_tokens": 85, "llm_cost_usd": 0.00018494, "cost_usd": 0.00018494, "seconds": 2.31}}'
jq -cn --arg at "$AT" --arg f "$FACT" --arg text "$NEW" \
  '{id: "c_7d20a1f4", at: $at, source: "chat", op: "edit", fact_id: $f, fields: {text: $text}, reason: "The customer asked about the notice period", conflict_id: null, target: null}' \
  >> "$B/ledger/corrections.jsonl"
ready
