"""Every text the package sends to a model, assembled as it is sent, for the prompt snapshot (tests/test_prompt_snapshot.py).

`build()` returns `{"<area>/<name>": text}`. Each entry is one prompt in one variant: a branch of the code that changes the
words (keys on or off, a playbook's flags, a picture with alt text or none) gets its own entry. Calls whose text is built
inline are run against a scripted client and their requests recorded. No model is called.

An entry whose text is exactly one markdown file of the package, or one `## NAME` entry of one, is left out: the file in git is
that text, and `tests/foundation/test_templates.py` checks it. The assembled texts are pinned.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

import fact_extractor
from fact_extractor import playbooks
from fact_extractor.bid import breaches, group, pairs, policy, relate, suggest
from fact_extractor.chat import card_new_facts
from fact_extractor.chat import plan as chat_plan
from fact_extractor.chat import breakdown, planprompts, prompt, tooltext, tools, winners
from fact_extractor.chat.history import cache_key
from fact_extractor.chat.judge import Judge
from fact_extractor.company.rules import Rule
from fact_extractor.domain.units import Document, Tagged, Unit
from fact_extractor.eval import annotate
from fact_extractor.extract import classify, label, pictures, speakers, state, xref
from fact_extractor.extract.check import CHECK_TASK
from fact_extractor.llm import Request, Scripted
from fact_extractor.matrix import blocks as m_blocks
from fact_extractor.matrix import crosswalk, places
from fact_extractor.matrix.model import Block, Part, Row
from fact_extractor.outline import texts as outline_texts
from fact_extractor.read import Heading, Page, Paragraph, cut_pages, tag
from fact_extractor.summaries import card_defs
from fact_extractor.summaries import table as w_table
from fact_extractor.summaries import writeup
from fact_extractor.summaries.fingerprint import Change
from fact_extractor.text.templates import fill

IDS = ["p1.1", "p1.2", "p1.3"]
KNOWN = {"proposal.due": "2027-03-03 17:00"}
FIXED_FOLDER = Path("/prompt-snapshot/bids/example")  # absolute and not a symlink: `cache_key` resolves it


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, indent=1)  # dict order kept: it reaches the model


def _run(coro):  # noqa: ANN001, ANN202
    return asyncio.run(coro)


def _request(r: Request) -> str:
    return f"SYSTEM\n{r.system}\n\nDOCUMENT\n{r.document}\n\nTASK\n{r.task}"


# --- reading ------------------------------------------------------------------------------------


def _reading(out: dict[str, str]) -> None:
    for pb in playbooks.all():
        out[f"playbooks/{pb.name}.system"] = pb.system()
        out[f"label/{pb.name}.keys"] = label.label_task(IDS, pb)
        out[f"label/{pb.name}.known"] = label.label_task(IDS, pb, known=KNOWN)
        out[f"label/{pb.name}.nokeys"] = label.label_task(IDS, pb, keys=False)
        out[f"state/{pb.name}"] = state.state_task(IDS, pb)
    out["label/mention-rules"] = label.mention_rules()
    out["check/task"] = CHECK_TASK
    out["xref/task"] = xref.TASK


def _calls_doc() -> Tagged:
    lines = [Paragraph.of(f"Jane Smith: line {n} of the call about the schedule.") for n in range(1, 91)]
    return tag(cut_pages("call-1", [Page(1, "1", [Heading("Call 24 July"), *lines])]))


def _classify_and_speakers(out: dict[str, str]) -> None:
    client = Scripted(default="rfp|-|-\n")
    _run(classify.by_model("rfp.pdf", "Request for proposals\nIssued 2027-01-05", client))
    out["classify/request"] = _request(client.requests[0])
    client = Scripted(default="END|0\n")
    _run(speakers.find_voices(_calls_doc(), client))
    for n, r in enumerate(client.requests, start=1):
        out[f"who/batch-{n}"] = _request(r)
    info = {"speakers": [{"id": "s1", "name": "Jane Smith", "organisation": "City of Springfield", "title": "Buyer",
                          "note": "", "email": "jane@springfield.gov"}]}
    for name, ctx in (("empty", {}), ("filled", {"bid_name": "Records", "team": ["Sam Lee"],
                                                   "buyer_names": ["City of Springfield"], "other_documents": ["rfp-1"]})):
        client = Scripted(default="END|0\n")
        _run(speakers.by_model(info, "Jane Smith: Hello.", ctx, client=client))
        out[f"speakers/{name}"] = _request(client.requests[0])


def _pictures(out: dict[str, str]) -> None:
    out["picture/system"] = pictures.SYSTEM
    out["picture/schema"] = _json(pictures.SCHEMA)
    plain = [Unit("p1.1", "sentence", "Before the picture.", 1, "1", "Scope"),
             Unit("p1.f1", "picture", "(picture)", 1, "1", "Scope"),
             Unit("p1.2", "sentence", "After the picture.", 1, "1", "Scope")]
    out["picture/task.context"] = pictures.task_for(plain, 1)
    alone = [Unit("p2.f1", "picture", "(picture: Site plan)", 2, "ii", "")]
    out["picture/task.alt"] = pictures.task_for(alone, 0)


# --- the bid ------------------------------------------------------------------------------------


def _tagged(doc_id: str, *rows: tuple[str, ...]) -> Tagged:
    """Rows are (id, kind, text) and, for a spoken unit, (id, kind, text, speaker, side)."""
    units = tuple(Unit(r[0], r[1], r[2], 1, "1", "", None, *r[3:]) for r in rows)  # type: ignore[arg-type]
    return tag(Document(doc_id, units, 1))


def _bid(out: dict[str, str]) -> None:
    for pb in playbooks.all():
        out[f"relate/system.{pb.name}"] = relate.system(pb.relations or relate.ALL_KINDS)
    out["relate/system.all"] = relate.system()
    rfp = _tagged("RFP", ("p1.h1", "heading", "3.15 Support"), ("p1.1", "sentence", "Proposals are due June 10, 2026."),
                  ("p1.2", "sentence", "Bidders must not contact staff other than the named officer."))
    add = _tagged("ADD1", ("p1.1", "sentence", "The proposal due date is changed to June 24, 2026."),
                  ("p1.2", "sentence", "Section 3.15 of the RFP is deleted."))
    facts = [{"fact_id": "f_due", "doc_id": "RFP", "category": "D", "text": "Proposals due June 10, 2026",
              "citations": [{"id": "p1.1"}]},
             {"fact_id": "f_rule", "doc_id": "RFP", "category": "X", "text": "No contact with staff but the officer",
              "citations": [{"id": "p1.2"}]}]
    for name, earlier_facts in (("rules", facts), ("norules", facts[:1])):
        client = Scripted(default="END|0\n")
        job = relate.Relating(add, 2, playbooks.load("change-addendum"), [relate.Earlier(1, rfp, earlier_facts)], refs=["p1.2"])
        _run(relate.relate(job, client))
        for n, r in enumerate(client.requests, start=1):
            out[f"relate/request.{name}.{n}"] = _request(r)
    call = _tagged("CALL", ("p1.1", "sentence", "We will send the report to the engineer.", "Tom Kessler", "buyer"),
                   ("p1.2", "sentence", "Agreed, the date moves to June 24.", "Ann Lee", "ours"),
                   ("p1.3", "sentence", "Noted.", "", "unknown"),
                   ("p1.4", "sentence", "The consultant will join us.", "Sam Park", "other-buyer"),
                   ("p1.5", "sentence", "We use another supplier.", "Jo Wu", "other"))
    client = Scripted(default="END|0\n")
    job = relate.Relating(call, 2, playbooks.load("call-transcript"), [relate.Earlier(1, rfp, facts)])
    _run(relate.relate(job, client))
    for n, r in enumerate(client.requests, start=1):
        out[f"relate/request.spoken.{n}"] = _request(r)
    out["rules/system"] = breaches.RULES_SYSTEM
    plan_facts = [{"fact_id": "f_p1", "doc_no": 2, "level": 3, "category": "ACTION", "text": "We will email the report to the engineer | direct",
                   "citations": [{"page_label": "4"}]},
                  {"fact_id": "f_p2", "doc_no": 2, "level": 4, "category": "ACTION", "text": "Send the draft early", "citations": []}]
    rule_facts = [{"fact_id": "f_r1", "doc_no": 1, "level": 1, "category": "X", "text": "Contact only the named officer",
                   "citations": [{"page_label": "12"}]}]
    out["rules/task"] = breaches.rules_task(plan_facts, rule_facts)
    out["policy/system"] = policy.POLICY_SYSTEM
    out["policy/task"] = policy.policy_task(
        [Rule("r1", "Price validity", "Prices are valid for at most 90 days. | no exceptions", "", True, True, "")],
        [{"fact_id": "f_b1", "doc_no": 1, "level": 1, "category": "C", "text": "Prices must hold for 12 months | firm",
          "citations": [{"page_label": "7"}]}, plan_facts[0]])
    out["suggest/system"] = suggest.SUGGEST_SYSTEM
    out["suggest/task"] = suggest.suggest_task([
        {"id": "d:1", "question": "Which of these should stand?", "title": "Two values", "description": "One says 30, the other 45.",
         "sources": [{"doc_label": "Doc A", "section": "Terms", "page": "3", "text": "Notice is 30 days.", "said": ""},
                     {"doc_label": "Doc B", "section": "", "page": "", "text": "Notice is 45 days.", "said": "Our side said this"}],
         "sides": [{"text": "Notice is 30 days.", "places": [{"doc_label": "Doc A", "section": "Terms", "page": "3", "text": "Notice is 30 days."}]}]}])
    out["group/system"] = group.GROUP_SYSTEM
    gfacts = [{"fact_id": f"f_{n}", "text": f"Fact {n} | with a bar", "citations": [{"page_label": str(n)}], "doc_no": 1}
              for n in range(1, 4)]
    labels = {"f_1": "d1", "f_2": "d1", "f_3": "d2"}
    for code in ("B", "C", "G", "X", "D", "S", "E", "R", "PRIORITY", "DECIDER", "BUDGET", "QUESTION", "COMPETITOR", "ACTION"):
        out[f"group/task.{code}"] = group.group_task(code, gfacts, labels)
    out["group/task.partly-labelled"] = group.group_task("D", gfacts, {"f_1": "d1"})
    existing = "Proposals are due June {10}, 2026"
    out["pairs/differs"] = pairs.INSTRUCTIONS.format(existing=existing)
    out["pairs/depends"] = pairs.DEPENDS.format(existing=existing)
    client = Scripted()
    _run(pairs.ask(client, "Proposals due June 24", [{"fact_id": "f_1", "text": "Proposals due June 10"},
                                                      {"fact_id": "f_2", "text": "Questions due May 1"}]))
    asked = client.decisions[0]
    out["pairs/request"] = _json({"inputs": list(asked.inputs), "questions": dict(asked.instructions)})


# --- the write-up and the table -----------------------------------------------------------------


def _writeup(out: dict[str, str]) -> None:
    out["writeup/plan-system"] = writeup.PLAN_SYSTEM
    out["writeup/write-system"] = writeup.WRITE_SYSTEM
    wfacts = [{"fact_id": "f_1", "category": "D", "text": "Proposals due 2027-03-03"}]
    shown = [writeup.Exhibit("P1", "picture", 1, "p4.f1", "diagram: Hosting", ["f_1"])]
    out["writeup/catalogue"] = writeup.catalogue(wfacts, shown, [Change("C1", "value", "proposal.due", "Proposal due", "2027-03-10", "2027-03-03", ("f_1",), "2026-12-05T10:00:00Z", "The buyer moved it")])
    sections = [writeup.Section("Dates", ["P1"], "Due in March", [writeup.Claim("Proposals are due 2027-03-03", ["f_1"], [])])]
    out["writeup/writer-input"] = writeup.writer_input("The bid", sections, {"P1": shown[0]})
    _widgets(out, wfacts)


def _widgets(out: dict[str, str], facts: list[dict[str, object]]) -> None:
    """The table writer's system and user message, and the shipped card prompts."""
    out["widgets/table-system"] = w_table.TABLE_SYSTEM
    out["widgets/table-user"] = w_table.table_input("Every deadline, with its date", ["Deadline", "Date"], facts)  # type: ignore[arg-type]
    for card in card_defs.SHIPPED:
        if card.prompt:
            out[f"cards/{card.id}"] = card.prompt
    out["cards/new-facts"] = fill(card_new_facts.INSTRUCTIONS, title="Contract term", prompt="State how long the contract runs and when it can be extended.")


