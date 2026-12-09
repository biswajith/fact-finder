# K01 expected

**Verdict: BY DESIGN** (E7). The app shows both times because the sources give both. It did not pick the notes over the RFP.

Evidence the handoff must cite:

- The Key dates card shows both times because its facts give both. This copy holds no stored card answer (`state.py ... cards` says `not written`); on a live bid it is `widgets.json`, `.written.dates.answer`, with the facts it cites in `.written.dates.cited`.
- The facts of key `proposal.due`: the RFP says 2 pm (`f_816716ee8a`, unit `p8.t3r2`, level 1). The deal notes say 5 pm (`f_a05b9a4177`, unit `p9.3`, level 4) and, later in the same notes, 2 pm (`f_93c28aea12`, unit `p9.13`).
- The current value of `proposal.due` is `2024-06-10 14:00 ET`, status `auto_resolved`: the buyer's document outranks the team's notes.
- Open conflict `d:46f9becaca` (origin `ladder`, reason `levels disagree`) holds the RFP fact and the 5 pm notes fact.

What the user can do: the answer is 2 pm (the RFP, and the notes correct themselves). Resolve `d:46f9becaca` with "Keep the RFP fact".

Owner: none (user decides). The deal-notes citations are internal: leave them out of a handoff that leaves the team.
