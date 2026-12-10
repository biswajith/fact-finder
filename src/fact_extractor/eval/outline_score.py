"""Score a stored response outline against an answer key (`evals/outline/<bid>.yaml`). Offline: nothing here asks a model.

It reads the record the app stores for an outline (`chat/outlines/<id>.json`): the items from `items`, the buyer's parts the reading
found from `prescribed.found`, the draft before and after the repair from `repair.before` and `repair.after`, the questions from
`questions`. Two drafts are scored: `draft-before` (what the build made) and `draft-after` (what the repair made of it).

Both versions of a record are read. Version 2 (`"version": 2`): each placement has a main place, where the item is answered in
full, and an item is right when its main place is one of the key's homes (the other places are mentions, counted apart); a
requirement that is also a pass/fail condition is placed once, as the condition (`same_as`) and scored with the condition's
placement; a question's options are keyed "1".."4" and the parts a question is about are read from each option's change.
Version 1 (no `version`): an item is right when any of its places is a home, and an option's key is the part it names.
An item with no known heading (the record writes "") is read as "not known", the words the keys use.

Each measure is one method of `_Scoring`: parts found, files and not-parts, extra parts, order, placement, "both".
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from ..bid.manifest import Bid
from ..domain.records import Rec, flag, items, recs, strs, sub, text
from ..domain.types import Json
from ..outline.stored import latest_outline
from ..store import Layout

CHANGE_FIELDS = ("keep", "drop", "part", "file_part", "to", "from", "items_to")  # the fields of an option's change that name a part
FIXED_HOMES = {"whole", "left-out", "sending"}
DRAFTS = ("draft-before", "draft-after")


class KeyFileError(ValueError):
    """The answer key cannot be used with this record; the message starts with "KEY ERROR"."""


class RecordError(ValueError):
    """The record cannot be scored: it is not an outline, or it was made before the record kept what scoring reads."""


def _die(message: str) -> KeyFileError:
    return KeyFileError("KEY ERROR: " + message)


# ---------------------------------------------------------------- the key
def load_key(path: Path) -> Rec:
    """The answer key of a YAML file. Raises FileNotFoundError, or KeyFileError when it is not a key at all."""
    import yaml

    try:
        data: Json = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise _die(f"{path} is not YAML: {e}") from None
    if not isinstance(data, dict) or not isinstance(data.get("parts"), list) or not isinstance(data.get("sections"), list):
        raise _die(f"{path} has no `parts` and `sections` lists")
    return data


def _used_labels(key: Rec) -> Counter[str]:
    used: Counter[str] = Counter()
    for group in ("parts", "files", "not_parts"):
        for entry in recs(key, group):
            used.update(strs(entry, "source"))
    return used


def _check_labels(key: Rec, n_parts: int) -> None:
    labels = [f"P{i}" for i in range(1, n_parts + 1)]
    used = _used_labels(key)
    for lab in labels:
        if used[lab] == 0:
            raise _die(f"P label {lab} of the run is not in the key")
    for lab, n in used.items():
        if n > 1:
            raise _die(f"P label {lab} is used {n} times in the key")
        if lab not in labels:
            raise _die(f"P label {lab} is not among the prescribed parts of the run")


def _check_parts(key: Rec) -> list[str]:
    ids = [text(p, "id") for p in recs(key, "parts")]
    if len(set(ids)) != len(ids):
        raise _die("duplicate part id")
    fids = [text(f, "id") for f in recs(key, "files")]
    for p in recs(key, "parts"):
        if text(p, "returned_as") and text(p, "returned_as") not in fids:
            raise _die(f"part {text(p, 'id')} returned_as unknown file {text(p, 'returned_as')}")
        if not strs(p, "cite"):
            raise _die(f"part {text(p, 'id')} has no cite")
    for f in recs(key, "files"):
        if not strs(f, "cite"):
            raise _die(f"file {text(f, 'id')} has no cite")
    for n in recs(key, "not_parts"):
        if not strs(n, "cite"):
            raise _die(f"not_part {strs(n, 'source')} has no cite")
    return ids


def _check_sections(key: Rec, ids: list[str]) -> None:
    topics = [text(t, "topic") for t in recs(key, "proposed_ok")]
    valid = set(ids) | FIXED_HOMES | {"proposed:" + t for t in topics}
    for r in recs(key, "sections"):
        heading = text(r, "heading")
        for h in strs(r, "home"):
            if h not in valid:
                raise _die(f"home {h!r} of rule {heading!r} is not a part id / whole / left-out / sending / proposed:<topic>")
        if r.get("open"):
            for q in strs(r, "question_about"):
                if q not in ids:
                    raise _die(f"question_about {q!r} is not a part id")
        elif not strs(r, "home"):
            raise _die(f"rule {heading!r} has no home and is not open")
        elif not strs(r, "cite"):
            raise _die(f"rule {heading!r} has no cite")


def check_key(key: Rec, n_parts: int) -> None:
    """Raise KeyFileError unless the key accounts for each of the run's prescribed parts exactly once and every rule is well formed."""
    _check_labels(key, n_parts)
    ids = _check_parts(key)
    _check_sections(key, ids)
    for b in recs(key, "both"):
        for h in strs(b, "parts"):
            if h not in ids:
                raise _die(f"both rule names unknown part {h}")