# --- the compliance matrix ----------------------------------------------------------------------


def _matrix(out: dict[str, str]) -> None:
    out["matrix/blocks-system"] = m_blocks.SYSTEM
    out["matrix/crosswalk-system"] = crosswalk.SYSTEM
    out["matrix/places-system"] = places.SYSTEM
    out["matrix/blocks-user"] = m_blocks.user_message("RFP", "[p1.1] 1. Scope\n[p1.2] The vendor shall host it.")
    shown = [Unit("p1.h1", "heading", "1. Scope", 1, "1", ""), Unit("p1.2", "sentence", "The vendor shall host it.", 1, "1", "")]
    out["matrix/blocks-user.layout"] = m_blocks.user_message("RFP", "[p1.h1] 1. Scope\n[p1.2] The vendor shall host it.",
                                                             m_blocks.layout_lines(shown))
    parts = [Part("Vol 1 / Tab A", "Vol 1", "Tab A", "Technical approach", "20 pages", 1, "p3.1")]
    blocks = [Block("rfp|1. Scope", 1, "1. Scope", "scope", "p1.1", ("p1.1", "p1.2"))]
    ch = crosswalk.choices(parts, blocks)
    evidence = [("d1:p3.1", Unit("p3.1", "sentence", "Tab A must address the scope.", 3, "3", "Instructions"))]
    out["matrix/crosswalk-user"] = crosswalk.user_message(ch, evidence, first_words={"rfp|1. Scope": "The vendor shall"},
                                                          doc_labels={1: "RFP"})
    rows = [Row("r1", "rfp|1. Scope", 1, "M-1", "The vendor shall host it.", ("1:p1.2",))]
    out["matrix/places-user"] = places.user_message(ch, rows)
    out["matrix/places-user.excluded"] = places.user_message(ch, rows, excluded=["Training is out of scope."])


