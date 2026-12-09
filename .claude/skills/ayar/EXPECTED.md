# Expected behaviours: "this is how it works, and here is why"

Use an entry only when the evidence matches it. An entry explains a BY DESIGN verdict, or backs the "why" of a NOT APP one (E14). Quote the entry, give its source, then say what the user can do.
`D 7.3` is `docs/DECISIONS.md` section 7, entry 3: read the entry before you quote it. No entry here, no "by design".

| # | What the user sees | Why | Source | What the user can do |
| --- | --- | --- | --- | --- |
| E1 | Two readings of one file differ: about 1 unit in 10 changes code, about 1 fact in 6 differs in some way | No temperature or seed is set, so every call is a fresh sample. Results are stored and shown again instead | D 0.6; D 2.6; D 2.6 | Work from the stored reading. Compare any difference with this noise first (`eval stability`) |
| E2 | The same file opened again shows the same facts and costs nothing | A result is found again by doc_id, sha256 and version | D 13.3; D 2.19; `src/fact_extractor/store/results.py:3-4` `found by the document's ID` | Read again only with `--refresh` |
| E3 | A fact is marked `2/3` or `1/3`, and its category looks odd | A split vote is kept as a "check this" marker. With no majority, the code first in the precedence wins: a missed fact costs more than an extra one | D 2.5; D 2.6; `src/fact_extractor/extract/label.py:4-5` `With no majority` | Recode or delete the fact |
| E4 | A heading, boilerplate or a contents line is not a fact; a question in a call is not a point by itself | The playbooks' reading rules | `src/fact_extractor/playbooks/rfp.md:29` `Most headings`; `src/fact_extractor/playbooks/call-transcript.md:18` `A question states no point by itself`; the per-type rules at the end of section 2 of `docs/DECISIONS.md` | Add the fact by hand if it matters |
| E5 | "Describe your approach" is not marked mandatory | `mandatory` and `desirable` come from modal verbs, in code, for R, S, G, C and X only | D 2.8; `src/fact_extractor/text/modal.py:9` `BINDS_BIDDER` | Set the flag by hand |
| E6 | A fact is in the document's own words, not a one-line statement | A figure of the statement was not in the units, or the statement dropped a qualifier | D 5.8; D 3.13 | Edit the wording |
| E7 | A call or note that disagrees with the RFP does not change it. Both stay, a conflict opens, and the current value is the higher level's | The ladder: a lower level never changes a higher one, and below level 1 nothing replaces anything automatically | D 7.3; D 8.2; `src/fact_extractor/bid/ladder.py:3-5` `never changes a fact from a higher one` | Resolve the conflict. Relying on the lower source is allowed and is logged as theirs (D 7.4) |
| E8 | Addendum 3 uploaded before addendum 2 still applies after it | "Later" means issue order, not upload order | D 7.5; `src/fact_extractor/bid/ladder.py:11-12` `addendum 3 loaded before addendum 2` | Check the issue numbers and dates in the Documents step |
| E9 | Two buyer sources giving different figures make a conflict, not an automatic winner | Buyer against buyer (levels 1 and 2) needs a person | D 8.2; `src/fact_extractor/bid/keys.py:14-15` `needs a person` | Resolve the `key` conflict, or set the value |
| E10 | A date replaces "TBD" even when it comes from a lower level | A dated value beats a placeholder at any level | D 8.2; `src/fact_extractor/bid/keys.py:12-13` `replaces an estimate or a placeholder` | Set the value by hand if the date is wrong |
| E11 | A call can't be extracted until its speakers are confirmed | The readiness gate: a wrong side creates false conflicts | D 7.8; D 7.23; `src/fact_extractor/bid/intake.py:312-320` `def _missing_speakers` | Confirm every speaker's side in the Documents step |
| E12 | An adviser hired by the buyer counts as the buyer | An "other" who acts for the buyer is level 2 | D 7.23; `src/fact_extractor/bid/levels.py:19-20` `the buyer's adviser too` | Change the speaker's side before the read |
| E13 | The same person is listed twice ("Lauren", "Lauren from Budget and Management Services") | A name is kept only as the document writes it | D 1.12 | Put both on the same side |
| E14 | A scanned PDF gives no facts, or fails with "the document has no text" | Text PDFs only | `src/fact_extractor/read/pdf.py:3-4` `Scanned pages (no text layer)`; `src/fact_extractor/bid/process.py:325-326` `the document has no text` | Upload an OCR'd file |
| E15 | A law cited, or an attachment missing from the PDF, is not flagged as an error | Attachments are often supplied separately | D 6.5 | Nothing: list it as a file to obtain |
| E16 | Repeated points show as one card; list items sit under one title | Groups change how facts are shown, never which facts exist | D 3.8; D 3.9 | Ungroup |
| E17 | A correction never changes `build/facts.json` | Changes go to an append-only ledger and are replayed on top | D 9.1; `src/fact_extractor/ledger/service.py:3-5` `are never touched` | Nothing: this is what makes undo exact |
| E18 | An undo can't be undone; reopening a conflict takes its edits back | Ledger rules | D 9.1; `src/fact_extractor/ledger/service.py:7-9` `An undo cannot be undone` | Make the change again |
| E19 | The chat asks "Shall I go ahead?" for some changes and not others | Under `risky` a plan waits for a change to a record, more than one fact, a conflict resolve, or a guess | D 9.19; `src/fact_extractor/chat/plan.py:63-67` `def why_ask` | `FACT_EXTRACTOR_CHAT_PLAN_APPROVAL=always` or `never` |
| E20 | The chat refuses, once, to edit a fact that is in an open conflict | It should resolve the conflict instead; an edit would leave it open | D 9.12; `src/fact_extractor/chat/guards.py:44-46` `def warn_once_in_conflict` | Choose a side of the conflict |
| E21 | The chat refuses an edit that drops figures | Unless the correction says it removes them | D 9.10; `src/fact_extractor/chat/guards.py:97-99` `def check_figures_kept` | Say that the figure should go |
| E22 | A follow-up question makes the chat search again | The history holds only question and answer text | D 9.22; `src/fact_extractor/chat/history.py:4-5` `never tool results` | Nothing |
| E23 | A card's answer has a line marked "not verified" | A figure in the line was in none of the facts it cites; the card still shows the line and lists it under `unchecked` | D 10.3; `src/fact_extractor/chat/card_cites.py:9-10` `the page says it was not verified` | Read the cited facts; write the card again |
| E24 | A card shows "Not written yet" after a read | Its run failed (the error is stored), or it was never queued: a read only queues the cards after it, and `bid run` never writes cards | `src/fact_extractor/chat/card_runner.py:195-198` `def queue_after_read` | "Write the cards" on the Overview, or `fact-extractor cards run --bid ID` |
| E25 | A card stays stale after a restart | A rewrite waits in the runner's memory, after a quiet time; a restart loses it | D 10.6 | Write the card |
| E26 | The first call of a reading shows 0 cached tokens | It warms the cache for the others | D 13.2 | Nothing |
| E27 | Two documents dropped together: the second waits | One job at a time per bid | D 7.26; `src/fact_extractor/bid/jobs.py:1-2` `run one at a time` | Wait |
| E28 | `FACT_EXTRACTOR_CHAT_PLANNING=heavy` stops the server from starting | A setting from a removed mode fails loudly instead of running another mode | D 9.34; `src/fact_extractor/settings.py:152-158` `that mode is gone` | Unset it |
| E29 | "Export CSV for sharing" lacks some facts | Facts that cite only internal documents are left out, and internal citations are dropped | D 4.4; `src/fact_extractor/ledger/listing.py:196-198` `def external_view` | Use the team export inside the team |
| E30 | RELATE, the 0.5 to 0.7 review band, the 0.7 threshold and the "depends" question give a wrong answer | They were never measured on real data | D 7.18; D 7.19; D 7.25; "Not measured" in `docs/DECISIONS.md` Open gaps (G1, G2) | See below |
| E31 | An addendum's changes show on the Changes page with no Undo; a value is "Kept, not restated" and its fact says "Check: not restated in ..." | A document's row is worked out from the bid each time, not stored, and is undone one link at a time. A later document that replaces a value's place without giving a new value keeps the old value and marks it | D 14.8; D 7.34; `src/fact_extractor/api/changes.py:16` `DOC_PREFIX` | Reject the link on the fact, or set the value on the Values page |
| E32 | A value the bid team set (in the chat or on the Values page) changed to what a later document says, or is "Under review" with a conflict "<document> gives <value>; the bid team set <ours>" | A document added to the bid after the team's last change of that value (or of that edited fact) that gives it another value opens a team conflict: Use the document, Keep ours, Ask the buyer. Issued on a later day than the change, the app chooses "Use the document" itself when the reading finishes: Changes shows "<document> applied (issued after the bid team's change)", and the team's value goes to the value's history with who, when, why and "Retired by <document>". Issued the same day or earlier, with no issue date, or when the documents disagree: the team's value stays, "Under review", until someone chooses. When the documents give the key more than one value the first option is "Use the documents": it retires the team's value ("Retired by the documents") and sets none, so the documents' own conflict asks which applies. A document added before the change is never weighed against it | D 7.5; `src/fact_extractor/ledger/service.py:213` `def apply_documents`; `src/fact_extractor/bid/team.py:124` `def verdict` | Choose on the conflict ("Keep ours" keeps the team's value); undo the app's own choice on the Changes page or reopen it: it is not written again. Setting the same value again (Values page or chat) is the same as "Keep ours": it closes the conflict with the reason given |

## E30 is not a defence

E30 is in this list so that you say it out loud. It never makes a wrong answer "expected":

- An unmeasured mechanism that gives a wrong answer is **APP (known weak area)**.
- Say that it is unmeasured, give the user the workaround (keep the RFP fact, reject the relation, resolve the conflict),
  and name `bid` (relate, pairs) as the owner.
- The same holds for the chat's known weak spots (D 9.20): they are measured, and they are still APP.

## What is not in this list

- A document stuck `extracting` and the refusal to delete it: a known bug with a fix that runs at server start (T7, G2).
- A refusal to remove or retype an extracted document: the code does it, but no decision records why. Say "this is how
  the code works" and do not call it "by design".
