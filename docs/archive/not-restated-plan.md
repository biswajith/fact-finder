> Archived (2026-12-05): built, or superseded. The code as built is described in DECISIONS 7.34.

# Plan: a later document that replaces a fact but gives no new value keeps the old value

Status: built 2026-12-04 (DECISIONS 7.34). Addition: no mark when the same document gives the key a value in another sentence.

## The problem

On Caldera, Addendum 1 says "the revised schedule replaces RFP Section 1.4". Its schedule starts at the proposal due
date, because the earlier dates had already passed. The linking step (RELATE) tied that sentence to every date in
Section 1.4, so the build marked the intent-to-bid, questions and answers dates `replaced`. The sentence gives no value
for those keys, so they were left empty. A person reading the addendum would see them as past dates, not cancelled
ones. "AI approach points: 20" was emptied the same way, through a wrong link to a sentence about ISO 42001 evidence
(a RELATE quality problem, handled separately below).

Today's rule (`bid/ladder.py` `_replace` → `_mark`): a level-1 REPLACES or DISAGREES from a later document always
marks the old fact `replaced`, whatever the new fact says.

## The rule

When a later document's statement would replace a fact that **has a key and a value**, and the statement **gives no
value for that key** (no fact, a fact with another key, or no value), the old fact is **not** marked replaced. Instead:

- it keeps its value, so the Values page and the Overview still have it;
- `stale` says `not restated in <document name>`, which the fact panel already shows as "Check: …";
- the relation is still recorded on both facts, so the link can be seen and rejected as today.

If another statement from the same or a later document does give the key a value, that one replaces the fact as today,
and `_mark` clears the "not restated" mark. REMOVES is unchanged: a document that says a thing is removed empties it on
purpose. Facts without a key are unchanged: they have no value to lose.

## Where it shows

- **Changes page:** the document item loses "No new value given" (that case can no longer happen through a
  replacement). It gets a "Kept, not restated" group instead: "Questions due 2026-10-29 17:00 MT: kept. Addendum 1
  replaced its section but didn't restate it." Each row links to the fact. Delete the `no_new_value` code and chip.
- **Facts page:** the fact is current, with "Check: not restated in Addendum 1".
- **Values page:** the value is back, from the RFP.
- **Chat:** reads `stale` already (`chat/points.py`, `tools_read.py`), so it says the same without a prompt change.

## Parity with the Java port

This changes build output: facts that were `replaced` become current with a `stale` mark. It's a deliberate change, not
drift. It needs:
- a DECISIONS entry in section 7 (the ladder) saying what changed and why, with the Caldera example;
- a line in the Java-port notes so the port implements the same rule;
- if a parity baseline has been recorded by then, a re-recording of the affected bids. Durham has one document, so its
  golden output doesn't change; `tests/golden` must still pass unchanged.

## Tests

- `tests/bid/test_ladder.py`: a keyed fact replaced by a keyless statement is kept with the mark; by a statement with
  the same key and a new value, replaced as today; by both, in either order, replaced with no mark; REMOVES still
  empties; a keyless fact is still replaced.
- `tests/ledger/test_doc_changes.py`: the "kept, not restated" group; no `no_new_value` left.
- `tests/test_e2e_server.py` and the harbor fixture: Harbor's questions-due fact is now kept with the mark (it was the
  "no new value" case).
- Playwright (`document-changes.spec.ts`): the addendum item shows "Questions due … kept"; the Values page of Harbor
  shows the questions-due value. Done means what CLAUDE.md says: build, `--repeat-each=3`, the whole suite, a break that
  turns each new test red.
- Caldera check on a copy of `runs/`, offline: intent to bid, questions due, answers issued and AI approach points are
  current again, each with "not restated in Addendum 1"; the six moved dates are unchanged.

## Not in this plan: the wrong AI-points link

The link from "consider ISO/IEC 42001 … as evidence" to "criterion B is worth 20 points" is RELATE choosing REPLACES
where the sentence adds detail (CLARIFIES). The rule above already keeps the 20 points. Fixing RELATE itself means a
general rule in its prompt ("a statement that adds what counts as evidence for a criterion clarifies it; it does not
replace its weight"), with no wording from Caldera, measured with model runs. Prompts are frozen for the Java port, so
that waits for your go-ahead and a measurement.

## Work split (Sonnet subagents, one after the other, since all touch the ladder's output)

1. Build rule + ladder tests + DECISIONS-ready summary of the change (`bid/`, `tests/bid/`).
2. Changes item and fixture: `ledger/doc_changes.py`, harbor fixture expectations, web Changes item, Playwright spec.
3. Main session: review, Caldera check on a copy, full checks, DECISIONS and Ayar (E31 wording), commit.