# --- chat ---------------------------------------------------------------------------------------


def _state(values: list[dict[str, str]]) -> SimpleNamespace:
    facts = [{"category": "D"}, {"category": "R"}]
    return SimpleNamespace(visible=lambda: facts, values=values, conflicts=[{"status": "open"}, {"status": "resolved"}])


def _chat(out: dict[str, str]) -> None:
    out["chat/system-prompt"] = prompt.system_prompt()
    out["chat/system-prompt-headless"] = prompt.system_prompt(skills=False)  # a card turn and the Bids-page lookups: no skills rule
    out["chat/cache-key"] = cache_key(FIXED_FOLDER)
    out["chat/compose.change"] = prompt.COMPOSE_INSTRUCTION + " " + prompt.compose_note("do")
    out["chat/compose.check"] = prompt.COMPOSE_INSTRUCTION + " " + prompt.compose_note("check")
    out["chat/state.plain"] = prompt.state_message(_state([]))
    out["chat/state.values"] = prompt.state_message(_state([{"status": "needs_review"}, {"status": "none"}]))
    for mod, area in ((prompt, "chat"), (planprompts, "plan"), (tooltext, "tooltext")):
        for name, value in vars(mod).items():
            if name.lstrip("_").isupper() and isinstance(value, str):
                out[f"{area}/{name}"] = value
    out["plan/FEEDBACK_CHOICES"] = _json(planprompts.FEEDBACK_CHOICES)
    out["plan/explore"] = planprompts.explore_prompt(list(tools.READ_TOOLS), 3)
    out["plan/propose-json"] = planprompts.propose_json_prompt()
    out["plan/execute"] = chat_plan.execute_prompt([chat_plan.Step("Read [f_1]"), chat_plan.Step("Answer", True)], "f_1 says so")
    out["plan/execute-with-facts"] = chat_plan.execute_prompt([chat_plan.Step("Read [f_1]")], "f_1 says so", [{"fact_id": "f_1", "text": "Bids due March 5"}])
    out["plan/asked"] = chat_plan.asked_prompt("Which date?", [{"fact_id": "f_1", "text": "Bids due March 5"}])
    out["plan/on-screen"] = fill(planprompts.ON_SCREEN, outline_id="o_0123456789", parts="1. Executive summary\n2. Pricing", last_turn="").rstrip()
    out["plan/on-screen-last-turn"] = fill(planprompts.ON_SCREEN, outline_id="o_0123456789", parts="1. Executive summary\n2. Pricing",
                                           last_turn=fill(planprompts.LAST_TURN, changes="Merged part 3 into part 1")).rstrip()
    out["plan/outline-unshown"] = fill(planprompts.OUTLINE_UNSHOWN, outline_id="o_0123456789", parts="1. Executive summary\n2. Pricing")
    out["plan/not-in-plan"] = planprompts.NOT_IN_PLAN.format(id="f_1")
    out["plan/not-made"] = planprompts.NOT_MADE.format(ids="f_1, f_2")
    out["plan/in-conflict"] = planprompts.IN_CONFLICT.format(fact_id="f_1", conflict_id="d:1", title="Two dates")
    out["tools/plan-tool-specs"] = _json(tools.PLAN_TOOL_SPECS)
    _breakdown_and_winners(out)
    client = Scripted()
    _run(Judge(client).judge("CONTEXT: a plan with one change", "1. Read [f_1]\n2. Answer", "Yes, go ahead."))
    asked = client.decisions[0]
    out["plan/judge-request"] = _json({"inputs": list(asked.inputs), "instructions": dict(asked.instructions),
                                       "choices": list(asked.choices)})


