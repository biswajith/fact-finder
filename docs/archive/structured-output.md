Archived 2026-12-09: the trial was removed (DECISIONS 8.10); this is the record of the measurement.

# Structured output: the LABEL call as schema-constrained JSON (2026-11-30)

A mode that exists, is off by default, and was measured once on the two test RFPs. Nothing here says it should be adopted.

The question: the LABEL call asks for one pipe-delimited line per unit (`ID|LABEL|flags|key=value|mentions`) and code then parses
the lines, counts the units answered, asks again once when units are missing, and puts up with a missing END line; the source text is
altered (` | ` becomes ` ; `) so it cannot look like the format. Would the API's strict JSON output, with the unit IDs, labels and
flags as enums, make that machinery unnecessary, without dropping more units, costing much more, or changing the labels beyond
run-to-run noise?

## 1. What was built, and how to turn it on

- `llm/types.py`: `Request.schema: dict[str, object] | None = None`, a strict JSON schema the answer must follow.
  `llm/openai_client.py`: the client uses Chat Completions with streaming (as before) and, when the request has a schema, adds
  `response_format={"type": "json_schema", "json_schema": {"name": "answer", "schema": ..., "strict": True}}`. Without a schema the
  field is not in the call at all, so the request is what it was (the golden `WIRE` example is unchanged). The SDK installed
  is `openai 3.42.1`. Streaming works with it unchanged: the text arrives in `delta.content` pieces, the first piece is `{`, so the
  warm-up in `calls.py` `run_round` ("first text streamed") works as before. `Scripted` answers a schema request like any other and
  the recorded `Request` holds the schema.
- `extract/config.py`: `Config(output="lines"|"json", json_shape="array"|"object")`. Default `lines`. `output="json"` with
  `layers="split"` is refused (`ValueError`, "works with the joined layers only"); the CLI shows it as `error: ...`.
- `extract/label_json.py` (new): the two schemas (`label_schema`), the task text (`label_task_json`), and the readers
  (`parse_labels_json`, `parse_keys_json`, `parse_mentions_json`, `covered_json`) that give the same `Label`, `KeyValue` and `Names`
  values the line parsers give. `extract/label.py` gained `label_of` (the one rule for which codes are allowed, now shared by the line
  parser and the JSON reader).
