# The handoff

Fill this in and give it to the developer to paste into the ticket. Keep it short. Every claim has an evidence row
that the next person can run.

```markdown
## Ticket
<ID> — "<ticket text, word for word>" — raised by <bid manager | bid writer> on <date>
Bid: <bid_id> (<name>), runs folder <path>, server model <model>, key set <yes/no>, commit <git rev-parse --short HEAD>
Server restarted since the event: <yes, when | no | not known>
(Write "not known" for anything nobody could tell you. If you worked on a copy that was handed to you, say which.)

## Verdict: <APP | NOT APP | BY DESIGN | UNCLEAR>
One sentence.
- APP: the package that owns it, and "known weak area" or "known bug (G<n>)" when it is one.
- NOT APP: where the cause is (provider, the user's file, a user's action or input, deployment or data).
- BY DESIGN: the EXPECTED.md entry (E<n>) and its DECISIONS source (D <section>.<entry>).
- UNCLEAR: what is missing.
A ticket with two complaints gets two verdict lines.

## Evidence
| # | What | Path / command | Excerpt |
|---|------|----------------|---------|
| 1 | The fact as shown | `runs/_bids/<bid>/build/facts.json` f_… | `text`, `agreement`, `level`, `status` |
| 2 | The votes | `runs/_docs/<doc>/<result>/labels.json` <unit> | `votes: [...]` |
| 3 | The model's raw answer | `.../report.json` calls[name=…].output | the one line |
| 4 | ... | | |
Internal citations (deal notes, our side of a call) are left out of a handoff that leaves the team: <left out | none cited>.

## Reproduction (no model calls unless stated)
1. `SCRATCH=$(mktemp -d); cp -r runs "$SCRATCH/runs"` (and restore any missing upload from its source)
2. `OPENAI_API_KEY= uv run fact-extractor ... --store "$SCRATCH/runs"`
3. Expected: … Actual: …

## What the user can do now
The workaround (resolve the conflict this way, reject relation r_…, press Generate, upload an OCR'd file, restart the server, ...).

## Suggested owner
<read | extract (playbook) | bid (relate, ladder, keys, jobs) | ledger | summaries | chat | api / web | provider (OpenAI) | user / bid team | deployment>
plus the DECISIONS entries a fix must respect (for a playbook or prompt: D 0.4 and D 0.5, a general rule and no wording from the test documents).

## Open questions
What the evidence could not settle, and which gap (G1 to G9) would have settled it.
```

Before you hand it over, check:

- The verdict answers the ticket as it was written, not a neighbouring question.
- Every ID in it (fact, unit, conflict, ledger entry, turn) was read from disk in this session.
- A BY DESIGN verdict names an E entry and a D source. An APP verdict names an owner.
- Anything you took on the developer's word (a restart, what the user typed) is marked as their word.
- Nothing internal is quoted if the handoff leaves the team.
