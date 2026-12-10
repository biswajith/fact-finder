"""The outline as it stands during the check and repair: the parts in order, the groups, the files, the placements, and what the
check found and the tools changed.

The data keeps the shapes of the step before (a part is `{"key", "title", "kind", "proposed", "from", "purpose", ...}`, a placement
is `{"places", "main", "status", "reason"}`). A requirement or pass/fail condition with a place has one main place, where it is
answered in full, and its other places only mention it; an evaluation statement (a C item) has no main place. Reading is here; the findings are in `findings.py`, the tools in `edits.py`, the loop in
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
from .shaping import FormRows, form_rows, labels_of

REPAIR_TURNS = 6
READ_LINES = 120  # lines of a section one read_section call brings back
FINDING_LINES = 150  # items named in the findings that the repair message lists
TOOL_FIELDS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {  # tool -> (fields it needs besides tool/finding/reason, optional)
    "merge_parts": (("keep", "drop"), ()),
    "move_part": (("part", "after"), ()),
    "move_items": (("labels", "from", "to", "buyer_words"), ()),
    "add_place": (("labels", "to"), ("main", "buyer_words")),
    "remove_place": (("labels", "from", "buyer_words"), ()),
    "set_returned_as": (("file_part", "parts", "name", "why", "items_to"), ()),
    "add_part": (("title", "kind", "after"), ()),
    "remove_part": (("part",), ("items_to",)),
    "rename_part": (("part", "title"), ()),
    "ask_customer": (("question", "found", "buyer_words", "why_open", "options"), ()),
    "set_guidance": (("part",), ()),
    "done": ((), ()),
    "no_change": ((), ()),
    "read_section": (("heading",), ()),
}
EDIT_TOOLS = ("merge_parts", "move_part", "move_items", "add_place", "remove_place", "set_returned_as", "add_part", "remove_part", "rename_part")
ACTS_ON = ("keep", "drop", "part", "after", "file_part", "parts", "items_to", "from", "to", "labels")  # the fields that name a part or item
WORDS_TOOLS = ("move_items", "remove_place")  # buyer_words is needed, but a missing one gets its own refusal message
MIN_QUOTE = 12
QUOTE_MARKS = ('"', "'")  # every quotation mark is one of these after norm_words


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
    return (f'buyer_words "{one_line(str(q))[:60]}…" is not in the buyer\'s documents: copy the words exactly from one line of a '
            "buyer document, one heading, or the buyer's words shown for one part" + (f" (at least {MIN_QUOTE} characters)" if short else ""))


def marked(q: object) -> str:
    """The refusal for words sent with quotation marks around them that are the buyer's words without the marks."""
    return f'buyer_words "{one_line(str(q))[:60]}…" has quotation marks around it: send the words alone, without quotation marks around them'


