"""Putting documents into a bid: add a file, propose its type, confirm type, number and date, place the speakers of a
call on a side, and the readiness gate before any token is spent (DECISIONS 7.8)."""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

from .. import playbooks
from ..domain.records import Rec, rec_list, sub, text
from ..domain.types import Json
from ..extract import classify
from ..read import form_of
from ..read.mupdf import page_count
from ..store import content_hash, safe_name
from . import labels
from .manifest import SIDES, Bid, BidDocument, Manifest, Speaker, stamp, valid_date
from .order import role
from .stored import stored_of

SETTABLE = ("doc_id", "label", "playbook", "issue_number", "issue_date", "previous", "confirmed", "speakers", "speakers_confirmed")


def _unique_doc_id(m: Manifest, file_name: str) -> str:
    stem = Path(file_name).stem.strip() or "document"
    taken = {d.doc_id for d in m.documents}
    doc_id, n = stem, 1
    while doc_id in taken:
        n += 1
        doc_id = f"{stem}-{n}"
    return doc_id


def add_document(bid: Bid, data: bytes, file_name: str) -> BidDocument:
    """Store an uploaded file and propose its type. Raises ValueError for a file already in the bid. The document ID is
    the file's name, made unique (-2, -3) among the bid's documents."""
    sha = content_hash(data)
    with bid.lock:
        m = bid.manifest()
        if any(d.sha256 == sha for d in m.documents):
            raise ValueError("this file is already in the bid")
        no = max((d.no for d in m.documents), default=0) + 1
        base = Path(file_name).name
        stored = f"{no}_{safe_name(base)}"
        bid.put_file(stored, data)
        proposed = classify.by_rules(base, data)
        issue_number = proposed.get("issue_number")
        issue_date = proposed.get("issue_date")
        doc = BidDocument(
            no, _unique_doc_id(m, base), stored, base, sha, page_count(data) if form_of(base, data) == "pdf" else 0,
            proposed, text(proposed, "playbook", "rfp"), issue_number if isinstance(issue_number, int) else None,
            issue_date if isinstance(issue_date, str) else None, added_at=stamp())
        doc.label = labels.default_label(doc, m.documents)
        m.documents.append(doc)
        bid.save(m)
        return doc


def remove_document(bid: Bid, no: int) -> None:
    with bid.lock:
        m = bid.manifest()
        d = m.find(no)
        if d.done:
            raise ValueError("an extracted document cannot be removed")
        m.documents.remove(d)
        bid.save(m)
        bid.paths.file(d.file).unlink(missing_ok=True)


# --- speakers ---------------------------------------------------------------------------


def call_info(doc: BidDocument) -> Rec:
    """The people who speak in a call, in order of first speech, from the voices the model found; none before."""
    names = list(dict.fromkeys((doc.voices or {}).values()))
    return {"speakers": [{"id": n, "name": n, "email": "", "title": "", "affiliation": "", "organisation": "", "note": ""}
                         for n in names]}


def propose_speakers(info: Mapping[str, Json], team: list[Rec], b_fact_texts: list[str], *,
                     model: Mapping[str, Json] | None = None) -> list[Speaker]:
    """A side for each speaker of a call. The team list wins; then the model's answer when it names the buyer, us or
    another party; then the buyer's facts. `side` (what the user confirms) is left empty. `model` is
    `extract.speakers.by_model`'s answer, by speaker id."""
    ours = {text(t, "name").strip().casefold() for t in team} - {""}
    out: list[Speaker] = []
    for s in rec_list(info.get("speakers")):
        name = text(s, "name").strip()
        sid = text(s, "id") or name
        said = sub(model or {}, sid)
        proposed, why = "unknown", "none"
        if name.casefold() in ours:
            proposed, why = "ours", "team list"
        elif text(said, "side") in ("buyer", "ours", "other"):
            proposed, why = text(said, "side"), f"model: {text(said, 'reason')}".rstrip(": ")
        elif name and any(re.search(rf"(?<!\w){re.escape(name)}(?!\w)", t, re.I) for t in b_fact_texts):
            proposed, why = "buyer", "B fact"
        out.append(Speaker(sid, name, "", proposed, why, text(said, "organisation") or text(s, "organisation"),
                           text(s, "title"), text(s, "note"), text(said, "acts_for")))
    return out


def b_fact_texts(bid: Bid, m: Manifest) -> list[str]:
    """The texts of the B facts of the extracted base documents: where the buyer's people are named."""
    out: list[str] = []
    for d in m.documents:
        stored = stored_of(bid.layout, d) if d.result and role(d) == "base" else None
        if stored is not None:
            out += [text(f, "text") for f in stored.facts() if f.get("category") == "B"]
    return out