# ---------------------------------------------------------------- the record
@dataclass(frozen=True)
class Loaded:
    """What scoring reads of a record: its items, the number of prescribed parts, and the drafts by name."""

    items: list[Rec]
    n_parts: int
    drafts: dict[str, Rec]


def load_record_file(path: Path) -> Rec:
    """A stored outline record of a JSON file. Raises FileNotFoundError, or RecordError when it is not a record."""
    try:
        raw: Json = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        raise RecordError(f"{path} is not JSON: {e}") from None
    if not isinstance(raw, dict):
        raise RecordError(f"{path} is not an outline record")
    return raw


def stored_record(store: Path, bid_id: str) -> Rec:
    """The bid's latest stored outline. Raises FileNotFoundError for a bid that is not there, RecordError for one with no outline."""
    bid = Bid(Layout(store), bid_id)
    bid.manifest()
    record = latest_outline(bid.paths)
    if record is None:
        raise RecordError(f"bid {bid_id!r} has no stored outline")
    return record


def loaded_of(record: Rec) -> Loaded:
    """The items, the number of prescribed parts and the two drafts of a record the app stored."""
    repair = sub(record, "repair")
    found = sub(record, "prescribed").get("found")
    if found is None or "before" not in repair or "after" not in repair:
        raise RecordError("the record has no prescribed.found / repair.before / repair.after: it was made before the record kept them")
    drafts = {DRAFTS[0]: sub(repair, "before"), DRAFTS[1]: {**sub(repair, "after"), "questions": items(record, "questions")}}
    rows = [{**it, "heading": text(it, "heading") or "not known"} for it in recs(record, "items")]
    return Loaded(rows, len(items(sub(record, "prescribed"), "found")), drafts)


# ---------------------------------------------------------------- the rules
def _rule_label(r: Rec) -> str:
    return text(r, "heading") + (f" ~/{text(r, 'match')}/" if text(r, "match") else "")


def _is_scored_kind(it: Rec) -> bool:
    return text(it, "label")[:1] in ("R", "G")


def find_rule(key: Rec, it: Rec) -> Rec | None:
    """The key's rule for an item: the first `match` rule that fits its heading and text, else the plain rule with the longest
    heading that starts the item's heading."""
    heading, body = text(it, "heading"), text(it, "text")
    rules = recs(key, "sections")
    for r in rules:
        h = text(r, "heading")
        if text(r, "match") and (h == "" or heading.startswith(h)) and re.search(text(r, "match"), body, re.I):
            return r
    plain = [r for r in rules if not text(r, "match") and text(r, "heading") and heading.startswith(text(r, "heading"))]
    return max(plain, key=lambda r: len(text(r, "heading")), default=None)


def not_in_key(key: Rec, rows: list[Rec]) -> list[str]:
    """The requirements and pass/fail conditions under a heading no plain section rule covers: the key was written before the bid
    gave them. They are listed and not scored, so a record made after the key can still be scored."""
    plain = [text(r, "heading") for r in recs(key, "sections") if not text(r, "match")]
    return [f"{text(it, 'label')} (heading {text(it, 'heading')!r})" for it in rows
            if _is_scored_kind(it) and not any(h and text(it, "heading").startswith(h) for h in plain)]


def asked_keys(questions: Iterable[Json]) -> set[str]:
    """The parts the questions are about: a version-2 option's change names them (CHANGE_FIELDS and the items of its "parts"); an
    option with no change names none; an old (version-1) option is keyed by the part it names."""
    out: set[str] = set()
    for q in questions:
        for o in items(q, "options") if isinstance(q, dict) else []:
            if not isinstance(o, dict):
                if isinstance(o, str):
                    out.add(o)
            elif "change" not in o:
                out.add(text(o, "key"))
            elif isinstance(o["change"], dict):
                change = o["change"]
                out.update(text(change, f) for f in CHANGE_FIELDS if text(change, f))
                out.update(strs(change, "parts"))
    return out


