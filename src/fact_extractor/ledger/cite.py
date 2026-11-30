"""Citing a unit of a bid: `d<no>:<unit ID>` names a unit of an extracted document, as `get_fact` shows it. Its citation says
which document it is from, at which level, and who may see it."""

from __future__ import annotations

import re

from .. import playbooks
from ..bid.levels import citation_level
from ..bid.manifest import Bid
from ..bid.stored import stored_of
from ..domain.records import Rec
from ..domain.types import UnitId
from ..extract.facts import citation

TOKEN = re.compile(r"^d(\d+):(.+)$")


class BidCiter:
    """Finds the citation of a `d<no>:<unit ID>` token in the bid's stored documents; None for an unknown one."""

    def __init__(self, bid: Bid) -> None:
        self.bid = bid

    def __call__(self, token: str) -> Rec | None:
        m = TOKEN.match(token or "")
        if m is None:
            return None
        no = int(m[1])
        doc = next((d for d in self.bid.manifest().documents if d.no == no), None)
        stored = stored_of(self.bid.layout, doc) if doc is not None else None
        tagged = stored.tagged() if stored is not None else None
        unit = tagged.anchors.get(UnitId(m[2])) if tagged is not None else None
        if doc is None or tagged is None or unit is None:
            return None
        pb = playbooks.load(doc.playbook)
        return {**citation(doc.doc_id, unit), "doc_no": no, "level": citation_level(pb, {"side": unit.side}),
                "visibility": pb.visibility}
