"""The ledger: the only way to change a bid after it is built.

Every change the customer or the chat makes is one line appended to `ledger/corrections.jsonl`; the effective facts, the
conflicts and the current values are replayed from the build and the log (`replay`), so undo is exact. The build's own files
are never touched. Rules kept (DECISIONS 9.1, 9.1, 7.15):

- An undo cannot be undone.
- Restore writes one undo for each live change of the fact.
- Reopening a conflict undoes its resolve, and with it the changes that resolve made.
- Relations are applied by the build, in issue order, before the log is replayed; the log is never re-sorted.
"""

from __future__ import annotations

import copy
import threading
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from ..bid import team
from ..bid.build import build
from ..bid.labels import name_of
from ..bid.manifest import Bid, added_times
from ..bid.reissue import bid_map, map_log
from ..domain import words
from ..domain.categories import CATEGORIES
from ..domain.ledger import live_entries, undone_ids
from ..domain.records import Rec, as_list, items, rec_list, strs, sub, text
from ..domain.types import Json
from ..domain.keys import clean_key
from ..store import append_jsonl, read_json_or, read_jsonl, scan_jsonl
from . import entries
from .cite import BidCiter
from .clash import Clashing, checked_picks
from .consistency import CheckResult, Checker, MAX_RELATED, Ranker, conflict_text, options_for
from .doc_changes import document_changes
from .errors import BadRequest, Conflict, NotFound
from .records import normalize
from .replay import State, choice_owners, replay
from .voices import voices

Stamp = tuple[int, int] | None
MIGRATED = "Replaced by the review of team corrections"  # what the migration of the upload-time entries writes


def _stamp(path: Path) -> Stamp:
    try:
        st = path.stat()
    except FileNotFoundError:
        return None
    return (st.st_mtime_ns, st.st_size)