def criterion_where(pl: Rec | None) -> str:
    """Where an evaluation statement went: "in parts", "whole", "group", its status ("not a criterion"; "not criteria" in a version-1
    record) or "not placed"."""
    if not pl:
        return "not placed"
    places = strs(pl, "places")
    if not places:
        return text(pl, "status") or "no status"
    return "whole" if places == ["whole"] else "group" if all(x.startswith("V") for x in places) else "in parts"


# ---------------------------------------------------------------- the result
@dataclass
class PartsScore:
    ok: int
    of: int
    miss: list[str]
    merged: list[str]


@dataclass
class FilesScore:
    ok: int
    of: int
    still_a_part: list[str]
    not_marked: list[str]
    marked_for_wrong_parts: list[str]
    not_part_missed: list[str]


@dataclass
class ExtraScore:
    listed: list[str]
    proposed_ok: list[str]
    proposed_no_topic: list[str]


@dataclass
class OrderScore:
    pairs_ok: int
    pairs: int
    bad_pairs: list[str]
    proposed_before_last_buyer_part: list[str]

    @property
    def ok(self) -> bool:
        return not self.bad_pairs and not self.proposed_before_last_buyer_part


@dataclass
class RuleRow:
    items: int = 0
    right: int = 0
    where: Counter[str] = field(default_factory=Counter)


@dataclass
class OpenRow:
    rule: str
    items: int
    where: dict[str, int]
    asked: bool


@dataclass
class PlacementScore:
    right: int = 0
    wrong: int = 0
    no_response: int = 0
    unplaced: int = 0
    mentioned: int = 0
    criteria: dict[str, int] = field(default_factory=dict)
    table: dict[str, RuleRow] = field(default_factory=dict)
    open: list[OpenRow] = field(default_factory=list)

    @property
    def scored(self) -> int:
        return self.right + self.wrong


@dataclass
class BothScore:
    ok: int
    of: int
    miss: list[str]


@dataclass
class Result:
    """The six measures of one draft."""

    parts: PartsScore
    files: FilesScore
    extra: ExtraScore
    order: OrderScore
    placement: PlacementScore
    both: BothScore

    @property
    def summary(self) -> str:
        pl = self.placement
        pct = 100 * pl.right // pl.scored if pl.scored else 0
        asked = sum(1 for o in pl.open if o.asked)
        return (f"parts {self.parts.ok}/{self.parts.of} · files {self.files.ok}/{self.files.of} · extra {len(self.extra.listed)} · "
                f"order {'ok' if self.order.ok else 'not'} · placement {pl.right}/{pl.scored} ({pct}%) · "
                f"open rules asked {asked}/{len(pl.open)} · both {self.both.ok}/{self.both.of}")


# ---------------------------------------------------------------- the measures
def _placement(placements: Rec, label: str) -> Rec | None:
    got = placements.get(label)
    return got if isinstance(got, dict) and got else None


def _from(p: Rec) -> set[str]:
    return set(strs(p, "from"))


