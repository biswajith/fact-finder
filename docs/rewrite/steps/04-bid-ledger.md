# Step 3: `bid/` and `ledger/`

Goal: replace the rest of `bid.py`, `bidgroup.py`, `relate.py`, `ladder.py`, `reissue.py`,
`keyed.py` and `web/workspace.py`.

- **Bid:** a single RFP is a bid with one document. The bid builds facts
  deterministically from document results, and there is one conflict model.
- **Ledger:** a pure replay engine with storage kept apart.

## `bid/`

```
bid/
  manifest.py   Bid, BidDocument; load/save bid.json atomically; per-bid lock
  intake.py     add file (refuse duplicate sha256; unique doc_id -2,-3), classify proposal,
                confirm type/number/date, team, speakers + sides, precedence order, readiness
  order.py      issue order (addenda by number then date; calls by date), roles (base/change/context)
  levels.py     level from document or speaker side (1 buyer docs, 2 buyer on a call incl. buyer's
                adviser, 3 ours/other, 4 notes); both-sides rule; one SIDES table
  relate.py     candidates (headings, shared values, top-8 rare words; 12 per unit, 30 per batch),
                RELATE call, parse ID|KIND|targets, re-ask only unanswered units
  ladder.py     what a relation does to a fact; partly replaced sections; user-edited facts raise
  reissue.py    difflib alignment, carry votes/IDs, relabel only what changed
  group.py      bid-level GROUP (SAME/LIST, >=4 facts per category, includes replaced),
                pair check via llm.DecisionsClient (0.7 confirm, 0.5-0.7 review band)
  keys.py       settle one current value per key (port of keyed.settle)
  build.py      documents' results -> bid facts + derived conflicts; NO model calls;
                stamps doc/level/visibility on citations; applies relations in issue order
  jobs.py       one job queue per bid (thread), steps reported for the progress checklist;
                a failed document does not stop the others; two documents dropped together queue
  process.py    for each unconfirmed-to-done document: read -> speakers -> extract (or reissue)
                -> relate -> store; then group -> pairs -> build -> summaries
```

These are kept exactly, as DECISIONS records them: the ladder rules (§7.3), the
relation and conflict IDs (§4), the held references (§6.12), the old value
elsewhere (§7.17), visibility per citation (§4.5) and the readiness gate (§7.8).

Fixed by construction:

- **No core-to-web imports.** `bid` no longer imports `web.runs.new_run_id` or
  `web.workspace`.
- **One group pass.** The per-document GROUP is gone, so "bid groups replace
  document groups" has nothing to replace.
- **Two answer caches.** `answers/groups.json` and `answers/pairs.json` stay;
  they are never asked twice.
- **The CLI `bid relate`** becomes "process asks RELATE again for unanswered
  units every time". The separate command goes.

## One conflict model

`domain.Conflict.origin` takes one of these values:

| origin | Made by |
| --- | --- |
| `check` | the CHECK call in extraction (Q fact) |
| `xref` | XREF verification (Q fact) |
| `relate` | a held reference RELATE found no target for |
| `ladder` | level-1 documents issued together that disagree; a lower level that disagrees; a user-edited fact replaced |
| `pair` | the bid pair check |
| `key` | two buyer values for one key (`needs_review`) |
| `consistency` | the add/edit check (chat or UI) |
| `raised` | the chat agent |

- Each kind has a fixed ID rule and options that carry their changes. Each
  option's changes must do everything its text promises (DECISIONS §9.14).
- Derived conflicts (everything except `consistency` and `raised`) are rebuilt by
  `build`.
- A conflict the user already resolved is reopened with a note, never silently
  changed. A later buyer document can close one (`closed_by`).

## `ledger/`

```
ledger/
  entries.py   LedgerEntry ops: add, edit, delete, undo, raise, resolve, set_value,
               reject_relation, ungroup; validation of fields
  replay.py    pure: (bid facts, derived conflicts, relations, entries) -> State
               State = facts (effective), conflicts, values, groups, changes feed
  store.py     append to ledger/corrections.jsonl; cache State by (build hash, log length)
  service.py   Ledger: the only write API used by api/ and chat/ (edit_fact, set_value, ...)
               each write -> consistency check (llm.DecisionsClient, top 8 by search) -> State
```

Rules kept (DECISIONS §9.1–9.2, §7.15):

- Undo cannot be undone.
- Restore writes one undo per live change.
- Reopen undoes the resolve and its changes.
- Relations are applied before the log, in issue order. The log is never
  re-sorted.

## Data

- Old bids and runs are not read.
- `scripts/rebuild_bid.py` recreates the Durham and Ulster bids from
  `examples/multi-doc` and the RFP PDFs. It makes live calls, so it is written and
  tested on a scripted model now and run on `main` after the merge.
- `evals/chat/durham.yaml` is checked offline against the golden Durham bid copy.

## Tests

Ported:

- `test_relate.py`, `test_ladder.py`, `test_reissue.py`, `test_bidgroup.py`
  (→ `test_group.py`)
- the settle cases of `test_bid.py` → `test_keys.py`
- `test_web_workspace.py` → `test_replay.py` + `test_ledger_service.py`

New:

- one end-to-end test per document type: rfp, change addendum, Q&A addendum,
  reissued rfp, call, notes, fill-in template. Each runs on a scripted model.
  Together they replace the 408-line `test_bid_e2e.py`.
- `test_conflicts.py`: every origin produces a conflict with a stable ID and
  options that carry changes.

## Gate

All checks are offline.

- **Build.** The new `build` on the golden Durham bid copy gives the same facts,
  conflicts and report as the golden output. A difference is allowed only when
  this plan names it:
  - document GROUP entries are gone
  - each conflict has an `origin`
- **Replay.** The golden ledger script gives the same effective facts, conflicts,
  values and changes feed.
- **`bid eval`.** Run on the golden Durham bid copy, it scores the same as the old
  `bideval` does on it.
- **Cleanup.** These are deleted: `bid.py`, `bidgroup.py`, `relate.py`,
  `ladder.py`, `reissue.py`, `keyed.py`, `web/workspace.py` and `results.py`.
