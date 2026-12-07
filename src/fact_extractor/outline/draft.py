"""The outline as it stands during the check and repair: the parts in order, the groups, the files, the placements, and what the
check found and the tools changed.

The data keeps the shapes of the step before (a part is `{"key", "title", "kind", "proposed", "from", "criteria", ...}`, a placement
is `{"places", "status", "reason"}`). Reading is here; the findings are in `findings.py`, the tools in `edits.py`, the loop in
`repair.py`.
"""

from __future__ import annotations

import copy
import hashlib
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field

from ..domain.records import Rec, as_list, rec_list, strs, text
from ..domain.types import Json
from ..matrix.model import WHOLE
from .errors import OutlineError
from .gather import one_line
from .shaping import labels_of

REPAIR_TURNS = 6
READ_LINES = 120  # lines of a section one read_section call brings back
FINDING_LINES = 150  # items named in the findings that the repair message lists
TOOL_FIELDS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {  # tool -> (fields it needs besides tool/finding/reason, optional)
    "merge_parts": (("keep", "drop"), ()),
    "move_part": (("part", "after"), ()),
    "move_items": (("labels", "from", "to", "buyer_words"), ()),
    "add_place": (("labels", "to"), ()),
    "remove_place": (("labels", "from", "buyer_words"), ()),
    "set_returned_as": (("file_part", "parts", "name", "why", "items_to"), ()),
    "add_part": (("title", "kind", "after"), ()),
    "remove_part": (("part",), ("items_to",)),
    "ask_customer": (("question", "kind", "options"), ()),
    "no_change": ((), ()),
    "read_section": (("heading",), ()),
}
FILE_KINDS = ("form", "attachment", "table")
WORDS_TOOLS = ("move_items", "remove_place")  # buyer_words is needed, but a missing one gets its own refusal message
MIN_QUOTE = 12


class Refuse(Exception):
    """A tool call that is refused: the message says what was wrong and what to send instead."""


def norm_words(t: object) -> str:
    """Lower-case, one space between words, straight quotes and dashes, "|" as "/": both sides of a quote check go through this."""
    s = str(t).lower()
    for a, b in (("‘", "'"), ("’", "'"), ("‚", "'"), ("“", '"'), ("”", '"'), ("„", '"')):
        s = s.replace(a, b)
    for a in ("‐", "‑", "‒", "–", "—", "―", "−"):
        s = s.replace(a, "-")
    s = s.replace("|", "/")  # the lines shown to the model write a table row's cell separator as "/"
    return re.sub(r"\s+", " ", s).strip()


def not_in_documents(q: object, short: bool = False) -> str:
    """The refusal for words that are not in the buyer's documents."""
    return (f'buyer_words "{one_line(str(q))[:60]}…" is not in the buyer\'s documents: copy the words exactly from one line'
            + (f" (at least {MIN_QUOTE} characters)" if short else ""))


def cell(s: object) -> str:
    """Text for one cell of a ' | ' separated line."""
    return one_line(str(s)).replace("|", "/")


def fid(check: str, subjects: Iterable[object]) -> str:
    """The id of a finding: the check and a short hash of what it is about."""
    return f"{check}-{hashlib.sha1('|'.join(sorted(map(str, subjects))).encode()).hexdigest()[:6]}"


def swap_place(places: list[str], old: str, new: str) -> list[str]:
    """The places with `old` replaced by `new`, each once."""
    out: list[str] = []
    for p in places:
        p = new if p == old else p
        if p not in out:
            out.append(p)
    return out