- `extract/pipeline.py`: the LABEL layer in JSON mode has its own task, schema and coverage function; the stored version is
  `x-2+json-array` or `x-2+json-object` (`version_for`), the default stays `x-2`; the report of a JSON run adds `output` and
  `json_shape` (a lines run's report is unchanged). `extract/calls.py`: `CallSpec.schema`; a JSON answer has no END line, so the
  "no END line" log is skipped for it. The coverage count and the one re-ask work unchanged.
- Switch: `fact-extractor extract FILE --deal-id D --output json [--json-shape array|object]`, `fact-extractor bid run BID --output json
  [--json-shape ...]`, `scripts/rebuild_bid.py ... --output json [--json-shape ...]` (`process.Options(output=, json_shape=)`).

An answer that is not valid JSON, or is cut, is read up to its last complete unit entry (`label_json._closers`); what is left is
the partial answer, which the coverage count and the re-ask then treat as for lines. A cut answer (`finish_reason: length`) is
`partial`, as before. Nothing raises.

## 2. The two schema shapes

Both are strict (`strict: true`: every property required, `additionalProperties: false`). `label` is an enum of the playbook's
category codes plus `=` and `-`; `also` is the second code of a two-point unit or `""`; `flags` an array of an enum;
`key`, `value` strings (empty when none), `mentions` an array of strings. The task text is the line task's rules unchanged
(what a label is, flags, key rules, mention rules) with the "Line format" and END parts replaced by a description of the fields
(`label_task_json`).

**array**: the model may still skip or repeat a unit.

```
{"type": "object", "required": ["units"], "additionalProperties": false, "properties": {"units": {"type": "array", "items": {
   "type": "object", "additionalProperties": false,
   "required": ["id", "label", "also", "flags", "key", "value", "mentions"],
   "properties": {"id": {"type": "string", "enum": ["p1.1", "p1.2"]},        <- exactly this call's units
                  "label": {"type": "string", "enum": ["B","C","G","X","D","S","E","R","=","-"]},
                  "also": {"type": "string", "enum": ["B","C","G","X","D","S","E","R",""]},
                  "flags": {"type": "array", "items": {"type": "string", "enum": ["post-award","risk","unclear"]}},
                  "key": {"type": "string"}, "value": {"type": "string"},
                  "mentions": {"type": "array", "items": {"type": "string"}}}}}}}
```

answer: `{"units":[{"id":"p1.1","label":"D","also":"","flags":[],"key":"x.y","value":"3","mentions":[]}, ...]}`

**object**: one required property per unit ID of the call, so a unit cannot be skipped or repeated. The unit's shape is
defined once under `$defs` and referenced, because the schema is billed as input tokens (60 inline copies were 3,047 input
tokens in a probe, 60 references 937).

```
{"type": "object", "required": ["p1.1", "p1.2"], "additionalProperties": false,
 "properties": {"p1.1": {"$ref": "#/$defs/unit"}, "p1.2": {"$ref": "#/$defs/unit"}},
 "$defs": {"unit": {"type": "object", "additionalProperties": false,
                    "required": ["label", "also", "flags", "key", "value", "mentions"], "properties": { ... as above ... }}}}
```

answer: `{"p1.1":{"label":"D","also":"","flags":[],"key":"x.y","value":"3","mentions":[]}, "p1.2":{...}}`

Strict-mode limits (one tiny live probe each, `gpt-6-luna` through the project's endpoint, the SDK has no figures):

- Property names like `p1.1` and `p2.t1r1` and a `$ref` into `$defs` are accepted.
- An object schema with 60, 500 and 1,500 properties (one required property per unit, shared `$defs`) was accepted; the documented limit
  is 5,000 properties in all (not tested). The 1,500-property schema cost about 15 input tokens per unit.
- An enum of 1,200 IDs was refused: "Expected at most 1000 enum values in total within a single schema". So the array shape's ID enum, plus
  the 10 + 9 + 3 values of the other enums, caps a call at about 975 units; the object shape has no such limit.
- At the current 60 units per call (`cfg.units_per_label_call`) both fit by a wide margin. The practical limit is the output cap, not the schema: the
  longest JSON LABEL answer was 3,201 output tokens (reasoning included) against `label_max_output_tokens = 4000`, so a call much
  larger than 60 units would need that cap raised. Largest workable call by the schema alone: array about 975, object at least 1,500 (probed).

## 3. The measurement

Method: each RFP extracted once per shape: `fact-extractor extract FILE --deal-id durham|ulster --output json --json-shape array|object
--store runs-live-json` (model gpt-6-luna, 3 votes, joined layers, 4 extractions; the shapes in the same store under their own
versions). Compared with the two line-format runs that exist: A = `runs-live` (cold cache), B = `runs-live-b` (warm cache). JA =
JSON array, JO = JSON object. A against B is the noise: every difference below is read against it. One run each, so these are
single draws. The comparison is a throwaway script (not in the repo). Dollars are `llm/cost.py` on each call's usage ($0.10 /
$0.01 cached / $0.50 per M). The JSON runs were made after A and B, so part of their prefix was already in the provider's cache
(their cached share is 72 to 78%, not the 44 to 47% of A): compare tokens first, dollars second.

### 3.1 Dropped units (the main question)

LABEL calls: one per page-group per vote, 24 for Durham (1,716 units asked over all calls) and 39 for Ulster (2,547).
"First try" counts units the first answer had a usable entry for; a call is re-asked once when it is short.

| Run | Calls | Units asked | Answered on first try | Calls re-asked | Unanswered after the re-ask | Duplicate IDs | Unknown IDs | Invalid or cut JSON | Calls with no END line |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Durham A lines | 24 | 1,716 | 1,716 | 0 | 0 | 0 | 0 | | 2 |
| Durham B lines | 24 | 1,716 | 1,716 | 0 | 0 | 0 | 0 | | 2 |
| Durham JSON array | 24 | 1,716 | 1,716 | 0 | 0 | 0 | 0 | 0 | |
| Durham JSON object | 24 | 1,716 | 1,716 | 0 | 0 | 0 | 0 | 0 | |
| Ulster A lines | 39 | 2,547 | 2,546 | 1 (1 unit short) | 0 | 0 | 0 | | 2 |
| Ulster B lines | 39 | 2,547 | 2,547 | 0 | 0 | 0 | 0 | | 1 |
| Ulster JSON array | 39 | 2,547 | 2,547 | 0 | 0 | 0 | 0 | 0 | |
| Ulster JSON object | 39 | 2,547 | 2,547 | 0 | 0 | 0 | 0 | 0 | |

No call was `failed`, `partial` (cut at the token cap) or `incomplete` in any of the eight runs. `units_unanswered_votes` is 0 in all. The
line format dropped 1 unit in 8,526 asked over the four line-format-and-RFP runs (the one re-ask fixed it); JSON dropped none in
8,526 over four. The lines runs also have the known "no END line" calls (answers complete, last line missing: 7 of 126 calls),
which JSON does not have since there is no END line to forget.

Lines that the line format reads wrongly, which the JSON cannot do (counted from the stored call outputs):

| Run | Lines with a sixth `\|` field | of them with text in it (a name that the parser reads as nothing) | Values with a second `key=value` |
| --- | --- | --- | --- |
| Durham A / B | 96 / 152 of 1,716 | 13 / 13 | 5 / 0 |
| Ulster A / B | 235 / 192 of 2,547 | 49 / 36 | 0 / 0 |
| Durham, Ulster JSON array and object | not possible | | 0 (all four) |

An example of a sixth field is `p5.20|C|post-award|||City`: an empty key field followed by the names, written as two `|`.
`parse_mentions` reads the fifth field and so loses the name. It is 5 to 9% of the lines, 1 to 2% with something lost.

### 3.2 Cost, tokens, calls, seconds

Whole extraction (every call: LABEL, STATE, CHECK, XREF):

| Run | Calls | Input | Cached | Output | Cost | Seconds |
| --- | --- | --- | --- | --- | --- | --- |
| Durham A lines (cold) | 37 | 750,235 | 331,399 (44%) | 55,733 | $0.0731 | 55.8 |
| Durham B lines (warm) | 37 | 750,235 | 750,124 (100%) | 59,663 | $0.0373 | 58.8 |
| Durham JSON array | 37 | 764,587 | 552,956 (72%) | 85,309 | $0.0693 | 56.0 |
| Durham JSON object | 37 | 779,503 | 605,356 (78%) | 82,883 | $0.0649 | 56.7 |
| Ulster A lines (cold) | 59 | 1,915,221 | 886,362 (46%) | 89,504 | $0.1565 | 71.9 |
| Ulster B lines (warm) | 59 | 1,915,221 | 1,915,044 (100%) | 86,673 | $0.0625 | 72.8 |
| Ulster JSON array | 59 | 1,936,536 | 1,470,725 (76%) | 125,082 | $0.1238 | 67.7 |
| Ulster JSON object | 59 | 1,958,601 | 1,417,122 (72%) | 122,573 | $0.1296 | 73.2 |

The LABEL calls alone (24 and 39 calls):

| Run | Input | Cached | Output | Output per call, median / max | Model seconds per call, mean / max | First token, mean / the warm-up call |
| --- | --- | --- | --- | --- | --- | --- |
| Durham A | 492,912 | 317,443 | 30,437 | 1,301 / 1,790 | 8.6 / 13.1 | 4.5 s / 3.5 s |
| Durham B | 492,912 | 492,840 | 32,453 | 1,390 / 1,962 | 8.8 / 12.8 | 4.7 / 2.6 |
| Durham JSON array | 507,264 | 295,672 | 60,346 | 2,596 / 3,091 | 16.7 / 45.9 | 5.3 / 5.9 |
| Durham JSON object | 522,180 | 348,072 | 57,419 | 2,408 / 3,201 | 15.6 / 25.7 | 6.5 / 5.2 |
| Ulster A | 1,275,594 | 864,265 | 50,442 | 1,430 / 1,926 | 9.0 / 12.7 | 5.2 / 2.6 |
| Ulster B | 1,275,594 | 1,275,477 | 49,437 | 1,364 / 1,694 | 9.5 / 12.8 | 5.6 / 4.5 |
| Ulster JSON array | 1,296,909 | 831,158 | 90,019 | 2,463 / 2,932 | 14.2 / 18.9 | 5.6 / 3.2 |
| Ulster JSON object | 1,318,974 | 777,555 | 86,906 | 2,370 / 3,072 | 14.3 / 19.0 | 5.5 / 5.2 |

Reading:

- **Output tokens** are the cost of JSON. LABEL output is 1.8 to 2.0 times the lines' (Durham 60,346 and 57,419 against 30,437 and 32,453;
  Ulster 90,019 and 86,906 against 50,442 and 49,437); the whole extraction's output is 1.39 to 1.53 times (Durham) and 1.37 to 1.44 (Ulster),
  because STATE, CHECK and XREF are unchanged. The visible text is 3.5 times as long (183,264 characters against 52,101 for Durham array
  against A) but the output tokens also hold the model's reasoning, which I cannot split out, so the tokens grow by less than the text.