class Ledger:
    """The ledger of one bid. All reads and writes go through one lock."""

    def __init__(self, bid: Bid, checker: Checker | None = None) -> None:
        self.bid = bid
        self.checker = checker
        self.lock: threading.RLock = bid.lock
        self.cite = BidCiter(bid)
        self._base: tuple[Stamp, list[Rec]] | None = None
        self._state: tuple[tuple[Stamp, ...], State] | None = None
        self._tag: tuple[str, str] = ("", "")  # (choice, run) a tagging view stamps on the changes it writes

    def tagging(self, choice: str, run: str) -> Ledger:
        """A view of this ledger (same bid, same lock, same files) whose every add, edit, delete, set value and retire carries
        the tag `choice` (the ID of the `resolve` entry the answer made) and `run`, so `bid.team.choice_owners` gives them to that
        answer. The agent run that applies an answer writes through one (F10): nothing it writes can be adopted by another answer."""
        view = copy.copy(self)
        view._tag = (choice, run)
        return view

    @property
    def run_tag(self) -> str:
        """The run ID this view stamps on what it writes (`tagging`); "" for the plain ledger."""
        return self._tag[1]

    # --- reading ------------------------------------------------------------------------------

    def base(self) -> list[Rec]:
        """The facts the build wrote, every field present; read again when the file changed."""
        with self.lock:
            stamp = _stamp(self.bid.paths.facts)
            if self._base is None or self._base[0] != stamp:
                self._base = (stamp, normalize(rec_list(read_json_or(self.bid.paths.facts, []))))
            return self._base[1]

    def report(self) -> Rec | None:
        raw = read_json_or(self.bid.paths.report, None)
        return raw if isinstance(raw, dict) else None

    def log(self) -> list[Rec]:
        return rec_list(as_list(read_jsonl(self.bid.paths.corrections, strict=False)))

    def damaged_lines(self) -> list[int]:
        """The numbers of the log's lines that are not JSON: skipped, so the change (or undo) each held is not in force."""
        return scan_jsonl(self.bid.paths.corrections)[1]

    def _issued(self) -> dict[str, str]:
        """Each document's issue date by doc_id, for ranking values inside a source level."""
        return {d.doc_id: d.issue_date or "" for d in self.bid.manifest().documents}

    def _derived(self) -> list[Rec]:
        return rec_list(read_json_or(self.bid.paths.conflicts, []))

    def _follow_reissues(self, log: list[Rec]) -> list[Rec]:
        """The log with the fact IDs of older versions of a reissued RFP sent through the bid's merged old-to-new map, so
        corrections follow the carried fact. The log file is not changed."""
        return map_log(log, bid_map(self.bid))

    def state(self) -> State:
        """The replayed log, kept until the build or the log changes. Shared: callers must not change what it holds."""
        with self.lock:
            p = self.bid.paths
            base = self.base()
            key = (_stamp(p.facts), _stamp(p.corrections), _stamp(p.conflicts), _stamp(p.manifest))
            if self._state is None or self._state[0] != key:
                log = self._follow_reissues(self.log())
                self._state = (key, replay(base, log, cite=self.cite, derived=self._derived(), issued=self._issued()))
            return self._state[1]

    def _fact(self, fact_id: str) -> Rec:
        f = self.state().get(fact_id)
        if f is None:
            raise NotFound(f"no fact {fact_id}")
        return f

    def _append(self, new: Sequence[Rec]) -> None:
        choice, run = self._tag
        for e in new:
            if (choice or run) and e.get("op") in team.CHOICE_OPS and not e.get("choice") and not e.get("run"):
                entries.tagged(e, choice=choice, run=run)
        append_jsonl(self.bid.paths.corrections, *new)  # one operation, one write (a crash keeps all of it or none)

    def _rebuild(self) -> None:
        """Derive the bid's facts again (a rejected relation changes which facts are replaced)."""
        build(self.bid)

    # --- facts --------------------------------------------------------------------------------

    def edit_fact(self, fact_id: str, fields: Mapping[str, Json], reason: str = "", *, source: str = "ui") -> Rec:
        with self.lock:
            self._fact(fact_id)
            clean = entries.clean_fields(fields)
            if not clean:
                raise BadRequest("nothing to change")
            self._append([entries.make("edit", source, fact_id=fact_id, fields=clean, reason=reason or "")])
            return self._fact(fact_id)

    def delete(self, fact_id: str, reason: str = "", source: str = "ui") -> None:
        with self.lock:
            self._fact(fact_id)
            self._append([entries.make("delete", source, fact_id=fact_id, reason=reason or "")])

    def add(self, fields: Mapping[str, Json], source: str = "ui", reason: str = "") -> Rec:
        """A fact the customer writes. `citation_ids` name the units it rests on (`d<no>:<unit>`); a fact whose units are
        all unknown is refused."""
        with self.lock:
            ids = fields.get("citation_ids") or []
            if not isinstance(ids, list) or any(not isinstance(i, str) for i in ids):
                raise BadRequest("citation_ids must be a list of IDs")
            clean = entries.clean_fields({k: v for k, v in fields.items() if k != "citation_ids" and v is not None}, require_text=True)
            if "category" not in clean:
                raise BadRequest(f"category must be one of {', '.join(CATEGORIES)}")
            clean["citation_ids"] = ids
            unknown = [i for i in ids if isinstance(i, str) and self.cite(i) is None]
            if ids and len(unknown) == len(ids):  # some may miss; a fact with no source found at all is refused
                raise BadRequest(f"no source unit {', '.join(unknown)}. In a bid, cite a unit as d<no>:<unit ID>, as get_fact shows it.")
            fid = entries.new_id("u_", 10)
            self._append([entries.make("add", source, fact_id=fid, fields=clean, reason=reason)])
            return self._fact(fid)

    def undoable(self, fact_id: str) -> list[str]:
        """The live entries on the fact that `restore` cancels: every one except the one that created it."""
        by_id = {text(e, "id"): e for e in self.log()}
        return [c for c in strs(self._fact(fact_id), "corrections") if by_id.get(c, {}).get("op") != "add"]

    def restore(self, fact_id: str, source: str = "ui") -> Rec:
        """Cancel every live entry on the fact except the one that created it: one undo for each."""
        with self.lock:
            targets = self.undoable(fact_id)
            self._append([entries.make("undo", source, target=t) for t in targets])
            return self._fact(fact_id)

    def undo(self, entry_id: str, source: str = "ui", *, on_overview: Callable[[Rec], object] | None = None) -> None:
        """Cancel one entry. An undo cannot itself be undone. For an `overview` entry `on_overview(entry)` puts the layout back first
        (the ledger does not know the layout); when it raises, nothing is written."""
        with self.lock:
            log = self.log()
            target = next((e for e in log if e.get("id") == entry_id and e.get("op") != "undo"), None)
            if target is None:
                raise NotFound(f"no correction {entry_id}")
            if entry_id in undone_ids(log):
                raise Conflict("that correction is already undone")
            if target.get("op") == "overview" and on_overview is not None:
                on_overview(sub(target, "fields"))
            self._append([entries.make("undo", source, target=entry_id)])
            if target.get("op") == "reject_relation":
                self._rebuild()

    # --- values -------------------------------------------------------------------------------

    def set_value(self, key: str, value: str, kind: str = "update", *, reason: str = "", source: str = "ui",
                  new: bool = False) -> Rec:
        """Change the current value of a key: one entry, undone like any other. The facts that state the key are not
        changed; each then says its own value is no longer the current one (`value_now`). `new` allows a key no fact
        carries yet.

        The value the key already holds, set again, writes nothing (`unchanged`), unless it settles a value that was not
        final or in dispute; or the value is under review (DECISIONS 7.5): then it is "Keep ours" on the team conflict it
        waits on, with this reason, and the value returned names that conflict (`kept`)."""
        with self.lock:
            clean = self._checked_value(key, value, kind)
            known = self.state().value(clean)
            if known is None and not new:
                raise NotFound(f"no value has the key {clean}")
            if known is not None and text(known, "value").strip().lower() == value.strip().lower():
                if known["status"] == "under_review":
                    return self._keep_team_value(known, reason=reason, source=source)
                if kind == "correction" or known["status"] not in ("tentative", "needs_review"):
                    return {**known, "unchanged": True}
            self._append([entries.make("set_value", source, fields={"key": clean, "value": value.strip(), "kind": kind},
                                       reason=reason or "")])
            return self.state().value(clean) or {}

    def _keep_team_value(self, v: Rec, *, reason: str, source: str) -> Rec:
        """The team's value under review set again: "Keep ours" on its team conflict, which settles the review."""
        cid = text(v, "review")
        self.resolve(cid, team.KEEP, source=source, remark=entries.Remark(reason))
        return {**(self.state().value(text(v, "key")) or v), "kept": cid}

    # --- documents read after a team correction (DECISIONS 7.5) --------------------------------

    def apply_documents(self) -> list[Rec]:
        """After a build: where a document uploaded after the team's correction opened a team conflict
        (`bid.team`), choose "Use the document" for the team, with source `document`: the resolve and the retire (or the
        replace) of its first option. Once for each conflict, whether that choice is live or undone; a conflict that asks
        stays open for a person. Old entries of the upload-time rule are migrated first (`_migrate`). Returns the
        conflicts chosen."""
        with self.lock:
            self._migrate()
            log, state = self.log(), self.state()
            written = {text(e, "conflict_id") for e in log if e.get("op") == "resolve" and e.get("source") == "document"}
            by_id = {text(e, "id"): e for e in log}
            docs = self.bid.manifest().documents
            added = added_times(self.bid, self.bid.manifest())
            chosen = [c for c in state.conflicts
                      if c.get("origin") == "team" and c["status"] == "open" and not c.get("asked") and c["id"] not in written
                      and team.by_date(c, by_id.get(team.entry_of(c), {}), self.base(), docs=docs, added=added)]
            chosen = list({team.entry_of(c): c for c in reversed(chosen)}.values())  # one choice retires a correction
            for c in chosen:
                cid = text(c, "id")
                fields: Rec = {"option": 0, "doc_id": text(c, "doc_id"), "label": self._label(text(c, "doc_id"))}
                new = [entries.make("resolve", "document", conflict_id=cid, fields=fields, reason="Uploaded after the bid team's change")]
                new += [self._change_entry(ch, c, reason="", source="document", conflict_id=cid, choice=text(new[0], "id"))
                        for ch in rec_list(rec_list(c.get("options"))[0].get("changes"))]
                self._append(new)
            return [x for c in chosen if (x := self.state().conflict(text(c, "id"))) is not None]

    def _label(self, doc_id: str) -> str:
        d = next((d for d in self.bid.manifest().documents if d.doc_id == doc_id), None)
        return name_of(d) if d is not None else doc_id

    def _migrate(self) -> None:
        """Entries the upload-time rule wrote (a `set_value` of source `document` naming a document) become the new flow,
        once: a live one is undone, so its team conflict decides again; one the team undid ("keep ours") becomes a choice
        of "Keep ours" on the matching team conflict, by the source of that undo."""
        log = self.log()
        old = [e for e in log if e.get("op") == "set_value" and e.get("source") == "document" and text(sub(e, "fields"), "doc_id")]
        if not old:
            return
        undos = {text(e, "target"): e for e in log if e.get("op") == "undo"}
        live = [e for e in old if text(e, "id") not in undos]
        self._append([entries.make("undo", "document", target=text(e, "id"), reason=MIGRATED) for e in live])
        kept = [e for e in old if text(e, "id") in undos and text(undos[text(e, "id")], "reason") != MIGRATED]
        self._append([r for e in kept if (r := self._keep_ours(e, undos[text(e, "id")])) is not None])

    def _keep_ours(self, old: Rec, undo: Rec) -> Rec | None:
        """The "Keep ours" choice an old entry the team undid stands for, on the open team conflict of its key and document;
        None when there is none, or it was chosen already."""
        f, state, log = sub(old, "fields"), self.state(), self.log()
        keyed = {text(e, "id"): text(sub(e, "fields"), "key") for e in log if e.get("op") == "set_value"}
        chosen = {text(e, "conflict_id") for e in log if e.get("op") == "resolve"}
        c = next((c for c in state.conflicts if c.get("origin") == "team" and text(c, "doc_id") == text(f, "doc_id")
                  and keyed.get(team.entry_of(c)) == text(f, "key") and c["id"] not in chosen), None)
        if c is None:
            return None
        return entries.make("resolve", text(undo, "source") or "ui", conflict_id=text(c, "id"), fields={"option": team.KEEP},
                            reason=MIGRATED)

    @staticmethod
    def _checked_value(key: str, value: str, kind: str) -> str:
        """The key as it is written, after the checks on what is being set."""
        if kind not in entries.VALUE_KINDS:
            raise BadRequest(f"kind must be one of {', '.join(entries.VALUE_KINDS)}")
        if not isinstance(value, str) or not value.strip():
            raise BadRequest("value must not be empty")
        clean = clean_key(str(key))
        if not clean:
            raise BadRequest("key must be thing.attribute, for example proposal.due")
        return clean

    # --- the compliance matrix -----------------------------------------------------------------

    def decide_matrix(self, fields: Mapping[str, Json], *, source: str = "ui", reason: str = "") -> Rec:
        """One team decision about the matrix (`entries.MATRIX_DECISIONS`). It changes no fact; undone like any entry."""
        with self.lock:
            entry = entries.make("matrix", source, fields=entries.clean_matrix(fields), reason=reason)
            self._append([entry])
            return entry

    # --- the Overview's layout ----------------------------------------------------------------

    def change_overview(self, record: Rec, *, source: str) -> Rec:
        """One change of the Overview layout (the record `summaries/arrange_ops.py` gives), kept as an entry so the Changes page
        lists it and Undo is offered. It changes no fact and no summary; the layout was already changed by the caller."""
        with self.lock:
            entry = entries.make("overview", source, fields=entries.clean_overview(record))
            self._append([entry])
            return entry

    # --- relations and groups -----------------------------------------------------------------

    def _live(self, op: str, key: str, value: str) -> Rec | None:
        """The newest live entry of `op` whose field `key` is `value`."""
        found = [e for e in live_entries(self.log()) if e.get("op") == op and sub(e, "fields").get(key) == value]
        return found[-1] if found else None

    def reject_relation(self, rid: str, source: str = "ui", reason: str = "") -> Rec:
        """The user says a relation between two documents is wrong. It is skipped when the bid's facts are derived, so the
        fact it replaced is current again. Undo takes it back."""
        with self.lock:
            rel = next((r for f in self.state().facts for r in rec_list(f.get("relations")) if r.get("id") == rid), None)
            if rel is None:
                raise NotFound(f"no relation {rid}")
            if self._live("reject_relation", "relation_id", rid):
                raise Conflict("that relation is already rejected")

            ends = {k: f"{text(sub(rel, k), 'doc_id')}:{text(sub(rel, k), 'unit')}" for k in ("from", "to")}
            fields: Rec = {"relation_id": rid, "kind": rel["kind"], **ends}
            entry = entries.make("reject_relation", source, reason=reason, fields=fields)
            self._append([entry])
            self._rebuild()
            return entry

    def ungroup(self, gid: str, source: str = "ui", reason: str = "") -> Rec:
        """The user says the facts of a group do not belong together: they are shown one by one."""
        with self.lock:
            if self._live("ungroup", "group_id", gid):
                raise Conflict("that group is already ungrouped")
            members = [f for f in self.state().facts if f.get("group_id") == gid]
            if not members:
                raise NotFound(f"no group {gid}")
            fields: Rec = {"group_id": gid, "title": text(members[0], "group_title"), "kind": text(members[0], "group_kind"),
                           "facts": len(members)}
            entry = entries.make("ungroup", source, reason=reason, fields=fields)
            self._append([entry])
            return entry

    # --- conflicts ----------------------------------------------------------------------------

    def _clean_options(self, options: Json, state: State) -> list[Json]:
        if not isinstance(options, list) or len(options) < 2:
            raise BadRequest("a conflict needs at least two options: give at least two options")
        out: list[Json] = []
        for raw in options:
            opt, named = entries.clean_option(raw)
            for fid in named:
                if state.get(fid) is None:
                    raise NotFound(f"no fact {fid}")
            if text(opt, "label").casefold() == words.ASK_LABEL.casefold():
                raise BadRequest(f'"{words.ASK_LABEL}" is added to every conflict: leave it out of the options')
            out.append(opt)
        return [*out, {"label": words.ASK_LABEL, "text": "", "citation": None, "changes": [], "question": True}]

    def raise_conflict(self, title: Json, description: Json, fact_ids: Json, *, options: Json, source: str = "chat",
                       origin: str = "raised") -> Rec:
        """A conflict between facts, with the options a person may choose; each option carries the changes it makes. "Ask the
        buyer" is added after them."""
        with self.lock:
            if not isinstance(title, str) or not title.strip():
                raise BadRequest("title must not be empty")
            if not isinstance(fact_ids, list) or not fact_ids:
                raise BadRequest("fact_ids must list at least one fact")
            state = self.state()
            for fid in fact_ids:
                if not isinstance(fid, str) or state.get(fid) is None:
                    raise NotFound(f"no fact {fid}")
            opts = self._clean_options(options, state)
            cid = entries.new_id("k_")
            fields: Rec = {"id": cid, "kind": "raised", "title": title.strip(), "description": str(description or ""),
                           "fact_ids": [*fact_ids], "options": opts}
            if origin == "consistency":
                fields["origin"] = origin
            self._append([entries.make("raise", source, conflict_id=cid, fields=fields)])
            return self.state().conflict(cid) or {}

    def _change_entry(self, ch: Rec, c: Rec, *, reason: str, source: str, conflict_id: str, choice: str) -> Rec:
        """The log entry one change of a chosen option makes (an edit or a delete of a fact, a set_value or a retire), tagged
        with the `resolve` entry it belongs to."""
        op = text(ch, "op")
        if op == "set_value":
            fields: Rec = {"key": text(ch, "key"), "value": text(ch, "value"), "kind": text(ch, "kind") or "decision"}
            return entries.tagged(entries.make("set_value", source, fields=fields, reason=reason or text(c, "title"),
                                               conflict_id=conflict_id), choice=choice)
        if op == "retire":
            fields = {"key": text(ch, "key"), "doc_id": text(ch, "doc_id"), "label": text(ch, "label")}
            return entries.tagged(entries.make("retire", source, fields=fields, target=text(ch, "target"),
                                               reason=reason or text(c, "title"), conflict_id=conflict_id), choice=choice)
        fields = sub(ch, "fields")
        if ch.get("add_flag"):  # add to the flags the fact has now, which the user may have changed
            now_fact = self.state().get(text(ch, "fact_id"))
            flags = items(now_fact, "flags") if now_fact else []
            fields = {"flags": [*flags, *([] if ch["add_flag"] in flags else [ch["add_flag"]])]}
        return entries.tagged(entries.make(op, source, fact_id=text(ch, "fact_id"), fields=fields, reason=reason or text(c, "title"),
                                           conflict_id=conflict_id), choice=choice)

    @staticmethod
    def _picks(c: Rec, option: int | None, options: Sequence[int] | None) -> list[int]:
        """The options to choose, checked (`clash.checked_picks`): each an index of the conflict's options, none twice, "Ask
        the buyer" alone, and no two that clash (`Clashing`, 409)."""
        if options is not None and option is not None:
            raise BadRequest("give option or options, not both")
        picked = list(options) if options is not None else ([option] if option is not None else [])
        if any(isinstance(i, bool) or not isinstance(i, int) for i in picked):
            raise BadRequest(f"option must be between 0 and {len(rec_list(c.get('options'))) - 1}")
        found = checked_picks(c, picked)
        if found:
            raise Clashing(c, found)
        return picked

    @staticmethod
    def _choice_fields(c: Rec, picked: Sequence[int], answer: str | None) -> Rec:
        """What the resolve entry holds: the options chosen (`option` is the first, for old readers) and the customer's own
        words, or the customer's own answer alone."""
        words_given = isinstance(answer, str) and bool(answer.strip())
        if not picked and not words_given:
            raise BadRequest("choose an option or give a custom answer")
        fields: Rec = {"option": picked[0] if picked else None}
        if len(picked) > 1:
            fields["options"] = [*picked]  # one pick is `option` alone, as it always was
        if words_given and isinstance(answer, str):
            fields["text"] = answer.strip()
        if c["kind"] == "document" and c.get("note"):  # chosen with the later document in view: stays resolved
            fields["acknowledged"] = c["closed_by"]
        return fields

    def resolve(self, conflict_id: str, option: int | None = None, answer: str | None = None, *, source: str = "ui",
                options: Sequence[int] | None = None, run: str | None = None, remark: entries.Remark = entries.Remark()) -> Rec:
        """Choose one option of a conflict (`option`), several that do not clash (`options`), or give an answer of your own,
        alone or with the options. Each chosen option's changes are written, in the order of `options`, each tagged with the
        resolve entry's ID (`choice`), so the answer owns them (`bid.team.choice_owners`). Two options that clash are refused
        (`ledger.clash`). "Ask the buyer" leaves the conflict open, as asked.
        `remark` holds the reason and the role the person said they held (kept on the entry, shown with the answer)."""
        with self.lock:
            c = self.state().conflict(conflict_id)
            if c is None:
                raise NotFound(f"no conflict {conflict_id}")
            if c["status"] == "resolved":
                raise Conflict("that conflict is already resolved; reopen it first")
            picked = self._picks(c, option, options)
            fields = self._choice_fields(c, picked, answer)
            if remark.acting_as:
                fields["acting_as"] = remark.acting_as  # the role the person said they held; any origin
            reason = remark.reason
            head = entries.tagged(entries.make("resolve", source, conflict_id=conflict_id, fields=fields, reason=reason), run=run or "")
            new = [head]
            if c["kind"] in ("raised", "document"):
                made = [ch for i in picked for ch in rec_list(rec_list(c.get("options"))[i].get("changes"))]
                new += [self._change_entry(ch, c, reason=reason, source=source, conflict_id=conflict_id, choice=text(head, "id"))
                        for n, ch in enumerate(made) if ch not in made[:n]]
            self._append(new)
            return self.state().conflict(conflict_id) or {}

    def dismiss(self, conflict_id: str, answer: str | None = None, *, source: str = "ui", remark: entries.Remark = entries.Remark()) -> Rec:
        """Close a conflict as "not a real conflict" (`words.DISMISS_LABEL`): no option, no changes, `answer` (the user's words)
        the reason if given. Taken back by `reopen` like any answer."""
        with self.lock:
            c = self.state().conflict(conflict_id)
            if c is None:
                raise NotFound(f"no conflict {conflict_id}")
            if c["status"] == "resolved":
                raise Conflict("that conflict is already resolved; reopen it first")
            fields: Rec = {"option": None, "dismissed": True}
            if remark.acting_as:
                fields["acting_as"] = remark.acting_as
            if isinstance(answer, str) and answer.strip():
                fields["text"] = answer.strip()
            if c["kind"] == "document" and c.get("note"):  # as `_choice_fields`: stays resolved with the later document in view
                fields["acknowledged"] = c["closed_by"]
            self._append([entries.make("resolve", source, conflict_id=conflict_id, fields=fields, reason=remark.reason)])
            return self.state().conflict(conflict_id) or {}

    def reopen(self, conflict_id: str, source: str = "ui") -> Rec:
        """Take the latest answer back: one undo of its resolve. Every entry it owns (its changes, the facts it added, what its
        run wrote: `choice_owners`) is out of force with it (`bid.team.in_force`), so replay shows none of them. A conflict
        asked of the buyer is reopened the same way."""
        with self.lock:
            c = self.state().conflict(conflict_id)
            if c is None:
                raise NotFound(f"no conflict {conflict_id}")
            if c["status"] != "resolved" and not c.get("asked"):
                raise Conflict("that conflict is not resolved")
            live = [e for e in live_entries(self.log()) if e.get("op") == "resolve" and e.get("conflict_id") == conflict_id]
            if not live:
                raise Conflict("that conflict was settled by a later document, not by you")
            self._append([entries.make("undo", source, target=text(live[-1], "id"))])
            return self.state().conflict(conflict_id) or {}

    # --- the changes feed ---------------------------------------------------------------------

    def corrections(self) -> list[Rec]:
        """The log without undo entries, newest first, each with `undone`, the fact's current text and first page, and
        for an undone entry who undid it and when (`undone_source`, `undone_at`: the newest undo that targets it). The
        changes a choice on a conflict made are not their own rows: the choice lists them (`effects`), and undoing the
        choice takes them back."""
        with self.lock:
            log = self.log()
            gone = undone_ids(log)
            undos = {text(e, "target"): e for e in log if e.get("op") == "undo"}
            owned = choice_owners(log)
            state = self.state()
            return [self._row(e, state, undos[text(e, "id")] if text(e, "id") in gone else None)
                    for e in reversed(log) if e.get("op") != "undo" and text(e, "id") not in owned]

    def document_changes(self) -> list[Rec]:
        """What each document of the bid changed (`doc_changes`), each with when its result was stored."""
        with self.lock:
            manifest = self.bid.manifest()
            at = {d.doc_id: text(sub({"m": read_json_or(self.bid.layout.result(d.doc_id, d.result).meta, {})}, "m"), "created")
                  for d in manifest.documents if d.result}
            return document_changes(self.state(), manifest, at)

    def voices(self, conflict: Rec) -> list[Rec]:
        """Who said each fact of the conflict (`voices`), with the sides the user confirmed."""
        with self.lock:
            return voices(conflict, self.state(), self.bid.manifest())

    def _row(self, e: Rec, state: State, undo: Rec | None) -> Rec:
        f = state.get(text(e, "fact_id")) if e.get("fact_id") else None
        row: Rec = {**e, "undone": undo is not None, "undoable": undo is None, "fact_text": f["text"] if f else None}
        if f is not None:
            row["fact_page"] = _first_page(f)
        if undo is not None:
            row["undone_at"], row["undone_source"] = text(undo, "at"), text(undo, "source")
        if e["id"] in state.before:
            row["before"] = state.before[e["id"]]
        if e.get("conflict_id"):
            row.update(_conflict_words(e, state))
        if e.get("op") == "set_value":
            row["value_name"] = _value_name(e, state)
            row["description"] = _set_line(e, state)
        elif e.get("op") in ("reject_relation", "ungroup", "matrix", "overview"):
            row["description"] = _describe(e)
        return row

    # --- the consistency check of an added or edited fact -------------------------------------

    async def check(self, fact: Rec, rank: Ranker, source: str, *, kind: str = "added", raise_conflicts: bool = True,
                    checker: Checker | None = None) -> CheckResult:
        """Check an added or edited fact against its closest existing facts (`rank`: the chat search, the fact itself left
        out before ranking). Every likely contradiction is raised as a conflict with `raise_conflicts`. Never raises."""
        asker = checker or self.checker
        if asker is None:
            return CheckResult()
        result = await asker.check(fact, await rank(fact, MAX_RELATED))
        if raise_conflicts:
            for finding in result.findings:
                old = self.state().get(finding.fact_id)
                if old is not None and finding.probability >= asker.threshold:
                    result.conflict_ids.append(self._raise_for(fact, old, finding.probability, source=source, kind=kind))
        return result

    def _raise_for(self, new: Rec, old: Rec, probability: float, *, source: str, kind: str) -> str:
        options = options_for(new, old, kind)
        title, description = conflict_text(new, old, probability=probability, kind=kind)
        made = self.raise_conflict(title, description, [new["fact_id"], old["fact_id"]], options=as_list(options), source=source,
                                   origin="consistency")
        return text(made, "id")


