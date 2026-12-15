"""Reading a bid: for each confirmed document, read the file, give each unit of a call its speaker and side, extract (or
re-extract a reissue against its previous version), RELATE it against the earlier documents of every type, and store the result;
then GROUP across the bid, the pair check, RULES (our plans against the buyer's rules) and the build.

RELATE is asked again every time for the units an earlier answer left unanswered, and for a document whose earlier
documents changed (one was added that sorts before it); there is no separate command for it.

The model is passed in. A failed document is marked `failed` in the manifest with its message and does not stop the others.
"""

from __future__ import annotations

import asyncio
import dataclasses
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass

from .. import company, playbooks
from ..domain.records import Rec, as_list, items, strs, sub, text
from ..domain.types import Json
from ..domain.units import Document, Tagged
from ..extract import VERSION, Config, Job, Result, speakers
from ..extract import extract as extract_facts
from ..extract import facts as _facts
from ..extract.pictures import PictureReader, PictureReport
from ..llm import CallLog, DecisionsClient, LLMClient
from ..read import read_bytes, tag, with_roles
from ..store import ResultKey, ResultStore, StoredResult, read_json_or, unit_rows, version_of, write_json
from . import group as group_mod
from . import breaches, intake, pairs, policy, reissue, relate, suggest
from .build import build, counts
from .levels import apply_levels, with_said_by, with_voices
from .manifest import Bid, BidDocument, Manifest
from .roles import PurposeReader, Roles
from .order import authority, issue_order
from .steps import Listener, StepEvent
from .stored import Stored, stored_of, used_elsewhere

@dataclass(frozen=True)
class Options:
    """What a reading may be told besides the model: the number of votes, a step listener, a call log."""

    votes: int | None = None
    cfg: Config | None = None
    on_step: Listener | None = None
    log: CallLog | None = None
    pictures: PictureReader | None = None  # reads each picture unit (DECISIONS 1.15); None (tests) leaves them unread
    purposes: PurposeReader | None = None  # asks what each block of a buyer's base document is for (DECISIONS 9.42); None (tests) asks nothing
    model: str = ""
    briefs: Callable[[], list[Rec]] | None = None  # the open conflicts of the built bid as SUGGEST is shown them (the ledger's `open_briefs`); None (tests, the CLI) suggests nothing
    after_build: Callable[[], Awaitable[None]] | None = None  # runs when the bid's facts are built (what a later document changed is applied, the Overview laid out)


def config_for(pb: playbooks.Playbook, opts: Options) -> Config:
    """The extraction settings of one document: the caller's (or the defaults) with the votes the caller asked for, else
    the playbook's."""
    base = opts.cfg or Config(votes=pb.votes)
    return dataclasses.replace(base, votes=opts.votes or (opts.cfg.votes if opts.cfg else pb.votes))


# --- the voices and sides of a call ---------------------------------------------------------


async def read_voices(bid: Bid, no: int, client: LLMClient) -> BidDocument | None:
    """Find who speaks each line of document `no` and keep it on the document, which proposes the speakers. The document
    afterwards, or None when the model did not answer."""
    d = bid.document(no)
    tagged = tag(await asyncio.to_thread(read_bytes, bid.data(d), d.file_name, d.doc_id))
    voices = await speakers.find_voices(tagged, client)
    return None if voices is None else intake.set_voices(bid, no, voices, prompt=speakers.who_prompt())


async def suggest_speakers(bid: Bid, no: int, client: LLMClient) -> BidDocument | None:
    """Ask the model which side each speaker of document `no` is on and keep its answer on the document. The document
    afterwards, or None when the model did not answer."""
    d = bid.document(no)
    info = intake.call_info(d)
    if not info["speakers"]:
        return None
    tagged = tag(await asyncio.to_thread(read_bytes, bid.data(d), d.file_name, d.doc_id))
    said = d.voices or {}
    units = [dataclasses.replace(u, speaker=said.get(u.id, "")) for u in tagged.anchors.values()]
    answer = await speakers.by_model(info, speakers.opening_text(units), intake.speakers_context(bid, no), client=client)
    return None if answer is None else intake.set_speaker_model(bid, no, {k: dict(v) for k, v in answer.items()},
                                                               prompt=speakers.speakers_prompt())


# --- what a document is read against ------------------------------------------------------