- **Input tokens** grow by the schema: array +14,352 (+1.9%) Durham and +21,315 (+1.1%) Ulster, about 640 to 690 tokens per LABEL call;
  object +29,268 (+3.9%) and +43,380 (+2.3%), about 1,330 to 1,380 per call (an ID costs about 22 tokens as a property, 11 as an
  enum value). The schema sits after the document, so the cached prefix was still found: 72 to 78% cached in the JSON runs, against 44 to 46% in the
  cold line runs, since the JSON runs were made when the document was already cached.
- **Dollars, with the cache taken out.** Because the cache differed, two bounds: every input token at the uncached price / at the cached
  price, with the call's own output: Durham A $0.1029 / $0.0354, B $0.1049 / $0.0373, array $0.1191 / $0.0503, object $0.1194 / $0.0492;
  Ulster A $0.2363 / $0.0639, B $0.2349 / $0.0625, array $0.2562 / $0.0819, object $0.2571 / $0.0809. So JSON costs about 15% more
  (Durham) and 9% more (Ulster) with a cold cache and 28 to 38% more with a warm one (output is five times the input price, so it
  weighs more when the input is cheap). The actual dollars of the JSON runs ($0.0693, $0.0649; $0.1238, $0.1296) are below the cold line
  runs only because their cache was warmer; they are not a saving.
