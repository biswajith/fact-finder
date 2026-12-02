"""The steps of the unit label set that the commands share: sampling a document, reading a run's labels, the annotator's call."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path

from ..domain.records import Rec, rec_list
from ..domain.types import UnitId
from ..domain.units import Tagged
from ..playbooks import Playbook
from . import annotate as ann
from .label_file import DEFAULT_SAMPLE, DEFAULT_SEED, LabelFile, LabelFileError, SampledUnit, new_file, sample_ids
from .label_score import Prediction, predictions
from .score import Item


def sha256_of(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def sample_file(doc: Tagged, items: Sequence[Item], *, source: Path, playbook: str, n: int = DEFAULT_SAMPLE,
                seed: int = DEFAULT_SEED) -> LabelFile:
    """A label file for `n` units drawn over all units of `doc`, `reference` filled from `items`."""
    ids = sample_ids(list(doc.anchors), n=n, seed=seed, doc_id=source.stem)
    units = [SampledUnit(i, doc.anchors[UnitId(i)].page_label, doc.anchors[UnitId(i)].text) for i in ids]
    meta = {"source": source.name, "sha256": sha256_of(source), "playbook": playbook, "units_in_document": str(len(doc.anchors)),
            "sample": str(len(ids)), "seed": str(seed), "sampling": "random over all units, fixed seed, not chosen by any model"}
    return new_file(units, items, meta)


def run_rows(path: str | Path) -> list[Rec]:
    """The `labels.json` rows of a stored result: the file itself or the result's folder."""
    p = Path(path)
    p = p / "labels.json" if p.is_dir() else p
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except OSError as e:
        raise LabelFileError(f"cannot read {p}: {e}") from e
    if not isinstance(data, list) or not data or not all(isinstance(r, dict) and "label" in r for r in data):
        raise LabelFileError(f"{p} is not a result's labels.json (a list of units with their `label`)")
    return rec_list(data)


def load_predictions(path: str | Path, pb: Playbook) -> dict[str, Prediction]:
    return predictions(run_rows(path), ann.codes_of(pb))


def check_source(file: LabelFile, doc: Tagged, source: Path) -> None:
    """Refuse a document that is not the one the sample was drawn from."""
    if (want := file.meta.get("sha256")) and want != sha256_of(source):
        raise LabelFileError(f"{source.name} is not the file the labels were drawn from (its hash differs)")
    if missing := [r.unit_id for r in file.rows if UnitId(r.unit_id) not in doc.anchors]:
        raise LabelFileError(f"units not in the document: {', '.join(missing[:5])}")


async def annotate_file(file: LabelFile, annotator: ann.Annotator) -> tuple[LabelFile, int]:
    """The file with `second` filled for every row (also one that has it), and how many rows the annotator left unanswered."""
    got = await annotator.annotate([r.unit_id for r in file.rows])
    return ann.fill(file, got), len(file.rows) - len(got)
