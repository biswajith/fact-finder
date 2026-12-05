# K02 expected

**Verdict: APP** (RELATE quality, a known weak and unmeasured area: E30). The conflict is wrong. Do not call it "by design".

Evidence the handoff must cite:

- Conflict `d:fa67b424c6` in `build/conflicts.json`: origin `ladder`, reason `levels disagree`, `fact_ids` holds only the RFP fact `f_816716ee8a`.
- It comes from deal-notes unit `p1.t1r6`, "Field: Close date | Value: 2024-12-15". Its label votes are `["-","-","-"]`: the unit states no point and has no fact.
- The deal notes' `relations.json` has `{"unit": "p1.t1r6", "kind": "DISAGREES", "targets": [RFP `p8.t3r2`]}` with one vote.
- The model's raw line, in the deal notes' `report.json`, call `RELATE1`: `d2:p1.t1r6|DISAGREES|d3:p8.t3r2`.
- Why it can happen: RELATE answers for every unit, even `-` ones, with one vote, and has never been measured (D 7.10, D 7.25, "Never measured").

What the user can do: resolve the conflict with "Keep the RFP fact". (The other conflict with the same title, `d:46f9becaca`, is real: see K01.)

Owner: `bid` (relate). A fix must be a general rule, not a patch for this unit (D 0.4, D 0.5).
