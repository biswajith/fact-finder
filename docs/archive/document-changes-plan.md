> Archived (2026-12-05): built, or superseded. The code as built is described in DECISIONS 14.8 and docs/WEB_UI.md.

# Plan: what a new document changed, on the Changes page

Status: built 2026-12-04 (DECISIONS 14.8). "No new value given" is claimed only when the key has no current value left.

## Why

A bid manager uploaded Addendum No. 1 to Caldera and asked "did the dates get updated, why was it not tracked in the
change log?". The dates did change: six RFP dates now point to the addendum through `replaced_by`. The Changes page
shows only the ledger (`corrections.jsonl`), meaning edits by people and the chat (DECISIONS: Changes page, 9.1). A
document's effect is in the build, so the page never shows it. To find out what an addendum changed, the user has to
open each fact.

The goal: after an addendum, the Changes page answers "what did this document change?" in the same words the feed uses
for edits (old value struck out, new value marked) and links to each fact.

## What is already on disk

- `build/facts.json`: every fact the later document replaced carries the flag `replaced` and `replaced_by` (the new
  fact). Its `relations` hold the `REPLACES`, `REMOVES`, `DISAGREES` or `ADDS` entry, with `from`/`to` doc and fact IDs.
  On Caldera, 24 RFP facts are replaced and 44 are `stale: "section partly replaced"`.
- Keyed facts carry `key` and `value` on both sides, so a date change reads as `proposal.due 2026-11-20 14:00 MT →
  2026-12-04 14:00 MT`.
- Each document's result `meta.json` has `created`: the time it was read. `bid.json` keeps no upload time.
- The ledger replay already handles a rejected relation (`reject_relation`) and a choice's `replaced` edit
  (`ledger/replay.py` `_replacer`). Reading the effective state, not the raw build, means a rejected link drops out of
  the feed.

## Design

**Derived, not stored.** A document's changes are computed from the effective state each time the page loads, the
same way `replaced_by` from a choice is derived on replay (DECISIONS `_replacer` entry). Nothing new is written, a
rebuild can't leave a stale record, and the ledger stays only for people and the chat (E17 is unchanged).

1. **`ledger/doc_changes.py`** (new, pure): `document_changes(state, manifest) -> list[Rec]`. It returns one entry per
   document, in issue order (the RFP itself has nothing earlier to change, so its item lists only what it raised):
   - `doc_no`, `doc_id`, `label`, `at` (from the result's `meta.json` `created`);
   - `values`: for each key whose winning fact moved to this document, `{key, name, before, after, fact_id,
     before_fact_id}`. When the replacing fact gives no value for that key, `after` is empty and `no_new_value: true`.
     This puts Caldera's lost questions deadline in front of the user instead of hiding it;
   - `replaced`: facts this document replaced that have no key, as `{fact_id, text, by_fact_id, by_text}`;
   - `removed`: facts it removed (`REMOVES`, `replaced_by` empty);
   - `stale`: the number of facts left `section partly replaced`, with no list;
   - `added`: the number of `ADDS` relations;
   - `settled`: the conflicts this document settled (`SETTLING` in `bid/ladder.py`), by title;
   - `raised`: the open conflicts this document's facts are part of (from `build/conflicts.json` and the key
     conflicts), by title, each saying who said it (see 4).
   Every document gets an item, calls and deal notes too. A call or deal notes never replaces a fact (the ladder), so
   its item lists only the conflicts it raised and the facts it added.
   A reissued RFP reuses the `changed`/`new`/`removed` counts the build already computes in `_apply_reissues`.
2. **API**: `GET /api/bids/{bid}/changes` returns the ledger rows as before, plus one row per document entry with
   `op: "document"`, `source: "document"`, `at`, `fields` = the entry above. `ChangeView` already allows any `op` and
   `fields`, so it needs no new type. Regenerate `api.gen.ts`.