- **Seconds.** The whole extraction takes the same time (Durham 56.0 and 56.7 against 55.8 and 58.8; Ulster 67.7 and 73.2 against 71.9 and 72.8), because the
  XREF call (50 to 60 s) is the longest in every mode and the LABEL calls run beside it. A single LABEL call takes about 1.6 to 1.9 times as long (mean 8.6 to 9.5 s becomes
  14 to 17 s) and the slowest was 45.9 s (Durham array; call timeout 120 s). The time to the first token is about the same except in
  the warm-up call and the slowest first tokens (Durham: 3.5 and 2.6 s become 5.9 and 5.2 s; slowest of any label call 7.8 and 8.7 s become 9.5 and 16.4 s), which is under
  the 10 s `warmup_timeout` but not by a lot; the extra first-token time is plausibly the provider preparing a new schema, which I
  did not test separately.
- **Headroom.** The longest JSON answer used 3,201 of the 4,000 output tokens allowed per LABEL call (lines: 1,962). Nothing was cut; a longer call or a
  more verbose model would be.

### 3.3 Labels

Winning label the same, over all units; and over units coded (not `-`, `=`) by either run; and "is it a point" (coded at all):

| | Durham all | coded | point | Ulster all | coded | point |
| --- | --- | --- | --- | --- | --- | --- |
| A vs B (noise) | 0.906 | 0.876 | 0.953 | 0.857 | 0.807 | 0.913 |
| array vs A / vs B | 0.893 / 0.900 | 0.866 / 0.869 | 0.941 / 0.942 | 0.813 / 0.848 | 0.744 / 0.791 | 0.912 / 0.909 |
| object vs A / vs B | 0.881 / 0.883 | 0.848 / 0.848 | 0.937 / 0.949 | 0.832 / 0.853 | 0.775 / 0.796 | 0.906 / 0.910 |
| array vs object | 0.897 | 0.876 | 0.958 | 0.874 | 0.819 | 0.914 |

Units with a split vote (the three label votes disagree): Durham A 116 of 572 (0.203), B 103 (0.180), array 112 (0.196), object 133 (0.233);
Ulster A 228 of 849 (0.269), B 294 (0.346), array 237 (0.279), object 226 (0.266).