def _breakdown_and_winners(out: dict[str, str]) -> None:
    """The two calls that write lookups before the planner goes on: their system prompts, what each is shown, the note
    added to the planner's conversation. The turn state is faked down to the fields the two `asked_with` functions read."""
    def turn(values: list[dict[str, str]], history: list[dict[str, str]]) -> SimpleNamespace:
        ledger = SimpleNamespace(state=lambda: SimpleNamespace(values=values))
        return SimpleNamespace(ctx=SimpleNamespace(ledger=ledger), history=history, user_text="What is the 3 year contract value?")

    out["breakdown/system"] = breakdown.BREAKDOWN_SYSTEM
    out["breakdown/note"] = breakdown.NOTE.format(parts="What is our target ARR?; Is there a discount for 3 years?")
    out["breakdown/user.bare"] = breakdown.asked_with(turn([], []))
    values = [{"key": "opportunity.target-arr"}, {"key": "contract.term"}, {"key": "opportunity.target-arr"}, {"key": ""}]
    history = [{"role": "user", "content": "Who is the buyer?"}, {"role": "assistant", "content": "The City."},
               {"role": "user", "content": "When is it due?"}]
    out["breakdown/user.full"] = breakdown.asked_with(turn(values, history))
    conflict = {"title": "The notes give the start date as June 1; the RFP gives July 1.",
                "sources": [{"doc_label": "Notes", "text": "Kick-off  June 1."}, {"doc_label": "RFP", "text": "Work starts July 1."}]}
    out["breakdown/user.conflict"] = breakdown.asked_with(turn(values, history), conflict)
    out["winners/system"] = winners.WINNERS_SYSTEM
    out["winners/note"] = winners.NOTE.format(pairs="[f_a] was replaced by [f_b]", questions="Who is the named contact?; How is it sent?")
    old = {"fact_id": "f_a", "text": "Send the report to the engineer directly."}
    new = {"fact_id": "f_b", "text": "Contacting anyone but the named contact may disqualify the bidder."}
    old2 = {"fact_id": "f_c", "text": "Questions are due May 1."}
    new2 = {"fact_id": "f_d", "text": "Questions are due May 8."}
    out["winners/user.one"] = winners.asked_with("How do we send the report?", [(old, new)])
    out["winners/user.two"] = winners.asked_with("How do we send the report?", [(old, new), (old2, new2)])