def _propose(bid: Bid, m: Manifest, doc: BidDocument) -> list[Speaker]:
    """The speakers of a call with their proposed sides; a side already chosen is kept."""
    have = {s.id: s.side for s in doc.speakers}
    out = propose_speakers(call_info(doc), m.team, b_fact_texts(bid, m), model=doc.speakers_model)
    for s in out:
        s.side = have.get(s.id, "")
    return out


def set_voices(bid: Bid, no: int, voices: dict[str, str], *, prompt: str = "") -> BidDocument:
    """Keep who speaks each unit (`{unit ID: name}`) and propose the speakers again. Does nothing once the speakers are
    confirmed or the document is extracted."""
    def go(m: Manifest, d: BidDocument) -> None:
        if d.speakers_confirmed or d.done:
            return
        d.voices = dict(voices)
        d.speakers = _propose(bid, m, d)
        if prompt:
            d.prompts["who"] = prompt

    return bid.change(no, go)


def refresh_speakers(bid: Bid, no: int) -> BidDocument:
    """Propose the speakers' sides again (the team list or the buyer's facts may have changed). Does nothing once the
    speakers are confirmed."""
    def go(m: Manifest, d: BidDocument) -> None:
        if not d.speakers_confirmed and playbooks.load(d.playbook).spoken:
            d.speakers = _propose(bid, m, d)

    return bid.change(no, go)


def set_speaker_model(bid: Bid, no: int, answer: Rec, *, prompt: str = "") -> BidDocument:
    """Keep the model's answer about who is on which side and propose the sides again with it. Does nothing once the
    speakers are confirmed or the document is extracted."""
    def go(m: Manifest, d: BidDocument) -> None:
        if d.speakers_confirmed or d.result or not playbooks.load(d.playbook).spoken:
            return
        d.speakers_model = answer
        d.speakers = _propose(bid, m, d)
        if prompt:
            d.prompts["speakers"] = prompt

    return bid.change(no, go)


def speakers_context(bid: Bid, no: int) -> Rec:
    """What the model is told about the bid when it places a call's speakers: the bid's name, the team, phrases from
    the buyer's facts (at most 20) and the file names of the other documents."""
    m = bid.manifest()
    buyer = [" ".join(t.split())[:160] for t in b_fact_texts(bid, m)[:20]]
    return {"bid_name": m.name, "team": [text(t, "name") for t in m.team], "buyer_names": [*buyer],
            "other_documents": [d.file_name for d in m.documents if d.no != no]}


def set_proposal(bid: Bid, no: int, proposed: Rec, *, prompt: str = "") -> BidDocument:
    """Replace the proposal of a document the user has not confirmed yet (the model's CLASSIFY answer after the rules')
    and take its type, number and date as the document's own. Does nothing once the document is confirmed or extracted."""
    def go(m: Manifest, d: BidDocument) -> None:
        if d.confirmed or d.done:
            return
        number, date, auto = proposed.get("issue_number"), proposed.get("issue_date"), labels.is_default(d, m.documents)
        d.proposed, d.playbook = proposed, text(proposed, "playbook", d.playbook)
        d.prompts.update({"classify": prompt} if prompt else {})
        d.issue_number, d.issue_date = number if isinstance(number, int) else None, date if isinstance(date, str) else None
        d.label = labels.default_label(d, m.documents) if auto else d.label
        if playbooks.load(d.playbook).spoken and not d.speakers:
            d.speakers = _propose(bid, m, d)

    return bid.change(no, go)


# --- what the user may change -----------------------------------------------------------


def _check_playbook(fields: Mapping[str, Json], d: BidDocument) -> None:
    new = fields.get("playbook")
    if "playbook" in fields and new != d.playbook:
        if new not in playbooks.names():
            raise ValueError(f"no playbook named {new!r}")
        if d.done:
            raise ValueError("an extracted document cannot change its type")


def _check_doc_id(fields: Mapping[str, Json], m: Manifest, d: BidDocument) -> None:
    if "doc_id" not in fields or fields["doc_id"] == d.doc_id:
        return
    new = str(fields["doc_id"]).strip()
    if not new:
        raise ValueError("the document ID cannot be empty")
    if d.done:
        raise ValueError("an extracted document cannot change its ID")
    if any(o.doc_id == new for o in m.documents if o.no != d.no):
        raise ValueError(f"another document of the bid has the ID {new!r}")


def _label_plan(fields: Mapping[str, Json], m: Manifest, d: BidDocument) -> str:
    """The label after the change: the one the user typed (one line, unique among the documents), "" when the document has
    the label the server proposed (it is proposed again for the new type, number and date), else the label it has."""
    if "label" not in fields:
        return "" if labels.is_default(d, m.documents) else d.label
    new = labels.clean(fields["label"])
    if any(o.label == new for o in m.documents if o.no != d.no):
        raise ValueError(f"another document of the bid has the label {new!r}")
    return new