def _describe(e: Rec) -> str:
    """A line for the corrections list about an entry that has no fact of its own."""
    f = sub(e, "fields")
    if e.get("op") == "overview":
        return entries.overview_words(f)
    if e.get("op") == "matrix":
        what = entries.MATRIX_DECISIONS.get(text(f, "what"), "Changed the matrix")
        name = text(f, "label") or text(f, "key").rsplit("|", 1)[-1]
        return f"Compliance matrix: {what.lower()}: {name}"
    if e.get("op") == "reject_relation":
        return f"Rejected the relation {text(f, 'kind')}: {text(f, 'from')} to {text(f, 'to')}".replace("  ", " ")
    n = f.get("facts")
    what = text(f, "title") or (f"{n} facts" if n else text(f, "group_id"))
    return f"Ungrouped: {what}"


def _conflict_words(e: Rec, state: State) -> Rec:
    """A change on a conflict in words: the conflict's title, and for a choice what was chosen and what that changed. An
    answer is one item: `choice` names every pick (and the customer's own words), `picks` lists each pick with its
    `effects`, and `effects` is all of them in order."""
    c = state.conflict(text(e, "conflict_id"))
    out: Rec = {"conflict_title": c["title"] if c else (text(sub(e, "fields"), "title") if e.get("op") == "raise" else None)}
    if e.get("op") == "resolve":
        f = sub(e, "fields")
        made = _pick_effects(c, f, state)
        out["choice"] = _choice(c, f)
        out["picks"] = [{"label": label, "effects": as_list(lines)} for label, lines in made]
        out["effects"] = as_list([line for _, lines in made for line in lines] or _effects(c, f, state))
    return out