def earlier_documents(bid: Bid, m: Manifest, doc: BidDocument) -> list[relate.Earlier]:
    """The documents RELATE reads `doc` against: every document before it in issue order that is extracted and whose
    units were stored, whatever its type: the buyer's, a call or the notes. Each pair of documents is so compared once,
    the later against the earlier. A reissue is not read against the version it replaces."""
    out = []
    for e in issue_order(m):
        if e.no == doc.no:
            break
        if e.doc_id == doc.previous:
            continue
        s = stored_of(bid.layout, e)
        tagged = s.tagged() if s is not None else None
        if s is not None and tagged is not None:
            out.append(relate.Earlier(e.no, tagged, s.facts()))
    return out


def holds_section_refs(m: Manifest, doc: BidDocument, pb: playbooks.Playbook) -> bool:
    """Whether a reference to a section that `doc` does not have is held for the bid stage instead of made a Q fact: on
    an addendum, and on any buyer document issued after another (an RFP's attachments sent as their own file point at
    the RFP). Decided by the manifest, not by what is read yet: a reference held before its target is read is settled
    when RELATE runs again."""
    if "RELATE" not in pb.calls:
        return False
    if pb.role != "base":
        return True
    before = []
    for e in issue_order(m):
        if e.no == doc.no:
            break
        before.append(e)
    return any(authority(e) == "buyer" and e.doc_id != doc.previous for e in before)


def known_keys(bid: Bid, no: int) -> dict[str, str]:
    """The keys the bid's other extracted documents gave their facts, each with the first value it was given: a new
    document is asked to name the same value by the same key."""
    out: dict[str, str] = {}
    m = bid.manifest()
    for d in issue_order(m):
        s = stored_of(bid.layout, d) if d.no != no else None
        for f in s.facts() if s is not None else []:
            if text(f, "key") and text(f, "value"):
                out.setdefault(text(f, "key"), text(f, "value"))
    return out


def earlier_files(bid: Bid, m: Manifest, doc: BidDocument) -> Rec:
    """The documents RELATE reads `doc` against now, each with the SHA-256 of its file: an answer made against other files
    (another bid's documents of the same names) is stale."""
    shas = {x.doc_id: x.sha256 for x in m.documents}
    return {e.doc.doc_id: shas.get(e.doc.doc_id, "") for e in earlier_documents(bid, m, doc)}


def _stale(rel: Rec, want: Rec) -> bool:
    files = rel.get("against_sha256")
    if isinstance(files, dict):
        return files != want
    have = rel.get("against")  # stored before the files were kept: compared by document ID, as then
    return not isinstance(have, list) or set(strs({"v": have}, "v")) != set(want)


def needs_relate(bid: Bid, m: Manifest | None = None) -> list[int]:
    """The numbers of the extracted documents whose stored RELATE answers were made against other documents, or other
    files of the same names, than the documents now before them in the bid, of any type (a document was added that sorts
    before them)."""
    m = m or bid.manifest()
    out = []
    for d in m.documents:
        s = stored_of(bid.layout, d)
        if s is None or "RELATE" not in playbooks.load(d.playbook).calls:
            continue
        if _stale(s.relations(), earlier_files(bid, m, d)):
            out.append(d.no)
    return out


def incomplete_relations(bid: Bid, m: Manifest | None = None) -> dict[int, list[str]]:
    """Document number -> the unit IDs whose stored RELATE answer is missing. Documents with none are left out."""
    m = m or bid.manifest()
    out: dict[int, list[str]] = {}
    for d in m.documents:
        s = stored_of(bid.layout, d)
        left = strs(s.relations(), "incomplete") if s is not None else []
        if left:
            out[d.no] = left
    return out


def _with_held_q(rel: Rec, tagged: Tagged, facts: list[Rec], *, report: Rec, pb: playbooks.Playbook) -> list[Rec]:
    """The facts without the Q facts an earlier RELATE run made for held references, plus the ones this answer needs; the
    report's counts follow."""
    dropped = {text(f, "fact_id") for f in facts if f.get("from_held")}
    kept = [f for f in facts if not f.get("from_held")]
    for f in kept:
        if dropped & set(strs(f, "conflicts")):
            f["conflicts"] = [c for c in strs(f, "conflicts") if c not in dropped]
            if not f["conflicts"] and f.get("status") == "conflict":
                f["status"] = "valid"
    for q in relate.q_records(rel, tagged, deal_id=text(report, "deal_id"), run_id=text(report, "run_id")):
        apply_levels(q, pb)
        kept.append(q)
    _facts.mark_conflicts(kept)
    report.update(counts(kept))
    return kept


