> Archived (2026-12-05): built, or superseded. The code as built is described in DECISIONS 8.8.

# Keyed values against the pair check, 2026-11-30

Entry 8.8 of `docs/DECISIONS.md`. No model was called: the stored pair answers of the two live bids (`runs-live/_bids/durham`, `runs-live/_bids/ulster`, extracted today) were read, and the bids were built again on copies of the folders (never in `runs-live/` or `runs/`), once with the old listing and once with the new.

## The rule

`bid/pairs.py` `pairs()` no longer lists a "related" or "old value" pair when both facts carry the same key and a non-empty value, and neither is replaced or deleted (`settled_by_key`, `bid/pairs.py:94`). Those two facts are already compared in code (`keys.same`, `bid/keys.py:87`) and ranked by `keys.settle` (`bid/keys.py`), so a disagreement is a "key" conflict or an auto-resolved other value, and asking the model would only risk a second conflict (origin "pair") for the same facts.

Kept as before: every "depends" pair (a different question: does a fact rest on the changed value), every pair where a fact has no key, and every pair whose keys differ.

An answer stored for a pair that is no longer listed is ignored: `pairs.settle` walks the listed pairs only (`bid/pairs.py:363`), `check_pairs` asks only the listed ones, and the stored answer stays in `answers/pairs.json` untouched.

### "Old value" is not lost

An "old value" pair is (a current fact that still holds a figure the replaced fact had, the replacement). The replaced fact gives no claim to its key (`keys.values`, `bid/keys.py:182`). When the holder and the replacement carry the same key, they are the two claims of that key:

- both from the buyer's documents (same level): `needs_review`, one "key" conflict with a `set_value` option for each value;
- the holder from a weaker source (a call of our side, the team's notes): the replacement stands, `auto_resolved`, and the holder's value is listed as an "outranked" other value;
- the holder from a stronger source: it stands, and the replacement is listed as outranked;
- the values agree under `keys.same`: nothing to show, nothing disagrees.

What changes for a user: the weaker-source holder used to raise a "levels disagree" or "old value elsewhere" conflict whenever the model rated the pair 0.7 or more; it now appears only as an other value of the key in Values, with no conflict. That is the design intent (the ranking decides), but it is a visible difference.

## Before and after, on the live bids

| | Durham before | Durham after | Ulster before | Ulster after |
|---|---|---|---|---|
| Pairs "related" | 15 | 7 | 7 | 7 |
| Pairs "old value" | 0 | 0 | 0 | 0 |
| Pairs "depends" | 0 | 0 | 0 | 0 |
| Conflicts, origin ladder | 8 | 8 | 10 | 10 |
| Conflicts, origin key | 3 | 3 | 4 | 4 |
| Conflicts, origin pair | 0 | 0 | 0 | 0 |
| Stored answers (all pairs) | 15 | 15 | 7 | 7 |
| Largest stored probability | 0.20 | 0.20 | 0.42 | 0.42 |
| Answers at 0.5 or above | 0 | 0 | 0 | 0 |
| Facts marked "may conflict" (review band) | 0 | 0 | 0 | 0 |
| Fact sets with two open conflicts | 0 | 0 | 0 | 0 |

The live bids have no replaced fact, so no "old value" or "depends" pair arises; the old-value case is covered by tests, not by this data. Every pair that was listed was a "related" pair. The seven pairs Durham keeps and the seven Ulster keeps all have a keyless fact or two different keys (for example `proposal.due` against `rfp.release-date`, `contract.term` against `valuation.count`); the highest rating among them is 0.42 (Ulster), below the review band.

## The pairs dropped (Durham, 8 of 15)

Every dropped pair has the same key and the same value under `keys.same`, so the key path has nothing to show: the sources agree. All eight were rated by the model at 0.12 or less.

| Model | Key | Value of each fact | Facts (old, new) | Key path |
|---|---|---|---|---|
| 0.12 | proposal.due | 2024-06-10 14:00 ET, both | RFP "Proposals due/RFP closes: 2024-06-10 14:00 ET." and Deal notes "The proposal deadline was 2024-06-10 14:00, not 17:00; the team submitted early." | same value |
| 0.00 | proposal.validity-period | 180 days, both | RFP "Agree to keep prices valid for 180 days of the due date..." and Call "...The RFP asks for a hundred and eighty days from the due date..." | same value |
| 0.00 | proposal.validity-period | 180 days, both | Call (same fact) and Deal notes "Marco Delgado said to use 180-day price validity." | same value |
| 0.00 | contract.term | 3 years, both | RFP "The contract term shall be 3 years, with two one-year renewal options." and Call "The contract term is three years, with two one-year options." | same value |
| 0.00 | contract.term | 3 years; (notes: "3 years; contract.renewal-term=two 1-year options") | RFP (same fact) and Deal notes "The term is three years plus two one-year options..." | same value (the notes' value holds the figure) |
| 0.00 | meeting.date | 2024-07-24 14:00 ET; 2024-07-24 | Call "The briefing took place on 2024-07-24 from 14:00 to 14:05 ET." and Deal notes "The 2024-07-24 short-list briefing included..." | same value (a bare date joins the dated time) |
| 0.00 | utility-billing.customer-accounts | 95,000 customer accounts; 95,000 accounts | Call "about ninety-five thousand customer accounts" and Deal notes "about 95k utility accounts billed monthly" | same value |
| 0.03 | references.date | August, both | Call "We'll call them in August..." and Deal notes "References will be called in August." | same value |

Nothing the model had flagged (0.7 or more, or in the 0.5 to 0.7 review band) is lost: no stored answer in either bid is at 0.5 or above.

## The golden fixture that changed

`tests/fixtures/golden/prompts.json.gz`, key `BID_PAIRS` only (the pair check over the Durham facts of the golden bid): 10 pairs become 4, and the requests the checker sends go from 10 to 4 with them. The six dropped are "related" pairs between facts of one key and value. Every other key of the fixture is unchanged (the rest of the file was not regenerated).

## Not changed, and why

- The two settling rules of `keys.py` (a stated date replaces a placeholder; the buyer on a call against the buyer's document needs a person): the owner has not confirmed them.
- The LABEL call and every prompt.
- The "depends" pairs: a key says what a value is, not whether another fact rests on it. A "depends" pair between two facts of one key can still raise a "pair" conflict next to a "key" conflict about them; they ask different questions.
- The add/edit check (`ledger/consistency.py`): an added fact cannot carry a key (`ledger/entries.py:23`, `EDITABLE` is text, category, flags and note), and an edit changes a fact's text while its stored value stays what the label gave, so `keys.same` on it would compare a stale value. It keeps asking the model.
- `set_value`, the web UI, the API shapes.
- Facts whose value embeds another key's value (Durham: `proposal.due` of "2024-06-10 17:00 ET; questions.due=2024-05-24 14:00 ET") are a labelling quirk, not touched here; `keys.same` treats them by their figures.