@dataclass
class Draft:
    """The outline as it stands: parts in order, groups, files, placements. The edit tools (`edits.py`) are strict: a change or a refusal."""

    parts: list[Rec]
    groups: list[Rec]
    returned_as: list[Json]
    not_parts: list[Json]
    placements: dict[str, Rec]  # label -> {"places", "status", "reason"}
    attachments: list[Json]
    criteria_whole: list[str]
    items_info: dict[str, Rec]  # label -> {"heading", "text", "kind", "hint"}
    headings: list[Rec]  # the buyer's headings: {"ref", "doc_no", "title", ...}
    units_by_doc: dict[int, list[Rec]]  # doc no -> the units of that buyer document
    heading_of: dict[str, Rec] = field(init=False)  # ref -> heading
    unit_words: list[tuple[str, str]] = field(init=False)  # (doc ref, normalised text), one unit each: never joined
    evidence: Rec | None = None  # the buyer's words a tool call was verified with, for the change record
    n_added: int = 0
    n_removed: int = 0
    n_moved: int = 0
    max_key: int = field(init=False)
    plabels: set[str] = field(init=False)  # the prescribed labels: each is answered exactly once
    moved: set[str] = field(default_factory=set)  # labels the repair itself moved: never the subject of a new finding
    gone: dict[str, str] = field(default_factory=dict)  # a removed part's key -> the part key it went to
    changes: list[Rec] = field(default_factory=list)
    questions: list[Rec] = field(default_factory=list)
    refusals: list[Rec] = field(default_factory=list)
    findings: dict[str, Rec] = field(default_factory=dict)  # id -> finding
    model_ids: list[str] = field(default_factory=list)  # ids of the findings from the model checks
    named_in: dict[str, list[int]] = field(default_factory=dict)  # finding id -> the turns a call named it in
    invariants_checked: int = 0

    def __post_init__(self) -> None:
        self.parts = copy.deepcopy(self.parts)
        self.groups = copy.deepcopy(self.groups)
        self.returned_as = copy.deepcopy(self.returned_as)
        self.not_parts = copy.deepcopy(self.not_parts)
        self.placements = copy.deepcopy(self.placements)
        self.attachments = copy.deepcopy(self.attachments)
        self.criteria_whole = list(self.criteria_whole)
        self.heading_of = {text(h, "ref"): h for h in self.headings}
        self.unit_words = [(f"d{no}:{text(u, 'id')}", norm_words(text(u, "text"))) for no, us in self.units_by_doc.items() for u in us]
        self.max_key = max([int(text(p, "key")[1:]) for p in self.parts] or [0])
        self.plabels = set(self.answered())

    # ---- views
    def snapshot(self) -> Rec:
        """A copy of the outline as it is: what a report and a comparison use."""
        return copy.deepcopy({"parts": as_list(self.parts), "returned_as": self.returned_as, "not_parts": self.not_parts,
                              "groups": as_list(self.groups), "criteria_whole": as_list(self.criteria_whole),
                              "placements": {lab: e for lab, e in self.placements.items()}})

    def keys(self) -> list[str]:
        return [text(p, "key") for p in self.parts]

    def part(self, k: object) -> Rec | None:
        return next((p for p in self.parts if p.get("key") == k), None)

    def need(self, k: str) -> Rec:
        """The part with this key; a part that is not there is a fault of the caller, which checked it first."""
        p = self.part(k)
        if p is None:
            raise OutlineError(f"no part {k}")
        return p

    def name(self, k: object) -> str:
        p = self.part(k)
        return f"{k} ({p.get('title')})" if p else str(k)

    def returned_files(self) -> list[Rec]:
        return rec_list(self.returned_as)

    def group_of(self, k: str) -> Rec | None:
        return next((g for g in self.groups if k in labels_of(g.get("parts"))), None)

    def group_key_of(self, k: str) -> str | None:
        g = self.group_of(k)
        return text(g, "key") if g else None

    def places(self, lab: str) -> list[str]:
        return strs(self.placements[lab], "places")

    def find_quote(self, quote: Json) -> tuple[bool, str]:
        """Where the buyer's words are, or why not: (True, ref) | (False, reason). The quote must sit whole inside ONE unit of a buyer
        document, or inside ONE part's stored buyer's words. Nothing of ours (internal documents are never in units_by_doc)."""
        if not isinstance(quote, str) or not quote.strip():
            return False, "buyer_words is missing: copy the buyer's exact words from one line of the buyer's documents"
        n = norm_words(quote)
        if len(n) < MIN_QUOTE:
            return False, not_in_documents(quote, short=True)
        for ref, t in self.unit_words:
            if n in t:
                return True, ref
        for p in self.parts:
            if n in norm_words(text(p, "buyer_words")):
                return True, f"the buyer's words for part {text(p, 'key')}"
        return False, not_in_documents(quote)

    def group_keys(self) -> list[str]:
        return [text(g, "key") for g in self.groups]

    def targets(self) -> list[str]:
        return self.keys() + self.group_keys() + [WHOLE]

    def at(self, k: str) -> list[str]:
        """Labels placed at part (or group) k, in label order."""
        return [lab for lab, e in self.placements.items() if k in strs(e, "places")]

    def returned_names(self, k: str) -> list[str]:
        return [text(q, "name") for q in self.returned_files() if k in labels_of(q.get("parts")) and text(q, "name")]

    def where_text(self, lab: str) -> str:
        e = self.placements.get(lab)
        if not e:
            return "not placed"
        places = strs(e, "places")
        if not places:
            return text(e, "status") or "no place"
        return "; ".join(self.place_text(p) for p in places)

    def place_text(self, p: str) -> str:
        """One place in words: the whole response, a group with its title, a part with its title."""
        if p == WHOLE:
            return "the whole response"
        g = next((g for g in self.groups if g.get("key") == p), None)
        if g:
            return f"group {p} {g.get('title') or ''}".strip()
        part = self.part(p)
        return f"{p} {part.get('title')}" if part else p

    def seq_of(self, k: str) -> list[Rec]:
        """The parts, in order, that are in the same class as k: its group, or the ungrouped parts."""
        g = self.group_key_of(k)
        return [p for p in self.parts if self.group_key_of(text(p, "key")) == g]

    def option_label(self, k: str) -> str:
        """The label of one button of a question card: the part's title, what it is returned as, and whether it is proposed."""
        p = self.need(k)
        names = self.returned_names(k)
        return text(p, "title") + (f" (returned as {'; '.join(names)})" if names else "") + (" (proposed)" if p.get("proposed") else "")

    # ---- invariants
    def answered(self) -> Counter[str]:
        """How many times each prescribed label is answered: by a part, as a returned file, or as not a part."""
        c: Counter[str] = Counter()
        for p in self.parts:
            for x in labels_of(p.get("from")):
                c[x] += 1
        for q in [*self.returned_files(), *rec_list(self.not_parts)]:
            if text(q, "label"):
                c[text(q, "label")] += 1
        return c

    def check_invariants(self) -> None:
        """The outline stays whole after every change; a break here is a bug in a tool and stops the run (OutlineError)."""
        self.invariants_checked += 1
        keys = self.keys()
        if len(set(keys)) != len(keys):
            raise OutlineError(f"a part key repeats: {keys}")
        ok = set(keys) | set(self.group_keys()) | {WHOLE}
        for lab, e in self.placements.items():
            for p in strs(e, "places"):
                if p not in ok:
                    raise OutlineError(f"{lab} is placed at {p}, which is not a part, group or whole")
        c = self.answered()
        for x in self.plabels:
            if c[x] != 1:
                raise OutlineError(f"{x} is answered {c[x]} times, not once")
        if not set(c) <= self.plabels:
            raise OutlineError(f"labels answered that were never given: {set(c) - self.plabels}")
        for g in self.groups:
            for k in labels_of(g.get("parts")):
                if k not in keys:
                    raise OutlineError(f"group {g.get('key')} names {k}, which is not a part")