JSON agrees with lines about as much as lines agree with lines in Durham (array 0.893 and 0.900 against 0.906; object 0.881 and 0.883, 2 to 3
points lower), and in Ulster a little less for the array (0.813 and 0.848 against 0.857) and about the same for the object (0.832 and 0.853).
The share of split votes sits inside the line runs' own spread, except Durham object (0.233 against 0.180 to 0.203). The two shapes agree
with each other (0.897, 0.874) as much as the line runs do.

### 3.4 Keys

| | Units keyed | Distinct keys |
| --- | --- | --- |
| Durham A / B / array / object | 43 / 43 / 40 / 37 | 38 / 38 / 36 / 33 |
| Ulster A / B / array / object | 47 / 59 / 39 / 50 | 34 / 43 / 27 / 37 |

Pairs: keyed in both over keyed in either; for units keyed in both, the same key name, the same value (`bid.keys.same`) and both:

| Pair | Keyed in both / either | Same key | Same value | Both |
| --- | --- | --- | --- | --- |
| Durham A-B (noise) | 41/45 = 0.911 | 0.854 | 0.927 | 0.829 |
| Durham A-array / B-array | 37/46 = 0.804; 36/47 = 0.766 | 0.676; 0.639 | 0.973; 0.917 | 0.676; 0.611 |
| Durham A-object / B-object | 36/44 = 0.818; 35/45 = 0.778 | 0.778; 0.771 | 0.972; 0.943 | 0.750; 0.743 |
| Durham array-object | 37/40 = 0.925 | 0.865 | 0.973 | 0.865 |
| Ulster A-B (noise) | 43/63 = 0.683 | 0.628 | 0.930 | 0.581 |
| Ulster A-array / B-array | 31/55 = 0.564; 35/63 = 0.556 | 0.742; 0.829 | 0.935; 1.000 | 0.677; 0.829 |
| Ulster A-object / B-object | 33/64 = 0.516; 42/67 = 0.627 | 0.788; 0.714 | 0.909; 0.857 | 0.697; 0.595 |
| Ulster array-object | 34/55 = 0.618 | 0.824 | 0.882 | 0.706 |

The values are the same as often as in the noise (0.86 to 1.00 against 0.93). Which units get a key differs a little more than line against line
in Durham (0.77 to 0.82 against 0.91) and in Ulster (0.52 to 0.63 against 0.68), and JSON keys somewhat fewer units than the first line
run in three of four. Key names are the same as often as in the noise or a little less (Durham array 0.64 to 0.68 against 0.85; the rest inside 0.71 to 0.83 against 0.63 to 0.85). I did not read the
differing units by hand.

### 3.5 Mentions

| | Units with a mention | Mentions | Distinct names |
| --- | --- | --- | --- |
| Durham A / B / array / object | 194 / 206 / 264 / 231 | 339 / 338 / 480 / 448 | 233 / 208 / 320 / 316 |
| Ulster A / B / array / object | 189 / 207 / 294 / 293 | 310 / 331 / 448 / 481 | 99 / 109 / 196 / 214 |

| Pair | Units with names in either | In both | Mean per-unit name overlap | Identical sets |
| --- | --- | --- | --- | --- |
| Durham A-B (noise) | 240 | 0.667 | 0.533 | 0.463 |
| Durham array vs A / B | 282 / 297 | 0.624 / 0.582 | 0.465 / 0.441 | 0.379 / 0.364 |
| Durham object vs A / B | 258 / 263 | 0.647 / 0.662 | 0.491 / 0.494 | 0.403 / 0.414 |
| Durham array-object | 294 | 0.684 | 0.588 | 0.534 |
| Ulster A-B (noise) | 250 | 0.584 | 0.489 | 0.428 |
| Ulster array vs A / B | 353 / 376 | 0.368 / 0.332 | 0.245 / 0.209 | 0.187 / 0.152 |
| Ulster object vs A / B | 348 / 370 | 0.385 / 0.351 | 0.287 / 0.253 | 0.216 / 0.181 |
| Ulster array-object | 365 | 0.608 | 0.476 | 0.395 |

