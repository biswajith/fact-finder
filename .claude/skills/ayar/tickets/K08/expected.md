# K08 expected

**Verdict: BY DESIGN** (E11). The readiness gate stops a call from being read until every speaker is on a confirmed side.

Evidence the handoff must cite:

- `fact-extractor bid show durham`: document 1 `confirmed  needs: speakers not confirmed, a speaker has no side`.
- `bid.json`, document 1: `speakers_confirmed: false`, every speaker's `side` is `""` (the model's proposals are in `proposed`), `voices` is filled (the speakers were read).
- The exact refusal the user got: "these documents are not ready: d1: speakers not confirmed, a speaker has no side".
- Why: a wrong side creates false conflicts, so the user confirms every side before any token is spent (D 7.8, D 7.23).

What the user can do: open the call in the Documents step, check each speaker's side and confirm. Then Extract.

Owner: none.