class _Scoring:
    """One draft against the key. The methods run in the order of `score`: `parts` fills `found` and `part_ids`, `extra` completes
    `part_ids`, and the later measures read them."""

    def __init__(self, key: Rec, rows: list[Rec], draft: Rec) -> None:
        self.key, self.rows, self.draft = key, rows, draft
        self.kparts, self.dparts = recs(key, "parts"), recs(draft, "parts")
        self.placements = sub(draft, "placements")
        self.by_key = {text(p, "key") for p in self.dparts}
        self.groups = {text(g, "key") for g in recs(draft, "groups")}
        self.found: dict[str, Rec] = {}  # key part id -> the draft part that holds it
        self.part_ids: dict[str, str] = {}  # draft part key -> key part id, "proposed:<topic>" or "extra:<key>"
        self.open_rows: dict[str, RuleRow] = {}  # what `placement` collects for the open rules, by rule label
        self.open_rules: dict[str, Rec] = {}
        self.rule_of = {text(it, "label"): find_rule(key, it) for it in rows if _is_scored_kind(it)}
        self.placed_at: dict[str, list[Rec]] = {}
        for it in rows:
            pl = self.placement_of(it)
            if _is_scored_kind(it) and pl:
                for where in strs(pl, "places"):
                    self.placed_at.setdefault(where, []).append(it)

    def placement_of(self, it: Rec) -> Rec | None:
        """Where an item went. A requirement that is also a pass/fail condition is placed once, as the condition (version 2): it takes
        the condition's placement."""
        return _placement(self.placements, text(it, "label")) or _placement(self.placements, text(it, "same_as"))

    # 1. parts found
    def parts(self) -> PartsScore:
        miss: list[str] = []
        merged: list[str] = []
        for kp in self.kparts:
            src = set(strs(kp, "source"))
            cand = [p for p in self.dparts if src <= _from(p)]
            if len(cand) != 1:
                miss.append(f"{text(kp, 'id')} ({self._why_missed(src, cand)})")
                continue
            self.found[text(kp, "id")] = cand[0]
            others = [text(o, "id") for o in self.kparts if o is not kp and set(strs(o, "source")) <= _from(cand[0])]
            if others:
                merged.append(f"{text(kp, 'id')} merged with {','.join(others)}")
        self._map_parts()
        return PartsScore(len(self.found), len(self.kparts), miss, merged)

    def _why_missed(self, src: set[str], cand: list[Rec]) -> str:
        if cand:
            return f"{len(cand)} draft parts hold it"
        part = [text(p, "key") for p in self.dparts if src & _from(p)]
        return f"labels split or only partly held by {','.join(part)}" if part else "no draft part"

    def _map_parts(self) -> None:
        for kid, p in self.found.items():
            self.part_ids[text(p, "key")] = kid
        for p in self.dparts:
            if text(p, "key") in self.part_ids:
                continue
            for kp in self.kparts:
                if _from(p) & set(strs(kp, "source")):
                    self.part_ids[text(p, "key")] = text(kp, "id")
                    break

    # 2. files and not-parts
    def files(self) -> FilesScore:
        files = recs(self.key, "files")
        returned = recs(self.draft, "returned_as")
        still: list[str] = []
        unmarked: list[str] = []
        wrong: list[str] = []
        for f in files:
            fid, fs = text(f, "id"), set(strs(f, "source"))
            if any(fs & _from(p) for p in self.dparts):
                still.append(fid)
            marked = [x for x in returned if text(x, "label") in fs]
            if not marked:
                unmarked.append(fid)
                continue
            want = {text(kp, "id") for kp in self.kparts if text(kp, "returned_as") == fid}
            got = {self.part_ids.get(k, "?" + k) for k in strs(marked[0], "parts")}
            if got != want:
                wrong.append(f"{fid}: got {sorted(got)} want {sorted(want)}")
        bad = set(still) | set(unmarked) | {w.split(":")[0] for w in wrong}
        nps = recs(self.key, "not_parts")
        seen = {text(x, "label") for x in recs(self.draft, "not_parts")}
        missed = [",".join(strs(n, "source")) for n in nps if not set(strs(n, "source")) <= seen]
        return FilesScore(len(files) - len(bad) + len(nps) - len(missed), len(files) + len(nps), still, unmarked, wrong, missed)

    # 3. extra parts
    def _topic_of(self, part: Rec) -> str | None:
        placed = self.placed_at.get(text(part, "key"), [])
        count: Counter[str] = Counter()
        for it in placed:
            count.update(self._topics_of(it))
        if count:
            topic, n = count.most_common(1)[0]
            if n * 2 >= len(placed):
                return topic
        return None

    def _topics_of(self, it: Rec) -> set[str]:
        seen: set[str] = set()
        rule = self.rule_of.get(text(it, "label"))
        seen.update(h[9:] for h in strs(rule or {}, "home") if h.startswith("proposed:"))
        for t in recs(self.key, "proposed_ok"):
            if any(text(it, "heading").startswith(h) for h in strs(t, "headings")):
                seen.add(text(t, "topic"))
        return seen

    def extra(self) -> ExtraScore:
        listed: list[str] = []
        accepted: list[str] = []
        refused: list[str] = []
        for p in self.dparts:
            k = text(p, "key")
            if k in self.part_ids:
                continue
            if not (flag(p, "proposed") or not strs(p, "from")):
                listed.append(f"{k} {text(p, 'title')}")
                self.part_ids[k] = "extra:" + k
            elif (topic := self._topic_of(p)) is not None:
                accepted.append(f"{k} {text(p, 'title')} -> {topic}")
                self.part_ids[k] = "proposed:" + topic
            else:
                refused.append(self._no_topic(p))
                self.part_ids[k] = "proposed:?"
        return ExtraScore(listed, accepted, refused)

    def _no_topic(self, p: Rec) -> str:
        placed = self.placed_at.get(text(p, "key"), [])
        top = Counter(text(it, "heading") for it in placed).most_common(3)
        return f'{text(p, "key")} "{text(p, "title")}" ({len(placed)} items; top headings: {"; ".join(f"{h} x{n}" for h, n in top)})'

    # 4. order
    def order(self) -> OrderScore:
        pos = {text(p, "key"): i for i, p in enumerate(self.dparts)}
        idx = {kid: pos[text(p, "key")] for kid, p in self.found.items()}
        pairs_ok = 0
        bad: list[str] = []
        for a, b in zip(self.kparts, self.kparts[1:]):
            ia, ib = idx.get(text(a, "id")), idx.get(text(b, "id"))
            if ia is not None and ib is not None and ia < ib:
                pairs_ok += 1
            else:
                bad.append(f"{text(a, 'id')} -> {text(b, 'id')}")
        last = max(idx.values()) if idx else -1
        late = [text(p, "title") for i, p in enumerate(self.dparts) if flag(p, "proposed") and i < last]
        return OrderScore(pairs_ok, len(self.kparts) - 1, bad, late)

    # 5. placement
    def _mapped(self, x: str) -> str:
        if x == "whole":
            return "whole"
        if x in self.by_key:
            return self.part_ids.get(x, x)
        return "group:" + x if x in self.groups else x

    def _main_places(self, pl: Rec, rule: Rec) -> list[str]:
        """The places an item counts at: its main place (version 2) or every place (version 1), plus its status's own place."""
        main, places, status = text(pl, "main"), strs(pl, "places"), text(pl, "status")
        mapped = [self._mapped(main)] if main else [self._mapped(x) for x in places]
        if status == "left out":
            mapped.append("left-out")
        if status == "sending":  # packaging and sending; a key written before this status expects "left-out", which still counts
            mapped.append("sending")
            if "left-out" in strs(rule, "home"):
                mapped.append("left-out")
        return mapped

    def placement(self, questions: list[Json]) -> PlacementScore:
        out = PlacementScore()
        self.open_rows, self.open_rules = {}, {}
        for it in self.rows:
            rule = self.rule_of.get(text(it, "label"))
            if not _is_scored_kind(it) or not text(it, "heading") or rule is None:
                continue
            pl = self.placement_of(it)
            if pl is None:
                out.unplaced += 1
            elif text(pl, "status") == "no response":
                out.no_response += 1
            else:
                self._place_one(out, pl, rule)
        out.open = self._open_rows(questions)
        out.criteria = dict(Counter(criterion_where(_placement(self.placements, text(it, "label")))
                                    for it in self.rows if text(it, "label")[:1] == "C"))
        return out

    def _place_one(self, out: PlacementScore, pl: Rec, rule: Rec) -> None:
        if text(pl, "main") and len(strs(pl, "places")) > 1:
            out.mentioned += 1
        mapped = self._main_places(pl, rule)
        label = _rule_label(rule)
        if rule.get("open"):
            self.open_rules[label] = rule
            row = self.open_rows.setdefault(label, RuleRow())
            row.items += 1
            row.where.update(mapped or ["(none)"])
            return
        home = set(strs(rule, "home"))
        ok = any(m in home or (m.startswith("group:") and "whole" in home) for m in mapped)
        row = out.table.setdefault(label, RuleRow())
        row.items += 1
        if ok:
            row.right += 1
            out.right += 1
        else:
            out.wrong += 1
            row.where.update(mapped or ["(none)"])

    def _open_rows(self, questions: list[Json]) -> list[OpenRow]:
        asked = asked_keys(questions)
        out: list[OpenRow] = []
        for label, row in self.open_rows.items():
            want = strs(self.open_rules[label], "question_about")
            hit = any(self.part_ids.get(k) == kid for kid in want for k in asked if k)  # a question is about a part the key names
            out.append(OpenRow(label, row.items, dict(row.where.most_common(5)), hit))
        return out

    # 6. both
    def both(self) -> BothScore:
        ok, total = 0, 0
        miss: list[str] = []
        for b in recs(self.key, "both"):
            want = set(strs(b, "parts"))
            for it in self.rows:
                pl = self.placement_of(it)
                if not _is_scored_kind(it) or not pl or not text(it, "heading").startswith(text(b, "heading")):
                    continue
                if text(b, "match") and not re.search(text(b, "match"), text(it, "text"), re.I):
                    continue
                total += 1
                got = {self.part_ids.get(x, x) for x in strs(pl, "places")}
                if want <= got:
                    ok += 1
                else:
                    miss.append(f"{text(it, 'label')} (has {sorted(got & want)})")
        return BothScore(ok, total, miss)


