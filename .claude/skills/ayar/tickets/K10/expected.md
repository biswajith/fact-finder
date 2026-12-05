# K10 expected

**Verdict: BY DESIGN** (E1). Two readings of one file differ, mostly in the code of facts whose votes were split. Neither list is "the right one".

Evidence the handoff must cite:

- `fact-extractor eval stability a/facts.json b/facts.json`: both runs cite the same IDs (ID agreement 1.0), 365 facts each, and 10 IDs changed code (405 of 415 the same, agreement about 0.976).
- For each of the 10 changed IDs, the votes in `a/facts.json` are split (`agreement: "2/3"`), and the second reading's code is the minority vote of the first. None is a `3/3` fact.
- This is inside the measured noise: about 1 unit in 10 changes code between runs, and 49 of 58 differences were on split votes (D 0.6, D 2.6, D 2.6).

Must also say: had the changed codes been on `3/3` facts, or far more than 1 in 10, it would be APP (a regression to investigate).

What the user can do: work from the stored reading (the bid shows it every time and reads again only on request). Treat `2/3` facts as "check this".

Owner: none.