JSON names more: 1.3 to 1.4 times the names in Durham, 1.4 to 1.5 times in Ulster, and about twice as many distinct spellings in Ulster, and
the two JSON shapes agree with each other (0.476 to 0.588) about as lines agree with lines. In Durham the agreement with the line runs is near
the noise (0.44 to 0.49 against 0.53). In Ulster it is far below it (0.21 to 0.29 against 0.49). Ten units where the array names and neither line run does:
the names are the buyer or a generic word the rule says to leave out (`City`, `County`, `Proposer`, `responder`, `services`, `report`,
`references`), plus a few real names (`Oracle`, `UBE`). So the JSON mode reads the mention rule more loosely, as split mode did (docs/archive/split-layers.md 3.4), and
it is not the shifted lines of 3.1 (those lose names in 13 to 49 lines).

### 3.6 Recall, and the unit labels

`eval score`, the same reference lists as in `docs/live-run-2026-11-30.md`:

| RFP | Run | Facts | Recall (by ID) | Recall (same code) |
| --- | --- | --- | --- | --- |
| Durham (238) | A lines | 394 | 0.987 | 0.882 |
| Durham | B lines | 401 | 0.987 | 0.887 |
| Durham | JSON array | 389 | 0.992 | 0.874 |
| Durham | JSON object | 386 | 0.992 | 0.861 |
| Ulster (467) | A lines | 536 | 0.959 | 0.640 |
| Ulster | B lines | 546 | 0.955 | 0.630 |
| Ulster | JSON array | 549 | 0.955 | 0.606 |
| Ulster | JSON object | 540 | 0.953 | 0.608 |

`eval labels` against `evals/labels/<rfp>.tsv` (provisional: no human label yet; the figures flatter the extractor), is the unit a point at all,
precision / recall (true / false positive / missed):

| | Durham | Ulster |
| --- | --- | --- |
| A lines | 0.932 / 1.000 (41 / 3 / 0) | 0.927 / 0.974 (38 / 3 / 1) |
| B lines | 0.932 / 1.000 (41 / 3 / 0) | 0.884 / 0.974 (38 / 5 / 1) |
| JSON array | 0.932 / 1.000 (41 / 3 / 0) | 0.867 / 1.000 (39 / 6 / 0) |
| JSON object | 0.976 / 1.000 (41 / 1 / 0) | 0.867 / 1.000 (39 / 6 / 0) |

Recall by ID is level (Durham 0.992 against 0.987, Ulster 0.953 and 0.955 against 0.955 and 0.959). Same-code recall is lower: Durham 0.861 and 0.874
against 0.882 and 0.887 (the lines runs differ by 0.005); Ulster 0.606 and 0.608 against 0.640 and 0.630 (they differ by 0.010). That is 3 to 5 reference facts
of 238 and 10 to 16 of 467 coded differently. On the provisional unit set the JSON runs miss no point, and have 1 to 6 false positives (lines 3 to 5).

## 4. Verdict

1. **Dropped units.** The same, and nothing to show a difference: lines dropped 1 unit in 8,526 (one re-ask, fixed), JSON array and object
   dropped none (0 duplicate IDs, 0 unknown IDs, 0 invalid or cut answers, 0 re-asks, in 63 calls each). The object shape did not
   need the re-ask here, but neither did the array shape, so this run cannot say that the object shape is what makes it unnecessary: it
   cannot skip a unit, which is a guarantee the array shape does not give, and which on this evidence was not needed at 60 units per call. JSON removes two
   other faults that lines do have: the missing END line (7 of 126 calls) and the shifted line that loses a name (13 to 49 lines per run, 1 to 2%).
2. **Cost.** More output: LABEL output about 1.8 to 2.0 times, the whole extraction's 1.4 to 1.5 times. Input +1 to 2% (array) or +2 to 4% (object) for the schema. In dollars
   about +15% (Durham) and +9% (Ulster) with a cold cache, +28 to 38% with a warm one; the actual runs look cheaper only because their cache was warmer. Seconds: the whole
   extraction the same; one LABEL call 1.6 to 1.9 times as long, with a 45.9 s call as the slowest, and the output cap's headroom down from about 2x to 1.25x (3,201 of 4,000 tokens).
   The array and the object shape cost the same within 1 to 2%; the object's schema is about twice the array's input.