def score(key: Rec, rows: list[Rec], draft: Rec) -> Result:
    """One draft against the key."""
    s = _Scoring(key, rows, draft)
    parts = s.parts()
    files = s.files()
    extra = s.extra()
    order = s.order()
    placement = s.placement(items(draft, "questions"))
    return Result(parts, files, extra, order, placement, s.both())


# ---------------------------------------------------------------- the run and the report
@dataclass
class Report:
    """The drafts of one record, scored, and the items the key has no rule for."""

    not_in_key: list[str]
    results: dict[str, Result]


def run(key_path: Path, record: Rec) -> Report:
    """Score a stored outline record against the key at `key_path`. Raises FileNotFoundError, KeyFileError or RecordError."""
    key = load_key(key_path)
    loaded = loaded_of(record)
    check_key(key, loaded.n_parts)
    return Report(not_in_key(key, loaded.items), {name: score(key, loaded.items, d) for name, d in loaded.drafts.items()})


def _join(values: list[str]) -> str:
    return "; ".join(values) or "-"


def result_text(name: str, o: Result) -> str:
    """One draft's score in words: the summary line, then each measure with its misses."""
    p, f, e, od, pl, b = o.parts, o.files, o.extra, o.order, o.placement, o.both
    lines = [f"=== {name} ===", o.summary,
             f"1 parts found {p.ok} of {p.of}" + (f"; misses: {', '.join(p.miss)}" if p.miss else "")]
    lines += [f"    note: {m}" for m in p.merged]
    lines.append(f"2 not-parts {f.ok} of {f.of}; file still a part: {f.still_a_part or '-'}; file not marked: {f.not_marked or '-'}; "
                 f"marked for wrong parts: {f.marked_for_wrong_parts or '-'}; not_part missed: {f.not_part_missed or '-'}")
    lines += [f"3 extra parts {len(e.listed)}: {_join(e.listed)}", f"  accepted proposed: {_join(e.proposed_ok)}",
              f"  proposed part with no accepted topic: {_join(e.proposed_no_topic)}"]
    bad = f" (bad: {', '.join(od.bad_pairs)})" if od.bad_pairs else ""
    lines.append(f"4 order pairs {od.pairs_ok} of {od.pairs}{bad}; proposed before last buyer part: "
                 f"{od.proposed_before_last_buyer_part or 'none'}")
    lines += _placement_lines(pl)
    lines += [f"6 both {b.ok} of {b.of}" + (f"; misses: {', '.join(b.miss[:8])}" if b.miss else ""), ""]
    return "\n".join(lines)


