"""The review sheet: only the rows a person has to decide.

A row needs a person when it has no `human` label yet and one of these holds:

- the second annotator has not labelled it, or said it was not sure;
- `reference` (an empty one reads as `-`) and `second` do not share a label;
- the extractor, given its runs, does not agree with what the reference and the second annotator agreed on.

The sheet is the label file's own format, filtered, so a person fills `human` (and `note`) in a spreadsheet or an editor and
`label_file.merge` puts it back. A column `why` says what made the row need a person; it is not read back. The extractor's label
is shown only on request (`show_extractor`): seeing it pulls a reviewer towards it, and the figures would then flatter it.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from .label_file import COLUMNS, LabelFile, LabelFileError, Row, flat
from .label_score import Prediction, agreed

SHEET_COLUMNS = (*COLUMNS[:3], "why", *COLUMNS[3:])


def _disagrees(p: Prediction | None, a_codes: tuple[str, ...]) -> bool:
    if p is None:
        return False
    if a_codes == ("-",):
        return bool(p.codes)
    if a_codes[0] == "=":
        return not p.codes
    return not set(a_codes) & set(p.codes)


def reasons(row: Row, runs: Sequence[Mapping[str, Prediction]]) -> list[str]:
    """Why a row needs a person (empty when it does not)."""
    if row.human.strip():
        return []
    if not row.second:
        return ["no second label"]
    if row.unsure:
        return ["annotator unsure"]
    a = agreed(row)
    if a is None:
        return ["reference and annotator differ"]
    return [f"extractor differs (run {n})" for n, preds in enumerate(runs, start=1) if _disagrees(preds.get(row.unit_id), a.cell)]


def sheet_rows(file: LabelFile, runs: Sequence[Mapping[str, Prediction]]) -> list[tuple[Row, list[str]]]:
    """The rows to decide, in document order (the file is in document order, so also by page), with their reasons."""
    return [(r, why) for r in file.rows if (why := reasons(r, runs))]


def _extractor(preds: Mapping[str, Prediction], uid: str) -> str:
    p = preds.get(uid)
    return "?" if p is None else ("/".join(p.codes) or "-")


def write_sheet(rows: Sequence[tuple[Row, list[str]]], meta: Mapping[str, str], extractor: Mapping[str, Prediction] | None) -> str:
    """The sheet as text: the metadata, the header, the rows. With `extractor`, a last column shows the extractor's label."""
    head = [*SHEET_COLUMNS, *(["extractor"] if extractor is not None else [])]
    lines = [f"# {k}: {flat(v)}" for k, v in meta.items()] + ["\t".join(head)]
    for r, why in rows:
        cells = [r.unit_id, r.page, r.text, "; ".join(why), r.reference, r.second, r.unsure, r.human, r.note]
        lines.append("\t".join(flat(c) for c in [*cells, *([_extractor(extractor, r.unit_id)] if extractor is not None else [])]))
    return "\n".join(lines) + "\n"


def read_sheet(text: str) -> LabelFile:
    """A filled sheet (with or without the `why` and `extractor` columns) as a label file: only `human` and `note` are used."""
    out = LabelFile()
    head: list[str] = []
    for line in text.splitlines():
        if not head and line.startswith("#"):
            continue
        cells = line.split("\t")
        if not head:
            head = cells
            if "unit_id" not in head or "human" not in head:
                raise LabelFileError("a sheet needs the columns unit_id and human")
            continue
        if line.strip():
            by = dict(zip(head, cells))
            out.rows.append(Row(by["unit_id"], by.get("page", ""), by.get("text", ""), human=by.get("human", "").strip(),
                                note=by.get("note", "")))
    return out
