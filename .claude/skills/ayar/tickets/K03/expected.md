# K03 expected

**Verdict: BY DESIGN** (E3). The fact is a split vote kept on purpose, and the 1/3 mark is the app saying "check this".

Evidence the handoff must cite:

- Fact `f_6b0ff66961` in `build/facts.json`: category `B`, `votes: ["=","-","B"]`, `agreement: "1/3"`, RFP unit `p7.5`.
- The same votes in the RFP's `labels.json` for unit `p7.5`.
- With no majority, the code that comes first in the playbook's precedence wins, because a missed fact costs more than an extra one (D 2.5). Split votes are kept as a "check this" marker (D 2.6).

What the user can do: delete the fact on the Facts page (logged, can be undone).

Owner: none. If many captions were coded with 3/3 votes it would be playbook quality; this one is not.