# --- one document -------------------------------------------------------------------------


class Reader:
    """Reads the documents of one bid with one model."""

    def __init__(self, bid: Bid, client: LLMClient, store: ResultStore, *, opts: Options | None = None) -> None:
        self.bid, self.client, self.store, self.opts = bid, client, store, opts or Options()
        self._picture_reports: dict[int, PictureReport] = {}

    def _say(self, no: int, step: str, status: str, *, detail: str = "") -> None:
        if self.opts.on_step:
            self.opts.on_step(StepEvent(no, step, status, detail))

    def _mark(self, no: int, **fields: str) -> None:
        def go(_m: Manifest, d: BidDocument) -> None:
            for k, v in fields.items():
                setattr(d, k, v)

        self.bid.change(no, go)

    async def _relate(self, d: BidDocument, pb: playbooks.Playbook, tagged: Tagged, *, refs: Sequence[str],
                      held: Sequence[Rec], only: Sequence[str] | None = None, stored: Rec | None = None) -> Rec:
        """RELATE for one document against the earlier documents now in the bid, of every type."""
        m = self.bid.manifest()
        earlier = earlier_documents(self.bid, m, d)
        buyer = {e.no for e in m.documents if authority(e) == "buyer"}
        settled = relate.settle_held(held, [e for e in earlier if e.no in buyer])
        job = relate.Relating(tagged, d.no, pb, earlier, refs, settled, only, stored)
        out = await relate.relate(job, self.client, config_for(pb, self.opts))
        out["against_sha256"] = earlier_files(self.bid, m, d)
        return out

    def _previous(self, d: BidDocument, pb: playbooks.Playbook) -> Stored | None:
        """The stored result of the version a reissued RFP replaces; None for any other document, or when that version
        is not extracted."""
        if pb.name != "reissued-rfp" or not d.previous:
            return None
        old = next((o for o in self.bid.manifest().documents if o.doc_id == d.previous), None)
        return stored_of(self.bid.layout, old) if old is not None else None

    async def _read(self, d: BidDocument, pb: playbooks.Playbook) -> Tagged:
        data = self.bid.data(d)
        document = await asyncio.to_thread(read_bytes, data, d.file_name, d.doc_id)
        document = await self._read_pictures(d, document, data)
        tagged = tag(document)
        return with_voices(tagged, d.voices, d.speakers) if pb.spoken else tagged

    async def _read_pictures(self, d: BidDocument, document: Document, data: bytes) -> Document:
        """The document with its pictures read, when there is a reader and a picture; as it is otherwise."""
        reader = self.opts.pictures
        if reader is None or not any(u.kind == "picture" for u in document.units):
            return document
        self._say(d.no, "cut", "running", detail="reading the pictures")
        document, report = await reader.read(document, data, d.file_name)
        self._picture_reports[d.no] = report
        return document

    async def _roles(self, d: BidDocument, pb: playbooks.Playbook, tagged: Tagged) -> Roles | None:
        """What each block of a buyer's base document is for, asked once before it is labelled; None for any other document,
        when no reader of purposes was given, or when the call fails (the document is then read without purposes)."""
        if self.opts.purposes is None or pb.authority != "buyer" or pb.role != "base":
            return None
        self._say(d.no, "roles", "running")
        try:
            roles = await self.opts.purposes(self.bid, d, tagged)
        except Exception as e:  # never fails the reading
            self._say(d.no, "roles", "failed", detail=f"read without purposes: {e}")
            return None
        self._say(d.no, "roles", "done", detail=roles.summary)
        return roles

    def _keep_roles(self, d: BidDocument, roles: Roles | None, result_id: str) -> None:
        """Store the purposes where the matrix keeps them, for the result just stored."""
        if roles is None:
            return
        try:
            roles.keep(result_id)
        except Exception as e:  # the reading is stored; the matrix asks again when it is drafted
            self._say(d.no, "roles", "failed", detail=f"not kept: {e}")

    async def _extract(self, d: BidDocument, pb: playbooks.Playbook, tagged: Tagged) -> Result:
        deal, cfg = self.bid.manifest().deal_id, config_for(pb, self.opts)
        before = self._previous(d, pb)
        if before is not None:  # a reissued RFP: units that align to the previous version keep its votes
            return await reissue.extract(tagged, before, pb, client=self.client,
                                         job=Job(deal, cfg, log=self.opts.log, model=self.opts.model))
        job = Job(deal, cfg, known_keys=known_keys(self.bid, d.no), hold_section_refs=holds_section_refs(self.bid.manifest(), d, pb),
                  log=self.opts.log, model=self.opts.model)
        return await extract_facts(tagged, pb, self.client, job=job)

    def _save(self, d: BidDocument, pb: playbooks.Playbook, tagged: Tagged, *, result: Result, rel: Rec | None) -> StoredResult:
        documents: dict[str, Json] = {"units": unit_rows(tagged), "labels": as_list(result.labels),
                                      "facts": as_list(result.facts), "report": result.report}
        if rel is not None:
            documents["relations"] = rel
        if result.alignment:
            documents["alignment"] = result.alignment
        meta: dict[str, Json] = {"deal_id": text(result.report, "deal_id"), "run_id": result.run_id, "facts": len(result.facts),
                                 "pages": tagged.pages, "playbook": pb.key}
        if result.prompts:
            meta["prompts"] = dict(result.prompts)
        if result.carried_prompts:
            meta["carried_prompts"] = {k: [*v] for k, v in result.carried_prompts.items()}
        key = ResultKey(d.doc_id, d.sha256, version_of(VERSION, pb.key))
        return self.store.save(key, meta=meta, documents=documents, source=(d.file_name, self.bid.data(d)))

    async def extract(self, no: int, *, fresh: bool = False) -> StoredResult:
        """Read one confirmed document and store its result. A stored result for the same content, playbook and document
        ID is reused without a model call, unless `fresh` asks for a new one (stored beside the old). On an error the
        manifest says `failed` with the message, and it is raised."""
        d = self.bid.document(no)
        pb = playbooks.load(d.playbook)
        missing = intake.ready(d)
        if missing:
            raise ValueError(f"document {no} is not ready: {', '.join(missing)}")
        try:
            key = ResultKey(d.doc_id, d.sha256, version_of(VERSION, pb.key))
            found = None if fresh else self.store.find(key)
            if found is None:
                found = await self._fresh(d, pb)
            else:
                self._say(no, "extract", "reused", detail="stored result")
            self._mark(no, result=found.result_id, status="extracted", error="")
            return found
        except BaseException as e:
            self._mark(no, status="failed", error=str(e) or type(e).__name__)
            self._say(no, "extract", "failed", detail=str(e))
            raise

    async def _fresh(self, d: BidDocument, pb: playbooks.Playbook) -> StoredResult:
        no = d.no
        self._mark(no, status="extracting", error="")
        self._say(no, "cut", "running")
        tagged = await self._read(d, pb)
        if not tagged.anchors:
            raise ValueError("the document has no text")
        pictures = self._picture_reports.pop(no, None)
        seen = f", {pictures.pictures} pictures ({pictures.read} read, {pictures.reused} reused)" if pictures else ""
        self._say(no, "cut", "done", detail=f"{len(tagged.anchors)} units{seen}")
        roles = await self._roles(d, pb, tagged)
        self._say(no, "extract", "running")
        result = await self._extract(d, pb, with_roles(tagged, roles.lines) if roles is not None else tagged)
        if self.opts.model:
            result.report["model"] = self.opts.model
        if pictures is not None:
            result.report["pictures"] = dataclasses.asdict(pictures)
        if roles is not None:
            result.report["roles"] = roles.summary
        for r in result.facts:
            apply_levels(r, pb)
            if pb.spoken:
                with_said_by(r)
        self._say(no, "extract", "done", detail=f"{len(result.facts)} facts")
        rel = None
        if "RELATE" in pb.calls:
            self._say(no, "relate", "running")
            rel = await self._relate(d, pb, tagged, refs=result.section_units, held=result.held_refs)
            result.report["relate_calls"] = rel.pop("calls")
            result.facts = _with_held_q(rel, tagged, result.facts, report=result.report, pb=pb)
            self._say(no, "relate", "done", detail=f"{len(items(rel, 'units'))} units, {len(items(rel, 'incomplete'))} left out")
        self._say(no, "save", "running")
        saved = self._save(d, pb, tagged, result=result, rel=rel)
        self._keep_roles(d, roles, saved.result_id)
        self._say(no, "save", "done")
        return saved

    def _keep_related(self, d: BidDocument, found: Stored, *, facts: list[Rec], report: Rec, rel: Rec) -> None:
        """Store what RELATE answered again. A result another bid also names is left as it is: this bid gets its own copy
        with the new answers (a new result, which its manifest then names), so one bid's documents never change another's."""
        meta = read_json_or(found.paths.meta, {})
        head: Rec = meta if isinstance(meta, dict) else {}
        if not used_elsewhere(self.bid, d):
            write_json(found.paths.facts, as_list(facts))
            write_json(found.paths.report, report)
            write_json(found.paths.relations, rel)
            write_json(found.paths.meta, {**head, "facts": len(facts)})
            return
        documents: dict[str, Json] = {"units": as_list(found.unit_rows()), "labels": as_list(found.labels()),
                                      "facts": as_list(facts), "report": report, "relations": rel}
        if found.alignment():
            documents["alignment"] = found.alignment()
        key = ResultKey(d.doc_id, d.sha256, text(head, "version"))
        saved = self.store.save(key, meta={**head, "facts": len(facts), "copied_from": d.result}, documents=documents,
                                source=(d.file_name, self.bid.data(d)))
        self._mark(d.no, result=saved.result_id)

    async def relate_again(self, no: int, *, only_incomplete: bool = False) -> None:
        """Run RELATE again for an extracted document and rewrite its `relations.json`, its Q facts for held references and
        the report's `relate_calls`. The labels, statements and checks are kept. With `only_incomplete`, only the units the
        stored answer left unanswered are asked, and the other answers are kept."""
        d = self.bid.document(no)
        pb = playbooks.load(d.playbook)
        found = stored_of(self.bid.layout, d)
        if found is None or "RELATE" not in pb.calls:
            raise ValueError(f"document {no} is not extracted or does not use RELATE")
        tagged = found.tagged()
        if tagged is None:
            raise ValueError(f"document {no} has no stored units to relate")
        old, report = found.relations(), found.report()
        facts = found.facts()
        self._say(no, "relate", "running")
        only = strs(old, "incomplete") if only_incomplete else None
        rel = await self._relate(d, pb, tagged, refs=strs(old, "ref_units"), held=[h for h in items(old, "held_refs") if isinstance(h, dict)],
                                 only=only, stored=old if only_incomplete else None)
        calls = rel.pop("calls")
        report["relate_calls"] = [*items(report, "relate_calls"), *(calls if isinstance(calls, list) else [])] if only_incomplete else calls
        facts = _with_held_q(rel, tagged, facts, report=report, pb=pb)
        self._keep_related(d, found, facts=facts, report=report, rel=rel)
        self._say(no, "relate", "done", detail=f"{len(only or [])} units asked again" if only_incomplete
                  else f"{len(items(rel, 'units'))} units, {len(items(rel, 'incomplete'))} left out")

    async def run(self, decisions: DecisionsClient | None) -> tuple[int, list[str]]:
        """Read every confirmed document in issue order, ask RELATE again where documents were added before others and for
        the units left unanswered, then GROUP, the pair check, RULES and the fact list. Returns the number of facts and the
        failures (`d<no>: message`)."""
        m = self.bid.manifest()
        todo = [d for d in issue_order(m) if d.confirmed and not d.result]
        skipped = [d for d in m.documents if not d.confirmed and not d.result]
        self._say(0, "plan", "done", detail="reading " + (", ".join(f"d{d.no}" for d in todo) or "nothing new") + (
            "; skipped, not confirmed: " + ", ".join(f"d{d.no} {d.file_name}" for d in skipped) if skipped else ""))
        failed: list[str] = []
        tried: set[int] = set()
        for d in todo:
            try:
                await self.extract(d.no)
            except Exception as e:  # marked failed in the manifest; the others go on
                failed.append(f"d{d.no}: {e}")
                continue
            await self._again(tried, failed)
        await self._again(tried, failed)
        for no in incomplete_relations(self.bid):  # units RELATE gave no usable answer for
            await self._try_relate(no, failed, only_incomplete=True)
        facts = await settle(self.bid, self.client, decisions, say=self.opts.on_step, briefs=self.opts.briefs)
        if facts and self.opts.after_build is not None:
            await self._summarise(self.opts.after_build)
        return len(facts), failed

    async def _summarise(self, after_build: Callable[[], Awaitable[None]]) -> None:
        """Whatever follows the built facts (the step `summaries`: document changes applied, the Overview laid out): its failure never fails the reading."""
        self._say(0, "summaries", "running")
        try:
            await after_build()
        except Exception as e:  # the facts are built and stored; the cards can be written by hand
            self._say(0, "summaries", "failed", detail=str(e))
            return
        self._say(0, "summaries", "done")

    async def _again(self, tried: set[int], failed: list[str]) -> None:
        for no in needs_relate(self.bid):
            if no not in tried:
                tried.add(no)
                await self._try_relate(no, failed)

    async def _try_relate(self, no: int, failed: list[str], *, only_incomplete: bool = False) -> None:
        try:
            await self.relate_again(no, only_incomplete=only_incomplete)
        except Exception as e:
            self._say(no, "relate", "failed", detail=str(e))
            failed.append(f"d{no}: {e}")