def _placement_lines(pl: PlacementScore) -> list[str]:
    lines = [f"5 placement {pl.right} of {pl.scored} scored (no response {pl.no_response}, unplaced {pl.unplaced})",
             f"  {pl.mentioned} placed items also carry mentions (only the main place is scored)"]
    if pl.criteria:
        lines.append("  evaluation statements: " + ", ".join(f"{k} {n}" for k, n in sorted(pl.criteria.items())))
    lines.append(f"  {'rule':<52} {'items':>5} {'right':>5}  wrong ones sit at")
    for label, row in pl.table.items():
        sit = ", ".join(f"{k} x{n}" for k, n in row.where.most_common(3))
        lines.append(f"  {label[:52]:<52} {row.items:>5} {row.right:>5}  {sit}")
    for o in pl.open:
        lines.append(f"  OPEN {o.rule[:47]:<47} {o.items:>5}        sit at {o.where}; question asked: {'yes' if o.asked else 'no'}")
    return lines


def report_text(report: Report) -> str:
    """The whole report: what the key does not cover, each draft's score, then the summary lines."""
    lines: list[str] = []
    if report.not_in_key:
        lines.append("NOT IN THE KEY (not scored; the key needs a rule for them): " + ", ".join(report.not_in_key))
    lines += [result_text(name, r) for name, r in report.results.items()]
    lines.append("SUMMARY")
    lines += [f"{name:<13} {r.summary}" for name, r in report.results.items()]
    return "\n".join(lines) + "\n"