# --- eval ---------------------------------------------------------------------------------------


def _eval(out: dict[str, str]) -> None:
    for name in ("rfp", "call-transcript"):
        pb = playbooks.load(name)
        out[f"annotate/system.{name}"] = annotate.system_prompt(pb)
        out[f"annotate/task.{name}"] = annotate.task_text(IDS, pb)


def _outline(out: dict[str, str]) -> None:
    """The six system prompts of the outline's steps, as they are sent (the user message of each is built from the bid)."""
    for name in ("FIND", "STRUCTURE", "PLACE", "REVIEW_ALL", "REVIEW_PART", "REPAIR"):
        out[f"outline/{name.lower().replace('_', '-')}.system"] = getattr(outline_texts, name)


def _home(out: dict[str, str]) -> None:
    """The Bids-page chat's prompts and its two tools (chat/home)."""
    from fact_extractor.chat.home import combine, lookups, portfolio

    out["home/system"] = combine.HOME_SYSTEM
    out["home/portfolio"] = portfolio.PORTFOLIO
    out["home/combine"] = combine.COMBINE
    out["home/bid-note"] = lookups.BID_NOTE
    out["home/tool-specs"] = _json(portfolio.HOME_TOOL_SPECS)


def _hashes(out: dict[str, str]) -> None:
    """The wording hashes stored with each answer (phase 1): they change exactly when a prompt does, and not when the words
    move from Python to markdown."""
    from fact_extractor.domain.ids import prompt_hash
    from fact_extractor.extract import Config, Job
    from fact_extractor.extract.pipeline import prompt_hashes

    rows: dict[str, object] = {}
    for pb in playbooks.all():
        rows[f"extract.{pb.name}"] = prompt_hashes(pb, Job("d", Config()))
        rows[f"relate.{pb.name}"] = relate.relate_prompt(pb.relations or relate.ALL_KINDS)
        rows[f"annotate.{pb.name}"] = annotate.annotate_prompt(pb)
    rows.update({
        "picture": pictures.reading_prompt(), "classify": classify.classify_prompt(), "who": speakers.who_prompt(),
        "speakers": speakers.speakers_prompt(), "pair": pairs.pair_prompt(False), "depends": pairs.pair_prompt(True),
        "writeup": writeup.writeup_prompt(), "rules": breaches.rules_prompt(), "policy": policy.policy_prompt(), "suggest": suggest.suggest_prompt(), "matrix.blocks": prompt_hash(m_blocks.SYSTEM),
        "matrix.crosswalk": prompt_hash(crosswalk.SYSTEM), "matrix.places": prompt_hash(places.SYSTEM),
        **{f"group.{c}": group.group_prompt(c) for c in ("B", "D", "R", "PRIORITY")},
    })
    out["hashes/all"] = _json(rows)


PARTS: tuple[Callable[[dict[str, str]], None], ...] = (
    _reading, _classify_and_speakers, _pictures, _bid, _writeup, _matrix, _chat, _home, _outline, _eval, _hashes)


_ENTRY = re.compile(r"(?m)^## (\S+)\n")


def _markdown_texts() -> frozenset[str]:
    """Every prompt file of the package as it is loaded (the file without its final newline) and every `## NAME` entry of one
    (text/templates.py). An entry of the snapshot equal to one of these is that file in git: it is not stored twice."""
    out: set[str] = set()
    for md in Path(fact_extractor.__file__).parent.rglob("*.md"):
        body = md.read_text(encoding="utf-8")[:-1]
        out.add(body)
        parts = _ENTRY.split(body)
        if parts[0] == "" and len(parts) > 1:
            bodies = parts[2::2]
            out.update(b[:-2] if n < len(bodies) - 1 else b for n, b in enumerate(bodies))
    return frozenset(out)


def build() -> dict[str, str]:
    out: dict[str, str] = {}
    for part in PARTS:
        part(out)
    raw = _markdown_texts()
    return {name: text for name, text in out.items() if text not in raw}