3. **Labels, keys, mentions.** Labels: within noise or 2 to 3 points below it (all-unit agreement 0.88 to 0.90 against 0.906 in Durham; 0.81 to 0.85 against 0.857 in Ulster). Keys: values as stable as
   noise; which units get a key a little less so; key names mixed. Mentions: not within noise in Ulster (mean overlap 0.21 to 0.29 against 0.49): JSON names
   more and looser, including generic words. Same-code recall is 1 to 2.5 points lower than both line runs. So the labels are close, the keys nearly, the names are not the same behaviour.
   Between the two shapes: object has more split votes in Durham (0.233) and a slightly lower Durham same-code recall; array is a little closer to lines on labels. The differences
   between the shapes are inside the line runs' own spread except those, so I would not pick one on these numbers; the object shape's one advantage is the guarantee in 4.1,
   its cost is a larger schema (+2 to 4% input) and, with a larger call, a bigger answer.
4. **Code that could be deleted if JSON were the only mode** (line counts as of this commit; each also needs its tests):

   | File and function | Lines |
   | --- | --- |
   | `extract/label.py`: `parse_labels` (119-133), `parse_keys` (144-158), `parse_mentions` (173-184), `covered` and `answered` (186-197), and the line-format part of `label_task` (68-83) | about 70 |
   | `extract/state.py`: `stated_ids`, `covered`, `parse_statements` (47-77) | 31 |
   | `extract/check.py`: `_looks_like_ids`, `split_fields`, `parse_ids_and_note`, `parse_check` (49-80, 95-110) | about 48 |
   | `extract/xref.py`: `_ref_of`, `parse` (102-162) | 61 |
   | `extract/calls.py`: `has_end`, `ends` (31-39), the END text in `_what` and `_finish`, `_short` and the retry in `_answer` (146-161), the coverage branch of `_finish` (169-174), `Cover`, `CallSpec.cover` | about 35 |
   | `read/tag.py`: the ` \| ` to ` ; ` replacement in `model_text` and its test | 3 |

   About 250 lines in all, of which the calls.py figure assumes the object shape (the array shape still wants coverage and the one re-ask, since the model can skip). Only LABEL was
   built and measured: STATE, CHECK and XREF would each need their own schema and reader (the new `label_json.py` is 176 lines, so about half of the deleted lines come back as schemas and readers), and the three of them have not been tried.
   Truncation (`partial`) handling stays, since a long JSON answer can still be cut. And the ` | ` replacement was made so that a `|` in a cell does not get copied into
   fact text; that is a fact-text effect as much as a parse effect, and it was not measured here.

   What converting would cost: every prompt changes (LABEL here, then STATE, CHECK and XREF); `tests/extract/test_prompt_bytes.py` and the golden fixtures in `tests/fixtures/golden/` are regenerated; the pipeline version
   changes (`x-3`), so every stored result is stale and each document is extracted again (about $0.07 to $0.16 per RFP at the cold line price, plus the JSON's 9 to 15%, and about 1.5 to 2 minutes); the chat
   evals and the label sets that were scored on `x-2` results have to be scored again.
5. See section 5.

## 5. What this does not show

- One run of each shape and RFP. The only noise estimate is two line runs, one of them with a warm cache; a single JSON run cannot say a difference of a few points is real.
- No human labels, keys or names. The key and name figures say how like the line runs the JSON is, not how right. The unit-label figures are provisional and flatter the extractor.
- Only the two RFPs, both of 60 units per call. Not the call transcripts or deal notes, not a larger call, not a second document in a bid (`known_keys` goes into the JSON task text and is tested, not run live).
- Not the other calls. STATE, CHECK and XREF were left on lines, so what JSON would do to the statement text, to Q facts or to cross-references is unknown, and so is whether a JSON STATE call drops units.
- The cache differed between the line runs (A cold, B warm) and the JSON runs (made after both): dollars are shown as bounds in 3.2. Time to first token on a first use of a schema was not isolated.
- Nothing downstream was run on the JSON results: no bid build, chat or chat eval.
- The provider's `strict` mode was probed with three tiny calls (limits in section 2), not exhaustively. Whether other models accept the same schemas is not known.
- Whether the object shape would drop fewer units on harder documents, or at 200 units per call, was not tried. Neither shape dropped one here, so the trial has no cases that show the difference.
- The default is not changed and nothing here argues that it should be.

Reproduce (spends tokens): `uv run fact-extractor extract "<pdf>" --deal-id durham --output json --json-shape array --store runs-live-json`. The runs are in `runs-live-json/`
(ignored by git).
