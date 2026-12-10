# Compliance matrix reference sets

What a bid manager would put in the compliance matrix of one RFP, written by a person from the documents themselves,
not from our facts. A requirement that never became a fact is still here, so recall counts it. Design:
`docs/compliance-matrix-proposal.md` (Measurement).

One JSON file per RFP. `caldera.json` is the first. Each is drafted by Claude and checked by the user: `status` says
which. `build_caldera.py` builds it from the stored units of the bid (not in git) and checks every unit it cites;
`render.py` writes the readable page (`caldera.md`) from the JSON.

Score a bid's stored matrix against a set, with no model call: `OPENAI_API_KEY= uv run fact-extractor eval matrix <bid> evals/matrix/<rfp>.json [--store DIR]`.

The matrix is the **buyer-facing** one (decided 2026-12-01): what the proposal must answer and where.

## What is in a file

- `documents`: a short key for each buyer document (`rfp`, `workbook`) and its `doc_id` in the bid.
- `outline`: the proposal's parts as the buyer prescribes them. Each part has an `id` (`V1.S2`), the buyer's
  `label` and `title`, its `limit` in the buyer's words, the `criteria` that score it, and the `cite` that names it.
  `combined` holds the limits over several parts.
- `blocks`: the parts of each buyer document, in order. Each has the buyer's `label`, the `start` unit, a `kind`, the
  `target` where it is answered, and the unit that says so (`target_cite`), or none when the target is a judgement.
- `requirements`: the rows. Each has an `id`, its `block`, a short `text` in the buyer's words, its `cites`, a `priority`,
  and its `targets`: each `{"to": ..., "from": ...}`, the place and where that place comes from.
- `outside`: binding sentences that no part of the proposal answers (delivery, actions before the due date, conduct
  rules). The matrix is buyer-facing, so they are not rows; each keeps its ID and says `why`. A matrix row for one of
  them is a wrong row, not a found one.
- `decisions`: the judgement calls the user settled.
- `conflicts`: places where the documents disagree, which the matrix must not hide.
- `notes`: what the reference found about the design.

A citation is `{"at": "rfp:p7.5", "quote": "..."}`. The quote is the start of the unit's text, verbatim, so the citation
can be found again when unit IDs change.

## Kinds of block

| Kind | Rows by default |
| --- | --- |
| instructions | Yes. They also define the outline |
| scope | Yes |
| evaluation | No. Criteria and points go on the outline parts |
| buyer form | One row per form row with an ID (M-1, R-07) |
| return form | One row per form; the fill-in fields are not rows |
| contract | One "acknowledge, or list exceptions" row; terms the bidder must accept one by one are rows |
| rules | Procurement rules (contact, conduct, the buyer's rights). Rows only for what binds the bidder |
| schedule | Only dates that ask the bidder to act or commit |
| background | No, but a sentence that binds the bidder is still a row (`row in background`) |

## Targets

| Target | Meaning |
| --- | --- |
| an outline `id` (`V1.S3`) | Answered in that part. Several are allowed |
| `whole:V1` | Applies to every part of Volume 1 |
| `whole` | Applies to the whole submission |

Rows under `outside` have one of these instead, and are not in the matrix:

| Place | Meaning |
| --- | --- |
| `submission` | Met by how the proposal is delivered: files, names, portal, due time |
| `before-submission` | An action before the due date: intent to bid, questions |
| `acknowledge` | Nothing to write; the team must know and accept it |

`from` is `rfp:<unit>` or `workbook:<unit>` when the documents say where (the cited unit), `block` when it is the
block's target, and `judgement` when a bid manager would decide it.

## What counts as one requirement

- One row per sentence that binds the bidder, and one per enumerated item ("(a) …", "(b) …") under a lead-in.
- A form row with an ID is one row.
- The same requirement stated in two places is one row with both citations (M-1 in 4.2 and in Attachment A).
- A sentence that only restates rows already listed (4.4's list of reasons to disqualify) is not a row.
- Not rows: background, page limits (they are on the outline), scoring scales, and the fill-in fields of a form.

`priority` is `mandatory` (must, shall, an imperative such as "Submit" or "Confirm", will not evaluate, will not
advance), `desirable` (should, may), or `""` (no such wording). A
buyer form's own priority goes in `form_priority` (Mandatory, High, Medium).