def _value_name(e: Rec, state: State) -> str:
    """The name of the value a set_value entry sets, as the Values page shows it ("Contract: Term"); its key otherwise."""
    key = text(sub(e, "fields"), "key")
    v = state.value(key)
    return f"{v['thing']}: {v['attribute']}" if v and v.get("thing") else key


def _set_line(e: Rec, state: State) -> str:
    """A set value in words, by the value's name, with the value it replaced when it is still in effect."""
    f = sub(e, "fields")
    name = _value_name(e, state)
    old = text(state.before.get(text(e, "id"), {}), "value")
    return f"Set {name} from {old} to {text(f, 'value')}" if old else f"Set {name} to {text(f, 'value')}"


def _pick_effects(c: Rec | None, fields: Rec, state: State) -> list[tuple[str, list[str]]]:
    """Each option a choice picked, with what it changed, one line per change, naming the fact or the value it touched."""
    opts = rec_list(c.get("options")) if c is not None else []
    out: list[tuple[str, list[str]]] = []
    for i in entries.picks(fields):
        if not 0 <= i < len(opts):
            continue
        chosen = opts[i]
        lines = [words.ASK_EFFECT] if chosen.get("question") else [_effect(ch, state) for ch in rec_list(chosen.get("changes"))]
        out.append((text(chosen, "label"), lines or [words.option_effect(chosen)]))
    return out