def unwrapped(n: str) -> str:
    """Normalised words without the quotation marks around them ("" when there are none)."""
    return n[1:-1].strip() if len(n) > 2 and n[0] == n[-1] and n[0] in QUOTE_MARKS else ""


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
    placements: dict[str, Rec]  # label -> {"places", "main", "status", "reason"}; an R twin is not here (its G twin is)
    attachments: list[Json]
    items_info: dict[str, Rec]  # label -> {"heading", "text", "kind", "hint"}
    headings: list[Rec]  # the buyer's headings: {"ref", "doc_no", "title", ...}
    units_by_doc: dict[int, list[Rec]]  # doc no -> the units of that buyer document
    tables: list[Rec] = field(default_factory=list)  # the buyer's tables as gathered: {"ref", "all_rows", ...}; the rows of a part's form
    heading_of: dict[str, Rec] = field(init=False)  # ref -> heading
    unit_words: list[tuple[str, str]] = field(init=False)  # (doc ref, normalised text), one unit each: never joined
    heading_words: list[tuple[str, str]] = field(init=False)  # (H ref, normalised title)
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
    instructions: list[Rec] = field(default_factory=list)  # the customer's instructions kept with the outline (`instructions.py`)

    def __post_init__(self) -> None:
        self.parts = copy.deepcopy(self.parts)
        self.groups = copy.deepcopy(self.groups)
        self.returned_as = copy.deepcopy(self.returned_as)
        self.not_parts = copy.deepcopy(self.not_parts)
        self.placements = copy.deepcopy(self.placements)
        self.attachments = copy.deepcopy(self.attachments)
        self.instructions = copy.deepcopy(self.instructions)
        self.heading_of = {text(h, "ref"): h for h in self.headings}
        self.unit_words = [(f"d{no}:{text(u, 'id')}", norm_words(text(u, "text"))) for no, us in self.units_by_doc.items() for u in us]
        self.heading_words = [(text(h, "ref"), norm_words(text(h, "title"))) for h in self.headings]
        self.max_key = max([int(text(p, "key")[1:]) for p in self.parts] or [0])
        self.plabels = set(self.answered())

    # ---- views
    def snapshot(self) -> Rec:
        """A copy of the outline as it is: what a report and a comparison use."""
        return copy.deepcopy({"parts": as_list(self.parts), "returned_as": self.returned_as, "not_parts": self.not_parts,
                              "groups": as_list(self.groups), "placements": {lab: e for lab, e in self.placements.items()}})

    def trial(self) -> Draft:
        """A copy for trying a change: what a tool changes is copied, what no tool changes (the items, headings and documents) is shared."""
        d = copy.copy(self)
        for name in ("parts", "groups", "returned_as", "not_parts", "placements", "findings", "questions", "moved", "gone", "changes",
                     "refusals", "named_in", "model_ids"):
            setattr(d, name, copy.deepcopy(getattr(self, name)))
        return d

    def keys(self) -> list[str]:
        return [text(p, "key") for p in self.parts]

    def is_customer(self, fid: object) -> bool:
        """Whether the finding carries the customer's words: an instruction (check I) or a question answered in words."""
        f = self.findings.get(fid) if isinstance(fid, str) else None
        return f is not None and f.get("customer") is True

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

    def buyer_name(self, p: Rec) -> str:
        """A part's title in the buyer's words: the title the buyer's part had before the writer renamed it, else its title."""
        return text(p, "buyer_title") or text(p, "title")

    def returned_files(self) -> list[Rec]:
        return rec_list(self.returned_as)

    def group_of(self, k: str) -> Rec | None:
        return next((g for g in self.groups if k in labels_of(g.get("parts"))), None)

    def group_key_of(self, k: str) -> str | None:
        g = self.group_of(k)
        return text(g, "key") if g else None

    def places(self, lab: str) -> list[str]:
        return strs(self.placements[lab], "places")

    def main(self, lab: str) -> str:
        """The main place of an item: where it is answered in full; "" for an evaluation statement or an item with no place."""
        return text(self.placements[lab], "main")

    def is_criterion(self, lab: str) -> bool:
        return text(self.items_info.get(lab, {}), "kind") == "criterion"

    def find_quote(self, quote: Json) -> tuple[bool, str]:
        """Where the buyer's words are, or why not: (True, ref) | (False, reason). The quote must sit whole inside ONE of the texts the
        steps show as the buyer's words: a unit of a buyer document (ref d<no>:<unit id>), a heading (its H ref), or one part's buyer's
        words (the part key), which code joins from the buyer's lines for the prescribed items the part answers. Matching is
        `norm_words` on both sides, nothing looser. Words sent with quotation marks around them are refused with a message of their own
        when they are found without the marks. Nothing of ours (internal documents are never in units_by_doc)."""
        if not isinstance(quote, str) or not quote.strip():
            return False, "buyer_words is missing: copy the buyer's exact words from one line of the buyer's documents"
        n = norm_words(quote)
        if len(n) < MIN_QUOTE:
            return False, not_in_documents(quote, short=True)
        ref = self.quoted_in(n)
        if ref:
            return True, ref
        inner = unwrapped(n)
        if len(inner) >= MIN_QUOTE and self.quoted_in(inner):
            return False, marked(quote)
        return False, not_in_documents(quote)

    def quoted_in(self, n: str) -> str:
        """The ref of the first text shown as the buyer's words that holds the normalised words n whole; "" when none does."""
        for ref, t in [*self.unit_words, *self.heading_words]:
            if n in t:
                return ref
        return next((text(p, "key") for p in self.parts if n in norm_words(text(p, "buyer_words"))), "")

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
        """Where an item sits in words: "main S3 Title; also S5 Title, S9 Title", every place for an evaluation statement, else the status."""
        e = self.placements.get(lab)
        if not e:
            return "not placed"
        places, m = strs(e, "places"), text(e, "main")
        if not places:
            return text(e, "status") or "no place"
        if not m:
            return "; ".join(self.place_text(p) for p in places)
        also = [self.place_text(p) for p in places if p != m]
        return f"main {self.place_text(m)}" + (f"; also {', '.join(also)}" if also else "")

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

    def rows(self) -> dict[str, FormRows]:
        """part key -> the rows of the buyer's tables it is sent back as."""
        return form_rows(part_tables(self.attachments, self.gone, self.keys()), self.tables)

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
        self.check_mains()

    def check_mains(self) -> None:
        """Every requirement and pass/fail condition with a place has its main place among them; an evaluation statement has none."""
        for lab, e in self.placements.items():
            places, m = strs(e, "places"), text(e, "main")
            if self.is_criterion(lab):
                if m:
                    raise OutlineError(f"{lab} is an evaluation statement with a main place")
            elif places and m not in places:
                raise OutlineError(f"{lab} has the main place {m!r}, which is not one of its places {places}")


def part_tables(attachments: list[Json], gone: dict[str, str], keys: list[str]) -> dict[str, list[str]]:
    """part key -> the T refs of the buyer's tables it is sent back as: each "send back" attachment entry that is a table (its ref
    is T<n>) goes to its part, followed through the parts that were merged or removed into another."""
    out: dict[str, list[str]] = {}
    for a in rec_list(attachments):
        ref, k = text(a, "ref"), text(a, "part")
        if a.get("decision") != "send back" or not re.fullmatch(r"T\d+", ref) or not k:
            continue
        seen: set[str] = set()
        while k not in keys and k in gone and k not in seen:
            seen.add(k)
            k = gone[k]
        if k in keys and ref not in out.setdefault(k, []):
            out[k].append(ref)
    return out

