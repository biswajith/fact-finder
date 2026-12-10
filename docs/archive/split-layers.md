Archived 2026-12-09: the trial was removed (DECISIONS 8.9); this is the record of the measurement.

# Split layers: LABEL, KEY and MENTIONS as separate calls (2026-11-30)

A mode that exists, is off by default, and was measured once on the two test RFPs. Nothing here says it should be adopted.

## 1. What was built, and how to turn it on

Today ("joined") one LABEL call answers five things per unit on one line: `ID|LABEL|flags|key=value|mentions`. Keys, and then names,
were added to that line in two pipeline versions, and each addition changed the prompt of the whole call and so made every stored
result stale. "Split" asks the same three things in three calls over the same units, all in the one parallel round on the one
cached prefix (system prompt and document):

| Layer | Line | Votes | Version constant |
| --- | --- | --- | --- |
| LABEL | `ID\|LABEL\|flags` | `votes` (3) | `LABEL_LAYER = "label-1"` |
| KEY | `ID\|key=value` | `key_votes` (3) | `KEY_LAYER = "key-1"` |
| MENTIONS | `ID\|mentions` | `mention_votes` (3) | `MENTIONS_LAYER = "mentions-1"` |

The constants are in `extract/label.py`; the task texts are in `extract/prompts/` (`layer-task.md`, `label-keys.md`, `label-mentions.md`). The voters and parsers are the ones joined mode uses
(`parse_labels`, `parse_keys`, `parse_mentions`, `vote`, `vote_key`, `vote_mentions`); the parsers take the field of the line to
read (`at=`; the defaults are the joined line's fields), so the voted result is the same `Voted` and everything after the vote
(facts, `labels.json`, the report's counts) is unchanged. The KEY and MENTIONS calls do not see the label, so the code applies the
two rules after the vote: a unit whose voted label is `-` or `=` keeps no key, and a `-` unit keeps no names (a `=` unit keeps the
names it adds). That is what `vote()` already did for joined mode. Coverage and the one re-ask (`CallSpec.cover`) work per call:
LABEL as before, KEY and MENTIONS count the units that have a line (`label.answered`; an empty field is an answer).

How to turn it on:

- `Config(layers="split", key_votes=3, mention_votes=3)` (`extract/config.py`). The default is `layers="joined"`.
- `fact-extractor extract FILE --deal-id D --layers split [--key-votes N] [--mention-votes N]`; the two vote counts default to `--votes`.
- `fact-extractor bid run BID --layers split` and `scripts/rebuild_bid.py ... --layers split` (`process.Options(layers="split")`).
- With `keys=False` split mode has only the LABEL layer.

What a split run stores:

- The stored version is `x-2+split` (`pipeline.version_for(cfg)`); a joined result stays `x-2`, byte for byte. A joined result is never
  found for a split request or the other way round (`tests/bid/test_process.py`). `ResultKey` and `version_of` are untouched.
- The report gains `mode: "split"`, `layers: {label, key, mentions}` (the version constants), `key_votes`, `mention_votes`, and
  `by_layer` with calls, input / cached / output tokens, estimated dollars, summed model seconds, and the incomplete and failed
  calls of each layer. A joined run's report has none of these keys (the golden fixtures compare the whole report, so it
  must not change): no `mode` means joined. Dollars are null when the job does not name its model; `extract` and `bid run` now do.
  (The two live split runs below were made before that fix, so their stored `by_layer.cost` is null; the tables use the call
  usage and `llm/cost.py`.)
- Not done, as asked: no per-layer version in the cache key, no re-run of one stale layer, `bid/plan.py` still estimates joined mode.

## 2. The three task texts

The LABEL layer is the existing task with `keys=False`, unchanged. The KEY and MENTIONS tasks reuse `key_rules` and `mention_rules`;
the only differences from the joined text are the line format, the sentence that referred to the label, and the closing line
("answer it" for "label it"). `rfp` playbook, two units shown.

LABEL:

```
TASK LABEL
Write exactly one line for each of these 2 units, in this order:
p1.1, p1.2

Line format: ID|LABEL|flags
LABEL is one of:
- a category code, when the unit states a point;
- = when the unit only continues, qualifies, or repeats the point of a unit shortly before it;
- - when the unit states no point.
A unit that makes two separate points of two categories gets both codes joined by +, the main one first, for example X+D. This is rare.
flags is empty or a comma-separated list of: post-award, risk, unclear. Decide each flag for each unit on its own. Units labelled = or - carry no flags.
Read each unit with the units around it before you label it.
After the last line write: END|number of lines
```

KEY (the standard key list is the one in `STANDARD_KEYS`, as in joined mode):

```
TASK KEY
Write exactly one line for each of these 2 units, in this order:
p1.1, p1.2

Line format: ID|key=value
key=value is empty for most units. Fill it only when the unit states one value that another document, or another place in this one, could state differently: a date or deadline, an amount of money, a count, a duration, a rate or weight, a limit, or the person or organisation in a named role. A unit that states a rule, a description or a list gets none. When a unit states several such values, give the one the unit is mainly about. A unit that only continues the point of the unit before it, or states no point, gets none.
key names what the value is the value of, as thing.attribute, ... [the joined text, word for word, with the standard keys]
value is the value alone with its unit of measure, ... [the joined text, word for word]
Read each unit with the units around it before you answer.
After the last line write: END|number of lines
```

The changed sentence of the joined text is "Units labelled = or - get none."

MENTIONS:

```
TASK MENTIONS
Write exactly one line for each of these 2 units, in this order:
p1.1, p1.2

Line format: ID|mentions
mentions is empty or the names the unit refers to, separated by ;. A name is a particular person, organisation, team, department, office, product, system or site, and a module, workstream, function or phase of the work, ... [the joined text, word for word] ... and leave out roles that name no one in particular (the contractor, evaluators, staff). A unit that states no point gets none; a unit that only continues the point of the unit before it gets the names it adds.
Read each unit with the units around it before you answer.
After the last line write: END|number of lines
```

The changed sentence of the joined text is "A unit labelled - gets none; a unit labelled = gets the names it adds."
The full texts are printed by `label.key_task(ids, pb)` and `label.mentions_task(ids)`. No snapshot file was added: the
tests compare the new texts with the joined ones (`tests/extract/test_split.py`), and no existing snapshot or golden file changed.

## 3. The measurement

Method: each RFP extracted once in split mode with `fact-extractor extract FILE --deal-id durham|ulster --layers split --store
runs-live-split` (both at the same time, 3 / 3 / 3 votes, model gpt-6-luna). Compared with the two joined runs that already exist:
A = `runs-live` (cold cache), B = `runs-live-b` (second extraction, warm cache: its cached tokens are 100%). S = split.
A against B is the noise: every split difference below is read against it. The comparison script is a throwaway
(`scratchpad/compare.py`, not in the repo). Dollars are `llm/cost.py` on each call's usage ($0.10 / $0.01 cached / $0.50 per M).
One run each, so these are single draws; the A-B pair is the only estimate of noise there is.

### 3.1 Cost, tokens, calls

Durham RFP (572 units):

| Run | Calls | Input | Cached | Output | Cost | Seconds |
| --- | --- | --- | --- | --- | --- | --- |
| A joined | 37 | 750,235 | 331,399 (44%) | 55,733 | $0.0731 | 55.8 |
| B joined (warm) | 37 | 750,235 | 750,124 (100%) | 59,663 | $0.0373 | 58.8 |
| S split | 85 | 1,698,883 | 907,210 (53%) | 104,222 | $0.1404 | 56.9 |
| S / A | 2.3x | 2.26x | | 1.87x | 1.92x | 1.02x |
| S / B | 2.3x | 2.26x | | 1.75x | 3.76x | 0.97x |

Ulster RFP (849 units):

| Run | Calls | Input | Cached | Output | Cost | Seconds |
| --- | --- | --- | --- | --- | --- | --- |
| A joined | 59 | 1,915,221 | 886,362 (46%) | 89,504 | $0.1565 | 71.9 |
| B joined (warm) | 59 | 1,915,221 | 1,915,044 (100%) | 86,673 | $0.0625 | 72.8 |
| S split | 137 | 4,405,998 | 2,422,535 (55%) | 155,485 | $0.3003 | 74.2 |
| S / A | 2.3x | 2.30x | | 1.74x | 1.92x | 1.03x |
| S / B | 2.3x | 2.30x | | 1.79x | 4.80x | 1.02x |

Per layer (calls / input / cached / output tokens / dollars). Joined has one LABEL kind that does all three jobs:

| Run | Layer | Durham | Ulster |
| --- | --- | --- | --- |
| A | LABEL (joined) | 24 / 492,912 / 317,443 / 30,437 / $0.0359 | 39 / 1,275,594 / 864,265 / 50,442 / $0.0750 |
| B | LABEL (joined) | 24 / 492,912 / 492,840 / 32,453 / $0.0212 | 39 / 1,275,594 / 1,275,477 / 49,437 / $0.0375 |
| S | LABEL | 24 / 476,904 / 288,707 / 25,897 / $0.0347 | 39 / 1,249,581 / 692,496 / 43,973 / $0.0846 |
| S | KEY | 24 / 485,064 / 275,563 / 22,641 / $0.0350 | 39 / 1,262,841 / 856,935 / 34,411 / $0.0664 |
| S | MENTIONS | 24 / 479,592 / 328,984 / 29,762 / $0.0332 | 39 / 1,253,949 / 851,007 / 40,574 / $0.0691 |
| A, B, S | STATE (same in all) | 11 calls, $0.0277 / $0.0098 / $0.0283 | 18 calls, $0.0682 / $0.0178 / $0.0679 |
| A, B, S | CHECK + XREF | $0.0095 / $0.0063 / $0.0091 | $0.0133 / $0.0072 / $0.0123 |

Reading: the split LABEL layer alone costs about what the joined LABEL did (the line is shorter, the document is the same);
KEY and MENTIONS each add about as much again, because each call sends the whole document and the prompt. Every call of a layer
is one more full read of the document, so the extra cost is the document read twice more per vote, not the answers. Seconds do not
change: the calls run in the one round. Cached share is in the same range as the cold joined run (44 to 46% against 53 to 55%);
the warm joined run B is the cost a re-run of a document within the cache window would pay.

Incomplete, retried or failed calls: none in either split run (every call `ok`; 2 Durham and 4 Ulster MENTIONS calls answered every unit but wrote no END line). Joined run A had one retried call (Ulster `LABEL2#2`, 74 of 75 units, fixed by the one re-ask); B none.

### 3.2 Labels

Winning label the same, over all units; and over units coded (not `-`, `=`) by either run:

| | Durham all | Durham coded | Ulster all | Ulster coded |
| --- | --- | --- | --- | --- |
| A vs B (noise) | 0.906 | 0.876 | 0.857 | 0.807 |
| A vs S | 0.869 | 0.826 | 0.814 | 0.745 |
| B vs S | 0.888 | 0.848 | 0.807 | 0.740 |

Point or not (coded at all): A-B 0.953 / 0.913, A-S 0.907 / 0.906, B-S 0.923 / 0.875 (Durham / Ulster).

Units with a split vote (the three label votes disagree):

| Run | Durham | Ulster |
| --- | --- | --- |
| A | 116 of 572 (0.203) | 228 of 849 (0.269) |
| B | 103 (0.180) | 294 (0.346) |
| S | 143 (0.250) | 231 (0.272) |

So the shorter line did not make the label vote steadier. In Durham split has more split votes than either joined run (0.250
against 0.180 and 0.203) and agrees with each joined run about 2 to 4 points less than they agree with each other. In Ulster the two
joined runs differ by 0.077 in split share, S sits between them, and S agrees with each about 4 to 5 points less than A with B.
The label layer is not steadier; its winning labels are a little less like the joined labels than the two joined runs are like each
other (about 2 to 4 points in Durham, 4 to 5 in Ulster), a small difference next to the A-B one.

### 3.3 Keys

| | Units keyed | Distinct keys | Of them standard | Units under a standard key |
| --- | --- | --- | --- | --- |
| Durham A / B / S | 43 / 43 / 53 | 38 / 38 / 47 | 11 / 12 / 12 | 16 / 16 / 17 |
| Ulster A / B / S | 47 / 59 / 69 | 34 / 43 / 52 | 16 / 17 / 15 | 27 / 30 / 29 |

Pairs: keyed in both over keyed in either (unit-set overlap); for units keyed in both, same key name, same value (`bid.keys.same`),
and both:

| Pair | Overlap | Same key | Same value | Same key and value |
| --- | --- | --- | --- | --- |
| Durham A-B (noise) | 41 of 45 = 0.911 | 35/41 = 0.854 | 38/41 = 0.927 | 34/41 = 0.829 |
| Durham A-S | 38 of 58 = 0.655 | 24/38 = 0.632 | 37/38 = 0.974 | 23/38 = 0.605 |
| Durham B-S | 38 of 58 = 0.655 | 25/38 = 0.658 | 37/38 = 0.974 | 24/38 = 0.632 |
| Ulster A-B (noise) | 43 of 63 = 0.683 | 27/43 = 0.628 | 40/43 = 0.930 | 25/43 = 0.581 |
| Ulster A-S | 44 of 72 = 0.611 | 28/44 = 0.636 | 42/44 = 0.955 | 26/44 = 0.591 |
| Ulster B-S | 51 of 77 = 0.662 | 31/51 = 0.608 | 47/51 = 0.922 | 27/51 = 0.529 |

- Split keys more units (Durham 53 against 43, Ulster 69 against 47 and 59). Most of the extra are units joined left empty (15 of
  the 58 in the Durham union and 25 of the 72 for Ulster A-S are split-only; joined-only are 5 and 3). The overlap is lower than A-B in
  Durham (0.655 against 0.911) and a little lower in Ulster (0.611 and 0.662 against 0.683, inside the spread).
- Same value: 0.92 to 0.97 for split against joined, the same as joined against joined (0.93). The value is not where they differ.
- Same key name: Ulster 0.61 to 0.64, the same as A-B (0.63). Durham 0.63 to 0.66 against 0.85 for A-B: lower. Much of it is the
  spelling of a suffix on a name (`automobile-liability.limit` or `automobile-liability-insurance.limit`; `hr-core-module.users` or
  `hr-core.users`), which the three votes of one layer also disagree on, in both modes.
- One joined defect that split does not have: in run A, 5 Durham values hold a second pair (`35 users;
  record-to-report-module.limited-users=247 users`): the line carried two `key=value`. Not in B, not in any split value (0 of
  122 keyed units across the two split runs).

Fifteen units where split and joined A differ on the key or value (not a random sample: the first of each kind after a shuffle with
seed 1, 7 Durham and 8 Ulster). "Looks right" is my reading of the unit.

| # | Unit | Joined A | Split | Looks right |
| --- | --- | --- | --- | --- |
| 1 | Durham p10.28 employers' liability, $1,000,000 each accident | `employers-liability.limit` | `employer-liability-insurance.limit` | neither: both fine, the votes of each disagree on the name |
| 2 | Durham p11.22 ADA aid, 48 hours before the event | `event.auxiliary-aid-request-deadline` (three different keys in three votes) | `ada-assistance.request-deadline` (three votes the same) | split: the same value, a steadier name |
| 3 | Durham p7.t2r4 HR Core, Users 100, Limited users 2900 | `hr-core-module.users`, value `100 users; ...limited-users=2,900 users` | `hr-core.users` = 100 users | split: the value is clean (the unit has two values; the rule says give the main one) |
| 4 | Durham p11.2 insurer notice, 5 business days | `contractor.insurance-notice-deadline` | `insurance-noncompliance.notice-period` | split slightly: the key has a role in it in the joined one |
| 5 | Durham p22.29 "Pricing must be provided in $USD" | none | `pricing.currency` = $USD | split |
| 6 | Durham p4.15 City advised by Info-Tech, now implementing Oracle | none | `implementation.partner` = Info-Tech | joined: Info-Tech is the City's adviser, not the implementation partner |
| 7 | Durham p22.2 "Overview of the company's growth trend over the last five years" | none | `company.growth-trend-period` = 5 years | joined: it is a request for content, not a value another document could state |
| 8 | Ulster p1.h7 heading `EDWARD JORDAN` | `buyer.contact` | `buyer.director` (votes: buyer.director, buyer.contact, general-services.director) | joined: the standard key, and the votes of split split three ways |
| 9 | Ulster p25.13 refund / inventory "within ten (10) days" of termination | `termination.notice-period` = 10 days | `contract.termination-inventory-deadline` = 10 days | split: it is not a notice period (same in p25.12) |
| 10 | Ulster p34.1 "questions ... 10 days prior to submittal return date" | `questions.due` = 2026-08-18 | `questions.due` = 10 days prior to submittal return date | mixed: split says what the unit says; joined's date is not in the unit (it comes from the schedule) and is the more useful for matching |
| 11 | Ulster p13.6 "Responder will invoice the County monthly" | `invoice.frequency` = monthly | `payment.terms` = monthly | joined: the standard key names payment terms, not an invoice frequency |
| 12 | Ulster p15.t1r5 schedule row "Notice of Intent to Award, week of September 28" | `award.date` | `intent-to-award.date` | split |
| 13 | Ulster p34.2 fax to Brenden Boughton, Principal Buyer | none | `buyer.contact` = Brenden Boughton, Principal Buyer | split |
| 14 | Ulster p7.5 "Proposals will remain valid until the execution of a contract" | none (1 of 3 votes) | `proposal.validity-period` = until execution of contract (3 of 3) | split |
| 15 | Ulster p10.11 "Vendors located within Ulster County will receive five points" | none (1 of 3 votes, under another key) | `vendor-in-ulster-county.points` = 5 points | neither: a score rule, borderline |

Tally of the 15: split 8 (2, 3, 4, 5, 9, 12, 13, 14), joined 4 (6, 7, 8, 11), neither or mixed 3 (1, 10, 15). The four where joined is
right are mostly split over-keying: a rule or a description given a key (6, 7), because the KEY call is asked only about keys and fills
the line more often. Overall the split run keyed about 10 to 20 more units per RFP; whether the extra are mostly right or mostly
noise is not measured here (no human keys exist), and the sample above suggests about half.

### 3.4 Mentions

| | Units with a mention | Mentions | Distinct names |
| --- | --- | --- | --- |
| Durham A / B / S | 194 / 206 / 260 | 339 / 338 / 530 | 233 / 208 / 388 |
| Ulster A / B / S | 189 / 207 / 385 | 310 / 331 / 706 | 99 / 109 / 285 |

| Pair | Units with names in either | In both (unit-set overlap) | Mean per-unit name overlap | Identical sets |
| --- | --- | --- | --- | --- |
| Durham A-B (noise) | 240 | 160 (0.667) | 0.533 | 111 = 0.463 |
| Durham A-S | 291 | 163 (0.560) | 0.393 | 90 = 0.309 |
| Durham B-S | 298 | 168 (0.564) | 0.380 | 89 = 0.299 |
| Ulster A-B (noise) | 250 | 146 (0.584) | 0.489 | 107 = 0.428 |
| Ulster A-S | 421 | 153 (0.363) | 0.190 | 45 = 0.107 |
| Ulster B-S | 432 | 160 (0.370) | 0.194 | 49 = 0.113 |

Split asks the MENTIONS call about names alone and it names much more: 1.6 times as many names in Durham, 2.3 times in Ulster, and
many more distinct spellings (Ulster 285 against about 100). From a sample of 20 units, what split adds is of three kinds:
real names joined missed (`Final Award (Target)`, `Oracle Solution Components`, `New York State Labor Law Section 220-e`);
generic terms the rule says to leave out (`Firm`, `Services`, `City`, `County`, `Federal`, `milestones`, `deliverables`);
and spelling variants. So split's mentions are not as good by this measure: they agree with joined much less than joined agrees with itself,
and the part that differs looks like a looser reading of the same rule, with more names that are not names of anyone. No human
list of names exists, so precision of either mode is unknown.

### 3.5 Recall by source ID, and unit labels

`eval score`, the same reference lists as in `docs/live-run-2026-11-30.md`:

| RFP | Run | Facts | Recall (by ID) | Recall (same code) |
| --- | --- | --- | --- | --- |
| Durham (238) | A joined | 394 | 0.987 (235) | 0.882 |
| Durham | B joined | 401 | 0.987 (235) | 0.887 |
| Durham | S split | 372 | 0.975 (232) | 0.887 |
| Ulster (467) | A joined | 536 | 0.959 | 0.640 |
| Ulster | B joined | 546 | 0.955 | 0.630 |
| Ulster | S split | 511 | 0.938 | 0.602 |

Split has fewer facts (372 and 511 against 394 / 401 and 536 / 546) and slightly lower recall by ID (3 reference facts fewer in
Durham, about 10 in Ulster); A and B differ by 0 and 2 facts. Same-code recall is level in Durham and 0.03 to 0.04 lower in
Ulster, where A and B differ by 0.01. By category in Ulster: E found 12 of 18 (A: 18, B: 18), S 32 of 43 (34), B 27 of 29 (28); in
Durham S 22 of 25 (25). It is the label layer being a little less generous in some categories; with one run of each the size of the
effect is a few units.

`eval labels` against `evals/labels/<rfp>.tsv` (provisional: no human label yet, so only the units where the reference list and the
second annotator agree; these figures flatter the extractor), is the unit a point at all: precision / recall (true / false positive / missed):

| | Durham | Ulster |
| --- | --- | --- |
| A joined | 0.932 / 1.000 (41 / 3 / 0) | 0.927 / 0.974 (38 / 3 / 1) |
| B joined | 0.932 / 1.000 (41 / 3 / 0) | 0.884 / 0.974 (38 / 5 / 1) |
| S split | 0.932 / 1.000 (41 / 3 / 0) | 0.923 / 0.923 (36 / 3 / 3) |

Durham is the same in all three. In Ulster split misses 2 more points than joined (3 against 1 of 39), while A and B differ by 2
false positives and no missed point. Two units out of 65; the Ulster E recall is 0.333 (1 of 3) against 1.000, three units.

## 4. Verdict

1. **Does split cost more, and by how much?** Yes: 85 calls against 37 in Durham and 137 against 59 in Ulster, 2.3 times the input
   tokens, 1.7 to 1.9 times the output tokens, and 1.92 times the dollars against the cold joined run ($0.140 against $0.073;
   $0.300 against $0.157). Against the warm run B it is 3.8 and 4.8 times, but B is a figure for a document read twice within the
   cache window, not the normal cost. Wall time is the same (56.9 against 55.8 and 58.8; 74.2 against 71.9 and 72.8). The cost is
   the document read again for each of the two added layers, per vote. With one vote each for KEY and MENTIONS
   (`--key-votes 1 --mention-votes 1`) the added cost would be about a third of what was measured; the quality of one vote was
   not measured here.
2. **Are keys and mentions as good, within noise?** Keys: the value agreement is the same as noise (0.92 to 0.97), the key-name
   agreement is the same in Ulster and lower in Durham (0.63 to 0.66 against 0.85), and split finds more keys, about half of
   the extra ones looking right on the 15 read. Not clearly better, not worse, and the Durham name agreement is outside the noise
   we have. Mentions: not as good: far fewer names agree with joined than joined agrees with itself, and the extra names are
   partly generic words the rule says to leave out. The label layer: slightly less like joined than joined is like itself, and
   recall by ID is 1 to 2 points lower (Durham 0.975 against 0.987; Ulster 0.938 against 0.955 and 0.959), with the split-vote share not lower. All of this is two documents, one run each.
3. **What adopting it would still need, and what it would buy.** Need: a per-layer version in the result's cache key (today
   `x-2+split` is one string for the whole result, so changing one layer's prompt still makes every stored split result stale); the code to
   re-run only the layer whose version is stale and merge it with the stored layers (`labels.json` would have to keep each layer's
   votes, not only the voted result, to re-vote a layer on its own: today it keeps `votes` and `key_votes`, and not the names'
   votes); a way to extract stored bids again (every stored joined bid is `x-2` and would not be found); and a decision about
   what to do with the three effects above (keys over-fill, names looser, labels slightly different). Buy: a change to the KEY or
   MENTIONS prompt would cost two layers of calls (a third each of the current extraction) instead of a whole stale extraction, which
   matters only if keys and names keep being changed; and the layers can have their own number of votes and, later, their own model.
   It does not buy a better LABEL vote.

## 5. What this does not show

- One run of each mode and RFP. The only noise estimate is two joined runs, and the Ulster joined runs already differ by 0.077 in split
  votes; a single split run cannot say a difference of a few points is real.
- No human labels, keys or names. "Looks right" in 3.3 is my reading of 15 units, chosen by shuffle, from 81 that differ; it is
  not a measure of precision. Recall by ID uses lists written for the facts, not for keys or names. The unit-label figures are
  provisional and flatter the extractor.
- Only the two RFPs. Not the call transcripts or deal notes (their playbooks and shorter documents may behave differently), and not a
  second document in a bid, where `known_keys` is shown to the KEY layer (it is passed, and the tests show it, but no live bid was
  run in split mode).
- One vote count (3 / 3 / 3). Whether one KEY or one MENTIONS vote suffices was not tried.
- Cost depends on the cache. Split and joined A started cold at the same moment; B was warm. The prices are the project's estimate.
- Nothing downstream was run on split results: no bid build, chat or chat eval, no conflicts.
- Time per call was not compared beyond total seconds; the run-to-run spread of seconds is a few percent in the joined pair.
- The default is not changed and nothing here argues that it should be.

Reproduce (spends tokens): `uv run fact-extractor extract "<pdf>" --deal-id durham --layers split --store runs-live-split`. The runs are in `runs-live-split/`
(ignored by git).