def _effects(c: Rec | None, fields: Rec, state: State) -> list[str]:
    """What a choice changed, in words, when it picked no option: the customer's own answer changes no fact."""
    if entries.picks(fields):
        return []
    return ["No fact changed: the conflict is closed with your answer."]


def _effect(ch: Rec, state: State) -> str:
    """One change of a chosen option in words."""
    op = text(ch, "op")
    if op == "set_value":
        return f"Set {text(ch, 'key')} to {text(ch, 'value')}"
    if op == "retire":
        return f"Retired the bid team's value of {text(ch, 'key')}: it follows the documents again"
    f = state.get(text(ch, "fact_id"))
    quoted = f"\u201c{text(f, 'text')}\u201d" if f else "a fact no longer listed"
    if op == "delete":
        return f"Deleted {quoted}"
    if ch.get("add_flag"):
        return f"Marked {quoted} as {text(ch, 'add_flag')}"
    return f"Edited {quoted}"


def _first_page(f: Rec) -> str:
    """The page of a fact's first citation, as the document numbers it; empty for a fact with no citation."""
    cites = rec_list(f.get("citations"))
    if not cites:
        return ""
    page = cites[0].get("page")
    return text(cites[0], "page_label") or (str(page) if isinstance(page, int) else "")


def _choice(c: Rec | None, fields: Rec) -> str | None:
    """What a resolve entry chose, in words: the labels of its options, then the customer's own words; or the customer's own
    answer alone."""
    opts = rec_list(c.get("options")) if c is not None else []
    labels = [text(opts[i], "label") for i in entries.picks(fields) if 0 <= i < len(opts)]
    if not labels:
        return f"Your own answer: {text(fields, 'text')}" if not entries.picks(fields) else None
    return "; ".join([*labels, *([f"your words: {text(fields, 'text')}"] if text(fields, "text") else [])])


__all__ = ["Ledger"]