def _checked_number(value: Json) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, str) and value.strip().isdigit():
        return int(value)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("the issue number must be a whole number")
    return value


def _checked_date(value: Json) -> str | None:
    if value in (None, ""):
        return None
    if not (isinstance(value, str) and valid_date(value)):
        raise ValueError("the issue date must be YYYY-MM-DD")
    return value


def _checked_previous(value: Json, m: Manifest, d: BidDocument) -> str | None:
    if value is None:
        return None
    if not any(o.doc_id == value and o.no != d.no for o in m.documents):
        raise ValueError("the previous version must be another document of the bid")
    return str(value)


def _set_speakers(fields: Mapping[str, Json], d: BidDocument) -> None:
    given_all = fields.get("speakers")
    for given in rec_list(given_all):
        s = next((s for s in d.speakers if given.get("id") == s.id or given.get("name") == s.name), None)
        if s is None:
            raise ValueError(f"no speaker {given.get('id') or given.get('name')!r} in this document")
        if given.get("side") not in SIDES:
            raise ValueError(f"a side is one of {', '.join(SIDES)}")
        s.side = text(given, "side")
        if "acts_for" in given:
            if given["acts_for"] not in ("buyer", "ours", ""):
                raise ValueError("acts_for is buyer, ours or empty")
            s.acts_for = text(given, "acts_for")


class _Edit:
    """One change the user makes to a document, applied to the manifest under the bid's lock."""

    def __init__(self, bid: Bid, fields: Mapping[str, Json]) -> None:
        self.bid, self.fields = bid, fields

    def __call__(self, m: Manifest, d: BidDocument) -> None:
        fields = self.fields
        _check_playbook(fields, d)
        _check_doc_id(fields, m, d)
        number = _checked_number(fields["issue_number"]) if "issue_number" in fields else d.issue_number
        date = _checked_date(fields["issue_date"]) if "issue_date" in fields else d.issue_date
        previous = _checked_previous(fields["previous"], m, d) if "previous" in fields else d.previous
        if ("speakers" in fields or "speakers_confirmed" in fields) and d.done:
            raise ValueError("the speakers of an extracted document cannot change")
        plan = _label_plan(fields, m, d)
        _apply(fields, d, number=number, date=date, previous=previous)
        d.label = plan or labels.default_label(d, m.documents)
        self._settle(m, d)

    def _settle(self, m: Manifest, d: BidDocument) -> None:
        if playbooks.load(d.playbook).spoken and not d.speakers:
            d.speakers = _propose(self.bid, m, d)
        if d.status in ("uploaded", "confirmed", "failed"):
            d.status = "confirmed" if d.confirmed else "uploaded"


def update_document(bid: Bid, no: int, **fields: Json) -> BidDocument:
    """Change what the user may set: doc_id, label, playbook, issue_number, issue_date, previous, confirmed, speakers (a list of
    {id or name, side}), speakers_confirmed. Raises ValueError for a value that is not allowed."""
    unknown = set(fields) - set(SETTABLE)
    if unknown:
        raise ValueError(f"cannot set {', '.join(sorted(unknown))}")
    return bid.change(no, _Edit(bid, fields))


def _apply(fields: Mapping[str, Json], d: BidDocument, *, number: int | None, date: str | None, previous: str | None) -> None:
    if "doc_id" in fields:
        d.doc_id = str(fields["doc_id"]).strip()
    if "playbook" in fields:
        d.playbook = str(fields["playbook"])
    d.issue_number, d.issue_date, d.previous = number, date, previous
    if "confirmed" in fields:
        d.confirmed = bool(fields["confirmed"])
    if "speakers_confirmed" in fields:
        d.speakers_confirmed = bool(fields["speakers_confirmed"])
    _set_speakers(fields, d)


def _missing_speakers(doc: BidDocument) -> list[str]:
    missing = []
    if doc.voices is None:
        missing.append("speakers not read yet")
    elif not doc.speakers_confirmed:
        missing.append("speakers not confirmed")
    if any(s.side not in SIDES for s in doc.speakers):
        missing.append("a speaker has no side")
    return missing


def ready(doc: BidDocument) -> list[str]:
    """What is still missing before the document may be extracted; empty when it may."""
    if not doc.confirmed or doc.playbook not in playbooks.names():
        return ["type not confirmed"]
    pb = playbooks.load(doc.playbook)
    missing = []
    if pb.role in ("change", "context") and not doc.issue_date:
        missing.append("issue date missing")
    if pb.role == "change" and not doc.issue_number:
        missing.append("issue number missing")
    if pb.spoken:
        missing += _missing_speakers(doc)
    if pb.name == "reissued-rfp" and not doc.previous:
        missing.append("previous version not chosen")
    return missing