async def settle(bid: Bid, client: LLMClient | None, decisions: DecisionsClient | None, *,
                 say: Listener | None = None, briefs: Callable[[], list[Rec]] | None = None) -> list[Rec]:
    """Run the bid-level model calls, store what they answer, and build the fact list again. GROUP runs over the bid's
    facts (a category already answered for the same facts is not asked again), then the pair check over the pairs code lists
    (a pair already answered is not asked again; one that was skipped is). With no client or no checker that part is not
    run (every pair is recorded as skipped). Then RULES: our plans against the buyer's rules, whichever came first (asked
    again only when the plans or the rules change). Steps are reported as document 0, steps `group`, `pairs`, `rules`, `policy` (the buyer's terms and
    our plans against the company's rules), `build` and `suggest` (answers to suggest for the open conflicts `briefs` gives; not run without it)."""
    def tell(step: str, status: str, detail: str = "") -> None:
        if say:
            say(StepEvent(0, step, status, detail))

    facts = build(bid)
    if not facts:
        return []
    tell("group", "running")
    stored = read_json_or(bid.paths.groups, {})
    report = await group_mod.group_bid(facts, bid.bid_id, client, stored=stored if isinstance(stored, dict) else {})
    with bid.lock:
        write_json(bid.paths.groups, report)
    tell("group", "done", f"{len(items(report, 'asked'))} categories asked")
    facts = build(bid)  # with the groups: the pairs start from the ones whose values differ
    tell("pairs", "running")
    found = pairs.pairs(facts)
    old = read_json_or(bid.paths.pairs, {})
    answers = await pairs.check_pairs(found, facts, decisions, stored=old if isinstance(old, dict) else {})
    with bid.lock:
        write_json(bid.paths.pairs, answers)
    answered = sum(1 for p in found if not sub(answers, p.id).get("skipped"))
    tell("pairs", "done", f"{answered} of {len(found)} pairs answered")
    tell("rules", "running")
    old = read_json_or(bid.paths.breaches, {})
    checked = await breaches.check_rules(facts, client, stored=old if isinstance(old, dict) else {})
    with bid.lock:
        write_json(bid.paths.breaches, checked)
    tell("rules", "done", f"{len(items(checked, 'breaks'))} plans break a rule" + ("" if checked.get("asked") else " (stored)"))
    tell("policy", "running")
    kept = read_json_or(bid.paths.policy, {})
    ruled = await policy.check_policy(facts, company.RuleBook(bid.layout).view().rules, client, stored=kept if isinstance(kept, dict) else {})
    with bid.lock:
        write_json(bid.paths.policy, ruled)
    tell("policy", "done", f"{len(items(ruled, 'breaks'))} company-rule exceptions" + ("" if ruled.get("asked") else " (stored)"))
    tell("build", "running")
    facts = build(bid)
    tell("build", "done", f"{len(facts)} facts")
    if briefs is not None:
        await _suggest(bid, client, briefs, tell=tell)
    return facts


async def _suggest(bid: Bid, client: LLMClient | None, briefs: Callable[[], list[Rec]], *, tell: Callable[[str, str, str], None]) -> None:
    """SUGGEST over the open conflicts of the build just made (not the company-rule ones): the answers the team could give. A failure here
    leaves the stored suggestions and does not fail the reading."""
    tell("suggest", "running", "")
    try:
        open_now = briefs()
        kept = read_json_or(bid.paths.suggestions, {})
        made = await suggest.check_suggest(open_now, client, stored=kept if isinstance(kept, dict) else {})
        if made != kept:
            with bid.lock:
                write_json(bid.paths.suggestions, made)
    except Exception as e:
        tell("suggest", "failed", f"{type(e).__name__}: {e}")
        return
    tell("suggest", "done", f"{len(open_now)} open conflicts" + ("" if made.get("asked") else " (stored)"))


__all__ = ["Options", "Reader", "config_for", "earlier_documents", "earlier_files", "holds_section_refs", "incomplete_relations", "known_keys", "needs_relate",
           "read_voices", "settle", "suggest_speakers"]
