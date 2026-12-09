# Test tickets for Ayar

Twelve made-up tickets on the Durham bid. Each folder has:

- `ticket.md`: the ticket as a user wrote it, and what the developer already knows;
- `setup.sh`: builds the planted state on a scratch copy of the bid. It never touches `runs/` and calls no model;
- `expected.md`: the verdict Ayar should reach and the evidence its handoff must cite.

## Run one

```bash
bash .claude/skills/ayar/tickets/K06/setup.sh      # prints the scratch runs folder
```

Then give a fresh agent (or a developer new to the repo) only this: "Ayar, look at this ticket", the text of
`ticket.md`, and the scratch runs folder. It must not read `expected.md`. Ayar passes when its handoff names the
expected verdict and cites the expected evidence. Run each ticket twice: the reader is a model too.

When Ayar fails a ticket, fix the principle in the skill, not the one ticket.

## Where the copy comes from

`lib.sh` always converts the committed fixture in `tests/fixtures/golden/` and builds the bid with no key. It never
copies from `runs/`: the Durham bid there is a working copy that changes, and the tickets need one that does not.
Copies go to `$AYAR_SCRATCH/<ticket>` (default `${TMPDIR:-/tmp}/ayar/<ticket>`).

## The tickets

| # | Ticket, in short | Tree | Planted |
| --- | --- | --- | --- |
| K01 | The Overview says 2 pm, our notes say 5 pm | T3 | nothing |
| K02 | A conflict quotes a CRM close date against the proposal deadline | T4 | nothing |
| K03 | A table caption is listed as a buyer fact | T2 | nothing |
| K04 | The chat changed a fact; "I only asked a question" | T5 | a chat turn whose plan lists no change, and an edit by the chat |
| K05 | The same words as K04 | T5 | a plan that listed the edit and waited, and the user's "yes" |
| K06 | An addendum is still "extracting" after an hour and can't be deleted | T7 | a fourth document left `extracting` |
| K07 | Extracting an upload failed with "the document has no text" | T7, T1 | a scanned PDF as a fourth document, `failed` |
| K08 | "It won't let me extract the call" | T8 | the call not yet read, its speakers not confirmed |
| K09 | A card shows "CallFailed: rate limited too many times" | T9 | that `error` on the contract card |
| K10 | Two readings of the RFP gave different lists | T10 | a second facts file with ten codes changed on split votes |
| K11 | The page preview of an RFP fact is blank | T11 | the copy is left without the RFP's PDF |
| K12 | Key dates is out of date after an edit | T9 | a fresh Key dates card, then an edit on screen with no rewrite |

## Also here

- `check-evidence.sh`: runs every command of `EVIDENCE.md` against a scratch copy and fails on the first error.
- The citations of the skill are checked by `tests/test_ayar_citations.py`.