3. **Web**:
   - `opLabel('document')` → "Read Addendum No. 1". `whoMade('document')` → the document's name, not "You".
   - `ChangeBody` case `document`: the changed values as `OldNew` rows (reusing the edit feed's markup), each with
     "Open the fact"; a "No new value given" chip where `no_new_value`; then the replaced and removed facts as a
     word diff of old and new text, collapsed after 5; then one line of counts ("12 facts partly replaced, 3 added,
     2 conflicts settled").
   - No Undo button: `canUndo` is false for `document`, and the nav count (`activeChanges`) stays the count of edits
     you can undo. To undo one replacement, use the existing "Reject link" on the fact. The row says so.
   - The feed stays newest first, so the document's row sits between the edits by its read time.
4. **Who said it, on every conflict.** When a fact in a conflict comes from a call, the conflict says which side spoke:
   "The buyer said this on the call of 29 Sep (Tom Kessler)", or "Our side said this ..." for level 3, and "Our internal
   deal notes" for level 4. Each fact's citation already carries `speaker` and `side` (Caldera's demo conflict
   `d:daaf34d481` cites Tom Kessler, `side: buyer`, page 3), so nothing new is extracted.
   - API: `ConflictView` gets `voices: [{fact_id, doc_no, doc_label, level, speaker, side}]`, one per fact in the
     conflict, built from the effective facts in `api/conflicts.py`. It's derived, so the stored `conflicts.json` and
     its words don't change, which keeps the build output the Java port matches the same.
   - Web: `ConflictCard`'s facts list shows that line under each call or deal-notes fact. The document item on the
     Changes page uses the same words for the conflicts it raised.
   - The buyer's side as the user confirmed it in the speakers step is what counts (`speakers[].side`), not the
     model's `proposed` side. A speaker with no confirmed side reads "someone on the call".
5. **Docs**: a DECISIONS entry under the Changes page (8): document rows are derived from the effective state, are not
   ledger entries, and can't be undone as a whole. Update Ayar's `EXPECTED.md` E17 and the Changes page section of
   `docs/CHAT.md` if it describes the feed. Delete nothing that is still used.

## Tests

- Unit: `tests/ledger/test_doc_changes.py` on a small built bid, covering an RFP and an addendum that replaces a keyed
  date, replaces a fact with no key, removes one, gives no new value for a key, and has one replacement rejected
  (it must drop out).
- API: the changes route returns the ledger rows unchanged plus the document row.
- Playwright (`web/e2e`): Durham has only an RFP, so the suite gets a new made-up bid, a small RFP plus Addendum No. 1
  and a short buyer call, written like the real thing (a real addendum's layout: Q&A, revised schedule, signed by the
  buyer's sourcing contact; a real call: the buyer and our side talking), with no wording from Caldera or Durham. Its
  stored results (units, labels, relations) are written by hand so that building it calls no model. The new spec opens Changes and checks, inside the "Read Addendum No. 1" item, the due date's old and
  new value and that "Open the fact" lands on the new fact. Done follows CLAUDE.md: build, `--repeat-each=3`, the full
  suite, and a deliberate break that turns the test red.
- A second spec opens the call-versus-RFP conflict and checks, inside that conflict, that the call's fact says the
  buyer said it and names the speaker.
- Unit: `voices` for a buyer speaker, our-side speaker, deal notes, and a speaker with no confirmed side.
- Caldera check: `GET /changes` lists Addendum No. 1 with the five moved dates, and the questions deadline marked
  "No new value given".

## Not in scope

- Recording upload events or a history of reads (gap G2 stays as it is).
- The questions-deadline behaviour itself, where a replacing fact with no value empties a key. This plan only makes
  it visible. Whether the ladder should keep the old value when the replacer names none is a separate decision.
- Changing the Java-port behaviour of the build. This only adds a read-only view (see the Java port reference: freeze
  behaviour).

## Settled (2026-12-04)

1. Every document gets an item. Calls and deal notes show the conflicts they raised, and a conflict says when the buyer
   said something on a call.
2. The item's time is when the document was read (`meta.json` `created`). It only places the item in the feed, so it
   needs no new upload time.
3. The e2e bid and its addendum are made up for the tests.
