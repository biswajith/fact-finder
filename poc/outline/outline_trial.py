"""Trial of the response outline: gather, structure, place, check and repair, plan each part, write.

How it works, its tools, the known faults and what is missing: docs/outline-how-it-works.md.

Usage: outline_trial.py <runs_dir> <bid_id> <out_dir> [--fake] [--about "the whole response"]
Run it on a COPY of a runs folder, never on runs/ or runs-golden/. With --fake no model is called (prefix the command
with OPENAI_API_KEY= so nothing reads a key); without it every step calls the real model, once (one ask-again on a
faulty answer in steps 2 and 3, up to REPAIR_TURNS turns in step 4b). Only the buyer's facts in force are ever sent:
an assertion before every call checks that no internal fact or document name is in a prompt.

Beside it: render_outline.py (a run as an HTML page), score_outline.py (a run against evals/outline/<bid>.yaml),
repair_harness.py (every edit tool called with good and bad input, offline).
"""
import asyncio
import collections
import copy
import hashlib
import json
import re
import sys
import time
from pathlib import Path

from fact_extractor.bid.manifest import Bid
from fact_extractor.domain.records import number, text
from fact_extractor.ledger import Ledger
from fact_extractor.llm import providers
from fact_extractor.llm.calllog import CallLog
from fact_extractor.llm.completion import COMPLETION_EFFORT
from fact_extractor.domain.usage import Usage
from fact_extractor.matrix.model import NONE, VOLUME, WHOLE, split_ref
from fact_extractor.matrix.service import MatrixService
from fact_extractor.outline.lists import build_lists, current_facts
from fact_extractor.store import Layout
from fact_extractor.summaries.define import json_object
import fact_extractor.settings as S

EFFORT = "medium"  # accuracy first: the same effort the write-ups and the rule check use
BATCH = 50
PLAN_AT_ONCE = 6
INTERNAL_PLAYBOOKS = ("call-transcript", "deal-notes")
LAYOUT_CODES = ("S", "E")  # S: submission delivery; E: evaluation criterion
PART_KINDS = ("section", "form", "attachment", "table")
NO_PLACE = ("left out", "no response")  # what an item with no place may be called in step 3
LABEL = {"requirement": "R", "criterion": "C", "gate": "G"}
LIST_NAME = {"requirement": "Requirements", "criterion": "Scoring criteria", "gate": "Pass/fail conditions"}

TEXT_A = """You are a proposal manager planning the response to this bid. You are given the outline the buyer prescribes, found by reading the buyer's documents; what the buyer says about how the response must be laid out and submitted and how it is evaluated; the headings and tables of the buyer's documents; and everything that has to be answered. Work out the parts of the response, in order.

When the buyer prescribes an outline, its items are the parts of the response: every one of them, in the buyer's order and the buyer's own words, so an evaluator finds each answer where they look for it. Say for each part which prescribed item it comes from. When the buyer prescribes none, propose a structure built around how the response is scored, and mark every part you propose as proposed. When the customer gave their own sections, use those.

Read what has to be answered before you decide: everything the buyer asks the response to state, explain, declare or provide needs a part where a writer can answer it. Look first for its place in the prescribed parts: a part covers every topic that belongs to its subject, and dividing a part into topics comes later, not now. Add a proposed part only for something that fits none of them, put it where the buyer's own order suggests, and put small related things together in one such part rather than one part each. A heading or a contents entry of the buyer's own document is not a part of the response unless the buyer says the response must have it. Do not make a part for a single statement, a catch-all part for unrelated things, or a part that nothing is written or returned for.

Everything the buyer wants back is a part: a section to write, a form to complete, a document to attach, a table to fill in. Say which kind each part is. When the buyer says a part is answered by completing a form, template or file, that is one part, not two: keep the part and give the form, template or file as what it is returned as. One form, template or file may be what several parts are returned as. A form, template or file the buyer wants completed is a part of its own only when the buyer does not say which part it answers; when its content was not given to you, say so in its note. You are also given every attachment, appendix, form and table in the buyer's documents: for each, say whether it is to be sent back and as what, or only to be read, and why. When the buyer names one thing in two ways, make one part and say so in its note. A prescribed item that is the response as a whole, not a part of it, is not a part: say so with a reason. For each part give any limit in the buyer's words. Cite where each part comes from.

You are given statements about how the response is evaluated. Not every one is a scoring criterion. For each part, give the criteria it is scored under. Give separately the criteria that score the response as a whole, and the statements that are not scoring criteria (how the evaluation is run, what the buyer may do), each with a short reason. Every statement gets exactly one of these three answers: a criterion that scores named parts is given for those parts only, not also for the whole.

Do not place the requirements and pass/fail conditions yet."""

OUT_A = """

OUTPUT
Answer with JSON only, no other text, in exactly this shape:
{"source": "buyer"|"customer"|"proposed", "why": "...", "parts": [{"key": "S1", "title": "...", "kind": "section"|"form"|"attachment"|"table", "proposed": false, "from": ["P3"], "limit": "the buyer's words, or empty", "criteria": ["C1"], "cite": ["a fact id or an H/T ref"], "note": ""}], "criteria_whole": ["C4"], "not_criteria": [{"label": "C9", "reason": "..."}], "attachments": [{"ref": "H7 or T2 or a document number", "what": "...", "decision": "send back"|"read only", "as": "form|document|table|", "part": "S9 or empty", "reason": "..."}], "not_parts": [{"label": "P1", "reason": "..."}], "returned_as": [{"label": "P13", "name": "the buyer's name for the form, template or file", "parts": ["S7", "S9"], "why": "the buyer's words that say these parts are answered in it"}], "groups": [{"key": "V1", "title": "the buyer's name for the group", "parts": ["S1", "S2"]}]}
"groups" is an empty list when the buyer groups nothing; a part is in at most one group, group keys are V1, V2, ... Part keys are S1, S2, ... in order, each used once. Every C label you were given appears exactly once as an answer: in the "criteria" of the part or parts it scores, or in "criteria_whole", or in "not_criteria". Use only C labels you were given. Never list one label both in a part's "criteria" and in "criteria_whole". R and G labels are for reading only: do not put them in your answer. "from" lists the labels (P1, P2, ...) of the prescribed items the part comes from: one label, or several when the buyer names the same thing more than once. It is an empty list only for a part you add, which is then marked proposed. Every P label you were given appears exactly once: in the "from" of one part, or in "returned_as", or in "not_parts" with a reason. "returned_as" is only for a prescribed item that is a form, template or file by which other parts are answered: it names those parts, and it is then not a part itself. "not_parts" is only for a prescribed item that is the response as a whole and not a part of it. Both are empty lists when there is none."""

TEXT_B = """You are a proposal manager. You are given the parts of the response and a list of items: requirements and pass/fail conditions, each with a label. For every item say where the response answers it.

Give the part, or the parts when it must be answered in more than one. An item that governs the whole response, not one part, is "the whole response". An item answered by completing a form goes to that form, and also to a written part when it needs words there too. Place an item at a form or template only when the buyer says it is answered there or the item is about that form; never because of the form's name alone. Where the compliance matrix already gives a place, follow it unless it is wrong for this structure.

The outline tells writers what to write. Two kinds of item get no place, each with a short reason.
"left out": what no writer needs: how the response is packaged and sent, and rules for conduct during the bid. When such a rule also asks for something a writer must produce, place that at the part that produces it.
"no response": an item that asks nothing of the response: it only states a fact about the bid, the buyer or the contract, or says what the buyer will or may do. Use this only when nothing has to be written, shown, confirmed or priced because of it. A statement of what the solution or the supplier must be, do, include or accept is something the response answers: place it.
A condition on what the response must say or prove is never left out and is never "no response". Nor is a statement of what happens to a response that breaks a rule for its content: place it where the rule applies, or at the whole response. A pass/fail condition is left out only when it is wholly about sending the response or conduct during the bid.

Answer for every label you were given, once each. Use only the parts you were given."""

OUT_B = """

OUTPUT
Answer with JSON only, no other text, in exactly this shape:
{"placements": [{"label": "R12", "places": ["S3", "S5"] or ["V1"] or ["whole"] or [], "status": "only when places is empty: left out | no response", "reason": "only when places is empty: why"}]}
One entry per label. "places" holds one or more of: a part key you were given; a group key you were given, for an item that governs every part of that group rather than one part; "whole", for an item that governs the whole response. "whole" stands alone, never with another place. When "places" is empty, "status" is exactly "left out" or "no response" and "reason" says why. When "places" is not empty, give no "status". Each item shows the heading of the buyer's document it comes from, when known."""

TEXT_C = """You are a proposal manager planning one part of the response. You are given the part, its limit, the criteria it is scored under in the buyer's words, and every item placed in it.

Say what this part must show to score well: for each criterion, what a strong answer has to show and what evidence it needs, not only what was asked. A pass/fail condition comes first: missing one loses the bid. For each requirement say what the response must say. Say what is at risk: a limit that is tight for what must go in, a criterion with nothing asked under it, two statements that disagree.

Say only what the buyer asks. Do not add an instruction the item does not support, and do not turn a statement about the bid, the buyer or the contract into something the response must say. When an item placed here only states a fact and asks nothing of the response, say that nothing is to be written for it and why. A condition the response, the solution or the supplier must meet always has something to say: what the response must state or show so that an evaluator can see it is met; when the answer to another item of this part covers it, say which.

Then decide whether the part should be divided. Divide it when it has several distinct things to answer and an evaluator would find each more easily under its own heading; group items so the evidence for one criterion sits together. Use the buyer's own subheadings when the buyer gives them. Leave it whole when it is short or has a single purpose: "no split" is a correct answer. One level only. Every item stays in the part: lose none, add none. Mark subsections you propose as proposed. An attachment or a table is never divided. A form is not divided either, except a form or template the buyer uses to collect answers on several topics: group its items by those topics so a writer can work through them. A limit and a scoring criterion belong to the part, not to a subsection; an item that concerns the whole part stays at part level. The heading an item comes from says where the buyer stated it, not where the response answers it: a heading of the buyer's document is a subheading of the response only when the buyer says to use it there. Give writing instructions only: nothing about how the response is packaged or sent.

State only what the items support, cite a label for every point, and do not write the answers themselves."""

OUT_C = """

OUTPUT
Answer with JSON only, no other text, in exactly this shape:
{"what_it_is": "...", "must_show": [{"text": "...", "labels": ["C2", "R12"]}], "items": [{"label": "R12", "say": "what the response must say", "nothing_to_write": false}], "risks": ["..."], "split": {"decision": "split"|"no split", "reason": "...", "at_part_level": ["C1", "R44"], "subsections": [{"title": "...", "proposed": true, "labels": ["R12"]}]}}
"items" has one entry for every requirement and pass/fail condition listed under ITEMS PLACED IN IT, and no other. A criterion gets no entry in "items": what it needs goes in "must_show". "subsections" and "at_part_level" are empty when the decision is "no split". When you split, "at_part_level" lists the labels of this part's items that stay at part level: every criterion (C label), and any item that concerns the whole part. Every item of the part is in exactly one subsection or in "at_part_level"; a criterion is never in a subsection, so when you split, every label under SCORED UNDER is in "at_part_level". "proposed" is false for a subsection whose title is one of the buyer's own headings, true otherwise. You are also given the buyer's headings, and rules for the whole of the group this part belongs to: use them as context (for example to name subsections with the buyer's own subheadings), cite them by label where they matter, but they are not items of this part: do not list them in "items" or in a subsection. Cite item labels only (R, C and G labels): never a heading ref (H..), a table ref (T..) or a part key (S..) as a label. "items" includes the pass/fail conditions placed in the part, not only the requirements. "proposed" is false only for a subsection the buyer tells the response to use. "nothing_to_write" is true only for an item that asks nothing of the response; "say" then gives the reason in a few words.
"""


TEXT_F = """You are a proposal manager reading the buyer's documents before planning the response. Find out whether the buyer prescribes what the response must contain and in what order.

Look for where the buyer lists the contents of the response, names the sections, forms or documents to be returned, or says the response must follow a given order or format. The buyer may say this in more than one place: bring them together. Give each thing the buyer prescribes once, in the buyer's order and the buyer's own words, with what the buyer says goes in it and which parts of the buyer's documents it says are answered there. Cite the lines you rely on.

Answer "yes" when the buyer prescribes the contents of the response, "partly" when it prescribes only some of them or only an order, "no" when it prescribes none. Report only what the buyer says. Do not propose anything, and do not turn the headings of the buyer's own document into parts of the response unless the buyer says the response must follow them. Leave out how the response is sent."""

OUT_F = """

OUTPUT
Answer with JSON only, no other text, in exactly this shape:
{"prescribed": "yes"|"partly"|"no", "why": "...", "order_rule": "the buyer's words on the order or format of the response, or empty", "parts": [{"title": "the buyer's words", "kind": "section"|"form"|"attachment"|"table", "contains": "what the buyer says goes in it", "answers": "which of the buyer's sections or topics the buyer says are answered here, or empty", "group": "the group the buyer puts it in, or empty", "cite": ["d1:p3.4"]}]}
"parts" is in the buyer's order and is empty when "prescribed" is "no". Every part cites at least one line, by the ref at the start of the line, exactly as given."""


TEXT_V = """You are a proposal manager checking the draft outline of a response before the writers start. You are given every part of the response in order: its title, its kind, whether it is the buyer's or proposed, what it is returned as, and the buyer's words for it. Find two things. First, two parts that are the same thing: the buyer names one section, form or file in two places and the draft has a part for each. Second, a part that is a form, template or file which the buyer says is how another part is answered, so it should not be a part of its own. Report only what the buyer's words show, and quote the words. When the buyer's words leave it open, report it and say it is not certain. Report nothing else."""
OUT_V = """

OUTPUT
Answer with JSON only, no other text, in exactly this shape:
{"same": [{"parts": ["S3", "S9"], "why": "the buyer's words that show it", "certain": true}], "file_of": [{"file": "S12", "parts": ["S5"], "why": "the buyer's words that show it", "certain": true}]}
Use only part keys you were given. Both lists are empty when there is nothing to report."""
TEXT_R = """You are a proposal manager checking one part of the draft outline of a response before the writers start. You are given everything the planner had when placing the items: the part with the buyer's words for it, the other parts with the buyer's words for them, and each item placed in this part with the heading it comes from, what the compliance matrix says about it, and every place it sits now. An item may rightly sit in several parts: where it is confirmed, where it is explained, and the form where it is recorded. Find only what is clearly wrong. Report an item as missing a place when the buyer's words say it is also answered in a part it does not sit in. Report an item as not belonging here only when the buyer's words show it, and quote those words exactly; that another part also covers the item is not a reason. An item that fits is not reported. The size of a part is not a reason."""
OUT_R = """

OUTPUT
Answer with JSON only, no other text, in exactly this shape:
{"findings": [{"label": "R12", "action": "add"|"remove", "to": "S7", "why": "...", "buyer_words": "the buyer's exact words"}]}
"add": the item stays here and is also placed at "to", a part it does not sit in now. "remove": the item is taken out of this part; "to" is the part it belongs in, or empty when it already sits there; "buyer_words" is required and must be copied exactly from the buyer's documents. Use only labels of items placed in this part and keys of the other parts. The list is empty when nothing is clearly wrong."""
TEXT_H = """You are a proposal manager correcting the draft outline of a response. You are given the outline, the findings of the checks that ran on it, and tools that change it. Settle every open finding in one of three ways: fix it with a tool; ask the customer when the buyer's documents do not settle it; or leave it unchanged with your reason when the finding is wrong. Make the smallest change that settles a finding, and change nothing that no finding asks for. Take an item out of a part only when the buyer's words show it does not belong there; when it is only missing from another part, add that place. You may read a section of the buyer's documents before you decide. Never guess what a form or file contains when its content was not given to you: ask the customer. A proposed part goes after the buyer's parts unless the buyer's words give it a place. When a tool refuses a call, read why and send it again put right, or settle the finding another way."""
OUT_H = """

TOOLS (each call is an object with "tool", and for every tool but read_section "finding" (the id of an open finding) and "reason")
merge_parts: "keep", "drop" (two part keys; drop's items, sources and criteria go to keep).
move_part: "part", "after" (a part key, or "start").
move_items: "labels" (items now placed at "from"), "from", "to" (a part key, a group key, or "whole"), "buyer_words" (the buyer's exact words that show the items do not belong at "from").
add_place: "labels", "to" (a part key, a group key, or "whole"): the items stay where they are and are placed at "to" as well.
remove_place: "labels" (items placed at "from" and at another place too), "from", "buyer_words" (the buyer's exact words that show the items do not belong at "from").
set_returned_as: "file_part" (a part that is a form, attachment or table), "parts" (the parts answered by it), "name" (the buyer's name for it), "why" (the buyer's words), "items_to" (one of "parts": where the items placed at the file go).
add_part: "title", "kind" ("section"|"form"|"attachment"|"table"), "after" (a part key, "start" or "end").
remove_part: "part" (a proposed part only), "items_to" (needed when items are placed at it).
ask_customer: "question" (one question of 10 to 200 characters ending in a question mark, not naming any option), "kind" ("part"), "options" (2 to 12 part keys the customer picks between; the card shows each part's title and adds "None of these").
no_change: nothing more; the reason says why the finding is wrong.
read_section: "heading" (an H ref from the list); its lines come back on your next turn.

OUTPUT
Answer with JSON only, no other text, in exactly this shape:
{"calls": [{"tool": "add_place", "finding": "K3-1a2b3c", "reason": "...", "labels": ["R12"], "to": "S7"}]}
"calls" is an empty list when no finding is open."""


# ---------------------------------------------------------------- step 4b: verify and repair
REPAIR_TURNS = 6
READ_LINES = 120
FINDING_LINES = 150
TOOL_FIELDS = {  # tool -> (required fields besides tool/finding/reason, optional fields)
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
WORDS_TOOLS = ("move_items", "remove_place")  # buyer_words is a required field, but a missing one gets its own refusal message
MIN_QUOTE = 12


def norm_words(t):
    """Lower-case, one space between words, straight quotes and dashes, "|" as "/": both sides of a quote check go through this."""
    t = str(t).lower()
    for a, b in (("\u2018", "'"), ("\u2019", "'"), ("\u201a", "'"), ("\u201c", '"'), ("\u201d", '"'), ("\u201e", '"')):
        t = t.replace(a, b)
    for a in ("\u2010", "\u2011", "\u2012", "\u2013", "\u2014", "\u2015", "\u2212"):
        t = t.replace(a, "-")
    t = t.replace("|", "/")  # the lines shown to the model write a table row's cell separator as "/"
    return re.sub(r"\s+", " ", t).strip()


def not_in_documents(q, short=False):
    return (f'buyer_words "{one_line(str(q))[:60]}…" is not in the buyer\'s documents: copy the words exactly from one line'
            + (f" (at least {MIN_QUOTE} characters)" if short else ""))


class Refuse(Exception):
    """A tool call that is refused: the message says what was wrong and what to send instead."""


def cell(s):
    """Text for one cell of a ' | ' separated line."""
    return one_line(str(s)).replace("|", "/")


def fid(check, subjects):
    return f"{check}-{hashlib.sha1('|'.join(sorted(map(str, subjects))).encode()).hexdigest()[:6]}"


def swap_place(places, old, new):
    out = []
    for p in places:
        p = new if p == old else p
        if p not in out:
            out.append(p)
    return out


class Draft:
    """The outline as it stands: parts in order, groups, files, placements. Edit tools are strict and return a change or refuse."""

    def __init__(self, parts, groups, returned_as, not_parts, placements, attachments, criteria_whole, items_info, headings, units_by_doc):
        self.parts = copy.deepcopy(parts)
        self.groups = copy.deepcopy(groups)
        self.returned_as = copy.deepcopy(returned_as)
        self.not_parts = copy.deepcopy(not_parts)
        self.placements = copy.deepcopy(placements)
        self.attachments = copy.deepcopy(attachments)
        self.criteria_whole = list(criteria_whole)
        self.items_info = items_info  # label -> {"heading", "text", "kind"}
        self.headings = {h["ref"]: h for h in headings}
        self.units_by_doc = units_by_doc
        self.unit_words = [(f"d{no}:{u['id']}", norm_words(u["text"])) for no, us in units_by_doc.items() for u in us]  # one unit each: never joined
        self.evidence = None  # the buyer's words a tool call was verified with, for the change record
        self.n_added = self.n_removed = self.n_moved = 0
        self.max_key = max([int(p["key"][1:]) for p in self.parts] or [0])
        self.plabels = set(self._answered())
        self.moved = set()  # labels the repair itself moved: never the subject of a new finding
        self.gone = {}  # a removed part's key -> the part key it went to
        self.changes, self.questions, self.refusals = [], [], []
        self.findings = {}  # id -> finding
        self.model_ids = []  # ids of findings from the model checks
        self.invariants_checked = 0

    # ---- views
    def snapshot(self):
        return copy.deepcopy({"parts": self.parts, "returned_as": self.returned_as, "not_parts": self.not_parts, "groups": self.groups,
                              "criteria_whole": self.criteria_whole, "placements": self.placements})

    def keys(self):
        return [p["key"] for p in self.parts]

    def part(self, k):
        return next((p for p in self.parts if p["key"] == k), None)

    def name(self, k):
        p = self.part(k)
        return f"{k} ({p['title']})" if p else str(k)

    def group_of(self, k):
        return next((g for g in self.groups if k in labels_of(g.get("parts"))), None)

    def find_quote(self, quote):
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
            if n in norm_words(p.get("buyer_words") or ""):
                return True, f"the buyer's words for part {p['key']}"
        return False, not_in_documents(quote)

    def group_keys(self):
        return [g["key"] for g in self.groups]

    def targets(self):
        return self.keys() + self.group_keys() + [WHOLE]

    def at(self, k):
        """Labels placed at part (or group) k, in label order."""
        return [lab for lab, e in self.placements.items() if k in e["places"]]

    def returned_names(self, k):
        return [q["name"] for q in self.returned_as if isinstance(q, dict) and k in labels_of(q.get("parts")) and q.get("name")]

    def where_text(self, lab):
        e = self.placements.get(lab)
        if not e:
            return "not placed"
        if not e["places"]:
            return e["status"] or "no place"
        out = []
        for p in e["places"]:
            g = next((g for g in self.groups if g["key"] == p), None)
            out.append("the whole response" if p == WHOLE else f"group {p} {g.get('title') or ''}".strip() if g else f"{p} {self.part(p)['title']}" if self.part(p) else p)
        return "; ".join(out)

    def seq_of(self, k):
        """The parts, in order, that are in the same class as k: its group, or the ungrouped parts."""
        g = self.group_of(k)
        return [p for p in self.parts if (self.group_of(p["key"]) or {}).get("key") == (g or {}).get("key")]

    # ---- invariants
    def _answered(self):
        c = collections.Counter()
        for p in self.parts:
            for x in labels_of(p.get("from")):
                c[x] += 1
        for q in self.returned_as:
            if isinstance(q, dict) and q.get("label"):
                c[q["label"]] += 1
        for q in self.not_parts:
            if isinstance(q, dict) and q.get("label"):
                c[q["label"]] += 1
        return c

    def check_invariants(self):
        self.invariants_checked += 1
        keys = self.keys()
        assert len(set(keys)) == len(keys), f"a part key repeats: {keys}"
        ok = set(keys) | set(self.group_keys()) | {WHOLE}
        for lab, e in self.placements.items():
            for p in e["places"]:
                assert p in ok, f"{lab} is placed at {p}, which is not a part, group or whole"
        c = self._answered()
        for x in self.plabels:
            assert c[x] == 1, f"{x} is answered {c[x]} times, not once"
        assert set(c) <= self.plabels, f"labels answered that were never given: {set(c) - self.plabels}"
        for g in self.groups:
            for k in labels_of(g.get("parts")):
                assert k in keys, f"group {g['key']} names {k}, which is not a part"

    # ---- findings
    def code_findings(self):
        out = []
        by_key = {p["key"]: p for p in self.parts}
        for p in self.parts:  # K1 and K2
            k = p["key"]
            if not p.get("proposed"):
                continue
            seq = self.seq_of(k)
            i = [q["key"] for q in seq].index(k)
            before = [q for q in seq[:i] if not q.get("proposed")]
            after = [q for q in seq[i + 1:] if not q.get("proposed")]
            if before and after:
                out.append({"id": fid("K1", [k]), "check": "K1", "parts": [k, before[-1]["key"], after[0]["key"]], "labels": [], "evidence": "",
                            "what": f"{self.name(k)} is a proposed part but sits between the buyer's parts {self.name(before[-1]['key'])} "
                                    f"and {self.name(after[0]['key'])}"})
            if not self.at(k):
                out.append({"id": fid("K2", [k]), "check": "K2", "parts": [k], "labels": [], "evidence": "",
                            "what": f"{self.name(k)} is a proposed part with no item placed at it"})
        # K3: a section the buyer's words point to is answered elsewhere
        pointing = collections.defaultdict(list)  # N -> parts whose buyer_words point to it
        snippet = {}
        for p in self.parts:
            for m in re.finditer(r"\bSections?\s+(\d+(?:\.\d+)*)", p.get("buyer_words") or "", re.I):
                n = m.group(1)
                if p["key"] not in pointing[n]:
                    pointing[n].append(p["key"])
                snippet.setdefault((p["key"], n), m.group(0))
        for n, ks in pointing.items():
            rx = re.compile(r"^" + re.escape(n) + r"(?=[.\s]|$)")
            hit = [lab for lab, info in self.items_info.items()
                   if lab in self.placements and self.placements[lab]["places"] and lab not in self.moved
                   and any(rx.match(h.strip()) for h in info["heading"].split("; "))
                   and not (set(self.placements[lab]["places"]) & set(ks))]
            if not hit:
                continue
            for k in ks:
                count = collections.Counter(p for lab in hit for p in self.placements[lab]["places"])
                where = ", ".join(f"{self.name(p) if self.part(p) else p}: {c}" for p, c in count.items())
                out.append({"id": fid("K3", [k, n]), "check": "K3", "parts": [k], "labels": list(hit),
                            "evidence": snippet.get((k, n), f"Section {n}"),
                            "what": f"the buyer's words for {self.name(k)} point to Section {n}, but {len(hit)} item(s) from that section sit elsewhere ({where})"})
        # K4: a returned thing with no part
        names = [q.get("name", "") for q in self.returned_as if isinstance(q, dict)]
        for a in self.attachments:
            if not isinstance(a, dict) or a.get("decision") != "send back":
                continue
            pk = a.get("part") or ""
            if pk in by_key or (self.gone.get(pk) in by_key):
                continue
            keys = [str(x).lower() for x in (a.get("ref"), a.get("what")) if x]
            if any(k in n.lower() or n.lower() in k for n in names if n for k in keys):
                continue
            out.append({"id": fid("K4", [a.get("ref") or a.get("what") or ""]), "check": "K4", "parts": [pk] if pk else [], "labels": [],
                        "evidence": one_line(str(a.get("reason") or "")),
                        "what": f"the buyer wants {a.get('ref')} ({one_line(str(a.get('what') or ''))}) sent back, but no part or returned file covers it"})
        return out

    def model_valid(self, f):
        keys = self.keys()
        if f["check"] == "M1":
            return all(k in keys for k in f["parts"])
        if f["check"] == "M2":
            return f["parts"][0] in keys and any(k in keys for k in f["parts"][1:])
        if f["check"] == "M3":  # add: the item stays at frm and is also placed at to
            frm, to = f["parts"]
            rem = [lab for lab in f["labels"] if frm in self.placements.get(lab, {}).get("places", [])
                   and to not in self.placements[lab]["places"] and WHOLE not in self.placements[lab]["places"]]
            f["labels"] = rem
            return frm in keys and to in keys and bool(rem)
        if f["check"] == "M4":  # remove: the item leaves frm; it needs another place
            frm, to = f["parts"][0], (f["parts"][1] if len(f["parts"]) > 1 else "")
            rem = [lab for lab in f["labels"] if frm in self.placements.get(lab, {}).get("places", [])
                   and (to or len(self.placements[lab]["places"]) > 1)]
            f["labels"] = rem
            return frm in keys and (not to or to in keys) and bool(rem)
        return False

    def add_model_findings(self, found):
        for f in found:
            if f["id"] not in self.findings:
                self.findings[f["id"]] = {**f, "state": "open"}
                self.model_ids.append(f["id"])

    def refresh(self):
        cur = {f["id"]: f for f in self.code_findings()}
        for i in self.model_ids:
            if self.model_valid(self.findings[i]):
                cur[i] = self.findings[i]
        for i, f in self.findings.items():
            if i not in cur and f["state"] == "open":
                f["state"] = "fixed"
        for i, f in cur.items():
            if i in self.findings:
                old = self.findings[i]
                if old["state"] == "fixed" and i not in self.model_ids:
                    old["state"] = "open"  # it comes out again
                if old["state"] in ("open", "fixed"):
                    old.update({k: f[k] for k in ("what", "parts", "labels", "evidence")})
            else:
                self.findings[i] = {**f, "state": "open"}

    def open_findings(self):
        return [f for f in self.findings.values() if f["state"] == "open"]

    # ---- the repair turn's message
    def message(self, turn, last):
        L = [f"TURN {turn} OF {REPAIR_TURNS}", "", "THE PARTS, in order (key | title | kind | buyer's or proposed | items placed | returned as | the buyer's words)"]
        for p in self.parts:
            L.append(" | ".join([p["key"], cell(p["title"]), p["kind"], "proposed" if p.get("proposed") else "buyer's", str(len(self.at(p["key"]))),
                                 cell("; ".join(self.returned_names(p["key"])) or "none"), cell(p.get("buyer_words") or "none")]))
        if self.groups:
            L += ["", "GROUPS (key | title | parts in it)"]
            L += [f"{g['key']} | {cell(g.get('title'))} | {', '.join(labels_of(g.get('parts')))}" for g in self.groups]
        if self.returned_as:
            L += ["", "FILES PARTS ARE RETURNED AS (name | parts | why)"]
            L += [f"{cell(q.get('name'))} | {', '.join(labels_of(q.get('parts')))} | {cell(q.get('why'))}" for q in self.returned_as if isinstance(q, dict)]
        op = self.open_findings()
        L += ["", "OPEN FINDINGS (id | check | what | parts | items | the buyer's words it rests on)"]
        L += [f"{f['id']} | {f['check']} | {cell(f['what'])} | {', '.join(f['parts']) or 'none'} | {', '.join(f['labels']) or 'none'} | "
              f"{cell(f['evidence']) or 'none'}" for f in op] or ["(none)"]
        named = list(dict.fromkeys(lab for f in op for lab in f["labels"]))
        L += ["", "ITEMS NAMED IN THE FINDINGS (label | every place it sits now | the heading it comes from | text | compliance matrix says)"]
        for lab in named[:FINDING_LINES]:
            info = self.items_info.get(lab, {})
            L.append(f"{lab} | {cell(self.where_text(lab))} | {cell(info.get('heading') or 'heading not known')} | {cell(info.get('text', ''))[:500]} | "
                     f"{cell(info.get('hint') or 'nothing')}")
        if len(named) > FINDING_LINES:
            L.append(f"... and {len(named) - FINDING_LINES} more items named in the findings, not shown")
        if not named:
            L.append("(none)")
        L += ["", "HEADINGS OF THE BUYER'S DOCUMENTS (ref | title)"] + [f"{r} | {cell(h['title'])}" for r, h in self.headings.items()]
        L += ["", "RESULTS OF YOUR LAST TURN"] + (last or ["(none: this is your first turn)"])
        L += ["", "SETTLED FINDINGS (id | state)"]
        L += [f"{f['id']} | {f['state']}" for f in self.findings.values() if f["state"] != "open"] or ["(none)"]
        return "\n".join(L)

    # ---- tools
    def apply(self, call, turn):
        """Returns ("applied", did) | ("read", text) | ("refused", message). Never repairs a call."""
        try:
            if not isinstance(call, dict):
                raise Refuse('a call must be an object like {"tool": "no_change", "finding": "<id>", "reason": "..."}')
            tool = call.get("tool")
            if tool not in TOOL_FIELDS:
                raise Refuse(f"{tool!r} is not a tool. The tools are: {', '.join(TOOL_FIELDS)}")
            req, opt = TOOL_FIELDS[tool]
            common = ("tool",) if tool == "read_section" else ("tool", "finding", "reason")
            allowed = set(common) | set(req) | set(opt) | ({"finding", "reason"} if tool == "read_section" else set())
            need = [f for f in (() if tool == "read_section" else ("finding", "reason")) + req if f not in call and not (f == "buyer_words" and tool in WORDS_TOOLS)]
            if need:
                raise Refuse(f"{tool}: missing {', '.join(need)}. Send {self._shape(tool)}")
            extra = [k for k in call if k not in allowed]
            if extra:
                raise Refuse(f"{tool}: {', '.join(extra)} is not a field of this tool. Send {self._shape(tool)}")
            if tool != "read_section":
                if not isinstance(call["reason"], str) or not call["reason"].strip():
                    raise Refuse(f"{tool}: reason is empty. Say in a sentence why this settles the finding")
                f = self.findings.get(call["finding"]) if isinstance(call["finding"], str) else None
                if f is None:
                    ids = ", ".join(x["id"] for x in self.open_findings()) or "none"
                    raise Refuse(f"{tool}: {call['finding']!r} is not a finding id you were given. Open findings: {ids}")
                if f["state"] != "open":
                    ids = ", ".join(x["id"] for x in self.open_findings()) or "none"
                    raise Refuse(f"{tool}: finding {f['id']} is already {f['state']}, so it cannot be acted on. Open findings: {ids}")
            self.evidence = None
            did = getattr(self, "_" + tool)(call)
        except Refuse as e:
            self.refusals.append({"turn": turn, "call": call, "message": str(e)})
            return "refused", str(e)
        if tool == "read_section":
            return "read", did
        self.check_invariants()
        self.changes.append({"turn": turn, "tool": tool, "finding": call["finding"], "reason": call["reason"].strip(), "did": did,
                             **({"buyer_words": self.evidence["buyer_words"], "found_in": self.evidence["found_in"]} if self.evidence else {})})
        return "applied", did

    @staticmethod
    def _shape(tool):
        req, opt = TOOL_FIELDS[tool]
        head = ['"tool": "%s"' % tool] + ([] if tool == "read_section" else ['"finding": "<id of an open finding>"', '"reason": "<why>"'])
        return "{" + ", ".join(head + [f'"{f}": ...' for f in req] + [f'optional "{f}": ...' for f in opt]) + "}"

    def _text(self, tool, call, *fields):
        for f in fields:
            if not isinstance(call[f], str) or not call[f].strip():
                raise Refuse(f"{tool}: {f} must be a non-empty text")

    def _need_part(self, tool, call, field, why=""):
        k = call[field]
        if not isinstance(k, str) or not self.part(k):
            raise Refuse(f"{tool}: {field} {k!r} is not a part{why}. Parts now: {', '.join(self.keys())}")
        return self.part(k)

    def _set_places(self, lab, new):
        old = self.placements[lab]["places"]
        self.placements[lab]["places"] = new
        if lab.startswith("C"):  # a criterion's place is also the part's list of criteria
            for k in old:
                if k not in new and self.part(k) and lab in self.part(k)["criteria"]:
                    self.part(k)["criteria"].remove(lab)
            for k in new:
                if k not in old and self.part(k) and lab not in self.part(k)["criteria"]:
                    self.part(k)["criteria"].append(lab)
            if WHOLE in old and WHOLE not in new and lab in self.criteria_whole:
                self.criteria_whole.remove(lab)
            if WHOLE in new and WHOLE not in old and lab not in self.criteria_whole:
                self.criteria_whole.append(lab)

    def _drop_part(self, k):
        self.parts = [p for p in self.parts if p["key"] != k]
        for g in self.groups:
            g["parts"] = [x for x in labels_of(g.get("parts")) if x != k]

    def _merge_parts(self, a):
        keep = self._need_part("merge_parts", a, "keep")
        drop = self._need_part("merge_parts", a, "drop")
        if keep is drop:
            raise Refuse("merge_parts: keep and drop are the same part. Send two different part keys")
        gk, gd = self.group_of(keep["key"]), self.group_of(drop["key"])
        if (gk or {}).get("key") != (gd or {}).get("key"):
            raise Refuse(f"merge_parts: {self.name(keep['key'])} is in {gk['title'] if gk else 'no group'} and {self.name(drop['key'])} is in "
                         f"{gd['title'] if gd else 'no group'}. Only parts of the same group can be merged; settle the finding another way")
        kk, dk = keep["key"], drop["key"]
        keep["from"] = list(dict.fromkeys(labels_of(keep.get("from")) + labels_of(drop.get("from"))))
        keep["criteria"] = list(dict.fromkeys(labels_of(keep.get("criteria")) + labels_of(drop.get("criteria"))))
        n = 0
        for lab, e in self.placements.items():
            if dk in e["places"]:
                self._set_places(lab, swap_place(e["places"], dk, kk))
                n += 1
        for q in self.returned_as:
            if isinstance(q, dict) and dk in labels_of(q.get("parts")):
                q["parts"] = swap_place(labels_of(q["parts"]), dk, kk)
        if drop.get("buyer_words") and drop["buyer_words"] != keep.get("buyer_words"):
            keep["buyer_words"] = " / ".join(x for x in (keep.get("buyer_words"), drop["buyer_words"]) if x)
        note = ""
        if keep.get("proposed") and not drop.get("proposed"):
            keep["proposed"] = False
            note = f"; {kk} is now the buyer's part"
        else:
            keep["proposed"] = bool(keep.get("proposed") and drop.get("proposed"))
        self._drop_part(dk)
        self.gone[dk] = kk
        return f"Merged {self.name(dk)} into {self.name(kk)}; {n} item(s) now placed at {kk}{note}"

    def _move_part(self, a):
        p = self._need_part("move_part", a, "part")
        after = a["after"]
        if not isinstance(after, str) or (after != "start" and (not self.part(after) or after == p["key"])):
            raise Refuse(f"move_part: after {after!r} must be another part key or \"start\". Parts now: {', '.join(self.keys())}")
        gp = self.group_of(p["key"])
        if after != "start" and (self.group_of(after) or {}).get("key") != (gp or {}).get("key"):
            ga = self.group_of(after)
            raise Refuse(f"move_part: {self.name(p['key'])} is in {gp['title'] if gp else 'no group'} and {self.name(after)} is in "
                         f"{ga['title'] if ga else 'no group'}; a move may not put a part into or out of a group. Name a part of the same group")
        order = self.keys()
        if after == "start":
            mates = [q["key"] for q in self.seq_of(p["key"]) if q is not p]
            if not mates:
                raise Refuse(f"move_part: {self.name(p['key'])} has no other part to move before")
            if self.seq_of(p["key"])[0] is p:
                raise Refuse(f"move_part: {self.name(p['key'])} is already first")
            self.parts.remove(p)
            self.parts.insert([q["key"] for q in self.parts].index(mates[0]), p)
        else:
            i = order.index(p["key"])
            if i > 0 and order[i - 1] == after:
                raise Refuse(f"move_part: {self.name(p['key'])} is already right after {self.name(after)}")
            self.parts.remove(p)
            self.parts.insert([q["key"] for q in self.parts].index(after) + 1, p)
        for g in self.groups:
            g["parts"] = [k for k in self.keys() if k in labels_of(g.get("parts"))]
        return f"Moved {self.name(p['key'])} to {'the start' if after == 'start' else 'right after ' + self.name(after)}"

    def _labels_ok(self, tool, labels):
        if not isinstance(labels, list) or not labels or any(not isinstance(x, str) for x in labels):
            raise Refuse(f'{tool}: labels must be a non-empty list of item labels, for example ["R12", "R13"]')
        if len(set(labels)) != len(labels):
            raise Refuse(f"{tool}: a label is repeated in labels ({', '.join(x for x, n in collections.Counter(labels).items() if n > 1)}). Name each item once")

    def _words(self, tool, a, missing):
        """The verified buyer's words of a call that takes items out of a place: {"buyer_words", "found_in"}."""
        q = a.get("buyer_words")
        if not isinstance(q, str) or not q.strip():
            raise Refuse(f"{tool}: {missing}")
        ok, ref = self.find_quote(q)
        if not ok:
            raise Refuse(f"{tool}: {ref}")
        return {"buyer_words": q.strip(), "found_in": ref}

    def _move_items(self, a):
        labels, frm, to = a["labels"], a["from"], a["to"]
        self._labels_ok("move_items", labels)
        if not isinstance(frm, str) or not isinstance(to, str):
            raise Refuse('move_items: from and to must each be one place: a part key, a group key or "whole"')
        if frm == to:
            raise Refuse("move_items: from and to are the same place. Name the place the items are at now, and the place they should go to")
        if to not in self.targets():
            raise Refuse(f"move_items: to {to!r} is not a part, a group or \"whole\". Choose one of: {', '.join(self.targets())}")
        if self.part(to) and self.returned_names(to):
            raise Refuse(f"move_items: {self.name(to)} is returned as the file \"{'; '.join(self.returned_names(to))}\", whose content was not given: "
                         f"items cannot be taken out of {frm} into it. Use add_place to place them there as well, or ask the customer")
        ev = self._words("move_items", a, "taking an item out of a part needs the buyer's words that show it does not belong there, copied exactly "
                                          '("buyer_words"). To place it somewhere as well, use add_place; when the documents do not settle it, ask the customer')
        unknown = [x for x in labels if x not in self.placements]
        if unknown:
            raise Refuse(f"move_items: {', '.join(unknown)} is not an item that is placed anywhere. Use item labels from the findings")
        notat = [x for x in labels if frm not in self.placements[x]["places"]]
        if notat:
            raise Refuse(f"move_items: not placed at {frm}: " + "; ".join(f"{x} is at {', '.join(self.placements[x]['places']) or self.placements[x]['status'] or 'nowhere'}" for x in notat)
                         + ". Send from as a place the item is at now")
        if to == WHOLE:
            multi = [x for x in labels if len(self.placements[x]["places"]) > 1]
            if multi:
                raise Refuse(f'move_items: "whole" stands alone, but {", ".join(multi)} also sit(s) at another place. Send those items to a part, or leave them out')
        for x in labels:
            self._set_places(x, [to] if to == WHOLE else swap_place(self.placements[x]["places"], frm, to))
            self.moved.add(x)
        self.n_moved += len(labels)
        self.evidence = ev
        return (f"Moved {len(labels)} item(s) ({', '.join(labels[:6])}{', ...' if len(labels) > 6 else ''}) from {self.name(frm)} to {self.name(to)}"
                f" (the buyer's words: \"{ev['buyer_words']}\")")

    def _add_place(self, a):
        t = "add_place"
        labels, to = a["labels"], a["to"]
        self._labels_ok(t, labels)
        if not isinstance(to, str) or to not in self.targets():
            raise Refuse(f'{t}: to {to!r} is not a part, a group or "whole". Choose one of: {", ".join(self.targets())}')
        unknown = [x for x in labels if x not in self.placements]
        if unknown:
            raise Refuse(f"{t}: {', '.join(unknown)} is not an item that is placed anywhere. Use item labels from the findings")
        nowhere = [x for x in labels if not self.placements[x]["places"]]
        if nowhere:
            raise Refuse(f"{t}: {', '.join(nowhere)} sit(s) nowhere now, so there is no place to add to. Settle the finding another way, or ask the customer")
        there = [x for x in labels if to in self.placements[x]["places"]]
        if there:
            raise Refuse(f"{t}: {', '.join(there)} already sit(s) at {self.name(to) if self.part(to) else to}; nothing was applied. Send only items that do not sit there")
        whole = [x for x in labels if WHOLE in self.placements[x]["places"]]
        if to == WHOLE:
            multi = [x for x in labels if self.placements[x]["places"]]
            raise Refuse(f'{t}: "whole" stands alone, but {", ".join(multi)} already sit(s) at another place. Send to as a part key')
        if whole:
            raise Refuse(f'{t}: {", ".join(whole)} sit(s) at "whole", which stands alone, so no part can be added. Settle the finding another way')
        for x in labels:
            self._set_places(x, self.placements[x]["places"] + [to])
        self.n_added += len(labels)
        return f"Also placed {len(labels)} {'item' if len(labels) == 1 else 'items'} ({', '.join(labels[:6])}{', ...' if len(labels) > 6 else ''}) at {self.name(to) if self.part(to) else to}"

    def _remove_place(self, a):
        t = "remove_place"
        labels, frm = a["labels"], a["from"]
        self._labels_ok(t, labels)
        if not isinstance(frm, str) or frm not in self.targets():
            raise Refuse(f'{t}: from {frm!r} is not a part, a group or "whole". Choose one of: {", ".join(self.targets())}')
        unknown = [x for x in labels if x not in self.placements]
        if unknown:
            raise Refuse(f"{t}: {', '.join(unknown)} is not an item that is placed anywhere. Use item labels from the findings")
        notat = [x for x in labels if frm not in self.placements[x]["places"]]
        if notat:
            raise Refuse(f"{t}: not placed at {frm}: " + "; ".join(f"{x} is at {', '.join(self.placements[x]['places']) or self.placements[x]['status'] or 'nowhere'}" for x in notat)
                         + ". Send from as a place the item is at now")
        alone = [x for x in labels if len(self.placements[x]["places"]) < 2]
        if alone:
            raise Refuse(f"{t}: {', '.join(alone)} {'has' if len(alone) == 1 else 'have'} no other place: use move_items, or ask the customer")
        ev = self._words(t, a, "taking an item out of a part needs the buyer's words that show it does not belong there, copied exactly "
                               '("buyer_words"). When the documents do not settle it, ask the customer, or leave the item where it is')
        for x in labels:
            self._set_places(x, [p for p in self.placements[x]["places"] if p != frm])
            self.moved.add(x)
        self.n_removed += len(labels)
        self.evidence = ev
        return (f"Took {len(labels)} {'item' if len(labels) == 1 else 'items'} ({', '.join(labels[:6])}{', ...' if len(labels) > 6 else ''}) out of "
                f"{self.name(frm) if self.part(frm) else frm} (the buyer's words: \"{ev['buyer_words']}\")")

    def _set_returned_as(self, a):
        t = "set_returned_as"
        fp = self._need_part(t, a, "file_part")
        if fp["kind"] not in FILE_KINDS:
            raise Refuse(f"{t}: {self.name(fp['key'])} is a {fp['kind']}, not a form, attachment or table. Only a file the buyer wants completed or attached can be marked as a returned file")
        if fp.get("proposed"):
            raise Refuse(f"{t}: {self.name(fp['key'])} is a proposed part, not the buyer's: remove it with remove_part instead")
        ps = a["parts"]
        if not isinstance(ps, list) or not ps or any(not isinstance(x, str) for x in ps):
            raise Refuse(f'{t}: parts must be a non-empty list of part keys, for example ["S5"]')
        bad = [x for x in ps if x == fp["key"] or not self.part(x)]
        if bad or len(set(ps)) != len(ps):
            raise Refuse(f"{t}: parts must be other existing parts, each once; wrong: {', '.join(bad) or 'a repeat'}. Parts now: {', '.join(k for k in self.keys() if k != fp['key'])}")
        self._text(t, a, "name", "why")
        if not isinstance(a["items_to"], str) or a["items_to"] not in ps:
            raise Refuse(f"{t}: items_to {a['items_to']!r} must be one of the parts you named ({', '.join(ps)}): it is where the items placed at the file go")
        if any(fp["key"] in labels_of(q.get("parts")) for q in self.returned_as if isinstance(q, dict)):
            raise Refuse(f"{t}: {self.name(fp['key'])} is itself named as a part answered by a returned file; settle that finding first or use another tool")
        k, to = fp["key"], a["items_to"]
        for lab in labels_of(fp.get("from")) or [""]:
            self.returned_as.append({"label": lab, "name": a["name"].strip(), "parts": list(ps), "why": a["why"].strip()})
        n = 0
        for lab, e in self.placements.items():
            if k in e["places"]:
                self._set_places(lab, swap_place(e["places"], k, to))
                n += 1
        self.part(to)["criteria"] = list(dict.fromkeys(labels_of(self.part(to).get("criteria")) + labels_of(fp.get("criteria"))))
        if fp.get("buyer_words"):
            for x in ps:
                q = self.part(x)
                if fp["buyer_words"] not in (q.get("buyer_words") or ""):
                    q["buyer_words"] = " / ".join(y for y in (q.get("buyer_words"), fp["buyer_words"]) if y)
        self._drop_part(k)
        self.gone[k] = to
        return f"{self.name(k)} is no longer a part: it is the file {a['name'].strip()!r} that answers {', '.join(ps)}; {n} item(s) now at {to}"

    def _add_part(self, a):
        t = "add_part"
        self._text(t, a, "title")
        if a["title"].strip().lower() in (p["title"].strip().lower() for p in self.parts):
            raise Refuse(f"{t}: a part titled {a['title']!r} already exists. Use another title, or settle the finding another way")
        if a["kind"] not in PART_KINDS:
            raise Refuse(f"{t}: kind {a['kind']!r} is not one of {', '.join(PART_KINDS)}")
        after = a["after"]
        if not isinstance(after, str) or (after not in ("start", "end") and not self.part(after)):
            raise Refuse(f"{t}: after {after!r} must be a part key, \"start\" or \"end\". Parts now: {', '.join(self.keys())}")
        if after not in ("start", "end") and self.group_of(after):
            raise Refuse(f"{t}: {self.name(after)} is inside a group, and a new part cannot be put into a group. Use \"end\" or a part that is in no group")
        self.max_key += 1
        p = {"key": f"S{self.max_key}", "title": a["title"].strip(), "kind": a["kind"], "proposed": True, "from": [], "limit": "", "criteria": [],
             "cite": [], "note": "", "buyer_words": ""}
        i = 0 if after == "start" else len(self.parts) if after == "end" else self.keys().index(after) + 1
        self.parts.insert(i, p)
        return f"Added the proposed {a['kind']} {self.name(p['key'])} {'at the start' if after == 'start' else 'at the end' if after == 'end' else 'after ' + self.name(after)}"

    def _remove_part(self, a):
        t = "remove_part"
        p = self._need_part(t, a, "part")
        k = p["key"]
        if not p.get("proposed"):
            raise Refuse(f"{t}: {self.name(k)} is one of the buyer's parts: merge it or mark it as returned in a file instead")
        if labels_of(p.get("from")):
            raise Refuse(f"{t}: {self.name(k)} carries the buyer's items {', '.join(p['from'])}; merge it into another part instead")
        if any(k in labels_of(q.get("parts")) for q in self.returned_as if isinstance(q, dict)):
            raise Refuse(f"{t}: a returned file is named as answering {self.name(k)}; settle that first")
        placed = self.at(k)
        to = a.get("items_to")
        if placed and to is None:
            raise Refuse(f"{t}: {len(placed)} item(s) are placed at {self.name(k)} ({', '.join(placed[:8])}{', ...' if len(placed) > 8 else ''}). Send items_to: another part key or \"whole\"")
        if to is not None:
            if not isinstance(to, str) or to == k or (to != WHOLE and not self.part(to)):
                raise Refuse(f"{t}: items_to {to!r} must be another existing part key or \"whole\". Parts now: {', '.join(x for x in self.keys() if x != k)}")
            if to == WHOLE:
                multi = [x for x in placed if len(self.placements[x]["places"]) > 1]
                if multi:
                    raise Refuse(f'{t}: "whole" stands alone, but {", ".join(multi)} also sit(s) at another place. Send items_to as a part key')
        for lab in placed:
            self._set_places(lab, [WHOLE] if to == WHOLE else swap_place(self.placements[lab]["places"], k, to))
        self._drop_part(k)
        if to and to != WHOLE:
            self.gone[k] = to
        return f"Removed the proposed part {self.name(k)}" + (f"; {len(placed)} item(s) moved to {to}" if placed else "")

    def option_label(self, k):
        p = self.part(k)
        return p["title"] + (f" (returned as {'; '.join(self.returned_names(k))})" if self.returned_names(k) else "") + (" (proposed)" if p.get("proposed") else "")

    def _ask_customer(self, a):
        t = "ask_customer"
        q, kind, opts = a["question"], a["kind"], a["options"]
        if kind != "part":
            raise Refuse(f'{t}: kind must be "part" (the options are keys of parts of the outline); got {kind!r}')
        if not isinstance(opts, list) or any(not isinstance(x, str) for x in opts):
            raise Refuse(f"{t}: options must be a list of part keys")
        if not 2 <= len(opts) <= 12:
            why = "; with one option, there is nothing to ask: go on with it" if len(opts) == 1 else "; with none, there is nothing to ask" if not opts else "; keep the 12 most likely"
            raise Refuse(f"{t}: options: give 2 to 12 part keys to choose between, not {len(opts)}{why}")
        rep = [o for o in dict.fromkeys(opts) if opts.count(o) > 1]
        if rep:
            raise Refuse(f"{t}: options: {', '.join(rep)} given twice; every option must be different")
        unknown = [o for o in opts if not self.part(o)]
        if unknown:
            raise Refuse(f"{t}: options: no part {', '.join(repr(u) for u in unknown)}; use part keys of the outline ({', '.join(self.keys())})")
        if not isinstance(q, str) or q != q.strip():
            raise Refuse(f"{t}: question: must be text with no space at the start or end; send the question alone")
        if not 10 <= len(q) <= 200:
            raise Refuse(f"{t}: question: it is {len(q)} characters; give 10 to 200, one short question")
        if not q.endswith("?"):
            raise Refuse(f'{t}: question: must end with "?"; ask one question the buttons answer, for example "Which part answers this?"')
        if "[[" in q:
            raise Refuse(f"{t}: question: must not contain a [[ marker; write plain words, the card shows the options")
        for o in opts:
            for nm in (o, self.part(o)["title"]):
                if re.search(r"(?<![\w.-])" + re.escape(nm) + r"(?![\w-])", q, re.I):
                    raise Refuse(f"{t}: question: must not name the option {nm}; the card shows every option, so ask without listing them, "
                                 'for example "Which part answers this?"')
        f = self.findings[a["finding"]]
        if any(x["finding"] == f["id"] for x in self.questions):
            raise Refuse(f"{t}: finding {f['id']} already has a question; one question per finding")
        f["state"], f["reason"] = "asked", a["reason"].strip()
        self.questions.append({"question": q, "kind": "part", "options": [{"key": o, "label": self.option_label(o)} for o in opts],
                               "finding": f["id"], "reason": a["reason"].strip()})
        return f"Asked the customer: {q} Options: {', '.join(opts)}"

    def _no_change(self, a):
        f = self.findings[a["finding"]]
        f["state"], f["reason"] = "left", a["reason"].strip()
        return f"Left {f['id']} as it is: {a['reason'].strip()}"

    def _read_section(self, a):
        h = self.headings.get(a["heading"]) if isinstance(a["heading"], str) else None
        if not h:
            raise Refuse("read_section: not a heading ref you were given")
        lines = [u for u in self.units_by_doc.get(h["doc_no"], []) if u.get("section", "") == h["title"]]
        out = [f"{h['ref']} {cell(h['title'])}: {min(len(lines), READ_LINES)} of {len(lines)} lines"]
        out += [f"{u['id']} | {cell(u['text'])[:600]}" for u in lines[:READ_LINES]]
        return "\n".join(out)


# ---- model checks (run once) and the repair loop
def review_all_input(draft):
    L = ["THE PARTS, in order (key | title | kind | buyer's or proposed | returned as | the buyer's words)"]
    for p in draft.parts:
        L.append(" | ".join([p["key"], cell(p["title"]), p["kind"], "proposed" if p.get("proposed") else "buyer's",
                             cell("; ".join(draft.returned_names(p["key"])) or "none"), cell(p.get("buyer_words") or "none")]))
    return "\n".join(L)


def review_part_input(draft, p):
    """What the placing step had, and the result: the part, the other parts with the buyer's words, and for each item placed here
    its heading, its compliance-matrix hint and every place it sits now."""
    k = p["key"]
    L = ["THE PART", " | ".join([k, cell(p["title"]), p["kind"], "proposed" if p.get("proposed") else "buyer's"]),
         f"RETURNED AS: {'; '.join(draft.returned_names(k)) or 'none'}", f"THE BUYER'S WORDS FOR IT: {cell(p.get('buyer_words') or 'none')}", "",
         "ITEMS PLACED IN IT (label | kind | the heading it comes from | text | compliance matrix says | sits now at)"]
    for lab in draft.at(k):
        info = draft.items_info.get(lab, {})
        L.append(f"{lab} | {info.get('kind', '')} | {cell(info.get('heading') or 'heading not known')} | {cell(info.get('text', ''))[:500]} | "
                 f"compliance matrix says: {cell(info.get('hint') or 'nothing')} | sits now at: {cell(draft.where_text(lab))}")
    L += ["", "THE OTHER PARTS (key | title | kind | the buyer's words)"]
    L += [f"{q['key']} | {cell(q['title'])} | {q['kind']} | {cell(q.get('buyer_words') or 'none')}" for q in draft.parts if q["key"] != k]
    return "\n".join(L)


async def review(run_, draft):
    """V1 and V2: model checks, run once. Their findings are validated here; an entry that is not valid is dropped and logged."""
    dropped, found = [], []
    keys = draft.keys()

    async def v1():
        ans, _ = await run_.call("4b-review-V1", TEXT_V + OUT_V, review_all_input(draft), "OUTLINE_REVIEW")
        return ans

    sem = asyncio.Semaphore(PLAN_AT_ONCE)
    withitems = [p for p in draft.parts if draft.at(p["key"])]

    async def v2(p):
        async with sem:
            ans, _ = await run_.call(f"4b-review-{p['key']}", TEXT_R + OUT_R, review_part_input(draft, p), "OUTLINE_REVIEW")
            return p, ans

    first, *rest = await asyncio.gather(v1(), *(v2(p) for p in withitems))
    for kind, lst in (("same", (first or {}).get("same") if isinstance(first, dict) else None),
                      ("file_of", (first or {}).get("file_of") if isinstance(first, dict) else None)):
        for e in (lst if isinstance(lst, list) else []):
            ps = e.get("parts") if isinstance(e, dict) else None
            why = cell(e.get("why", "")) if isinstance(e, dict) else ""
            if kind == "same":
                if not (isinstance(ps, list) and len(ps) == 2 and all(isinstance(x, str) and x in keys for x in ps) and ps[0] != ps[1]):
                    dropped.append({"check": "M1", "entry": e, "why": "not two different part keys that exist"})
                    continue
                found.append({"id": fid("M1", ps), "check": "M1", "parts": list(ps), "labels": [], "evidence": why,
                              "what": f"{draft.name(ps[0])} and {draft.name(ps[1])} look like the same thing" + ("" if e.get("certain") is not False else " (not certain)")})
            else:
                fl = e.get("file") if isinstance(e, dict) else None
                if not (isinstance(fl, str) and fl in keys and isinstance(ps, list) and ps and all(isinstance(x, str) and x in keys and x != fl for x in ps)):
                    dropped.append({"check": "M2", "entry": e, "why": "file or parts is not an existing part key"})
                    continue
                found.append({"id": fid("M2", [fl, *ps]), "check": "M2", "parts": [fl, *ps], "labels": [], "evidence": why,
                              "what": f"{draft.name(fl)} looks like the file that answers {', '.join(ps)}, so it should not be a part of its own"
                                      + ("" if e.get("certain") is not False else " (not certain)")})
    adds, removes = collections.OrderedDict(), collections.OrderedDict()
    for p, ans in rest:
        lst = ans.get("findings") if isinstance(ans, dict) else None
        for e in (lst if isinstance(lst, list) else []):
            lab, act, to = (e.get("label"), e.get("action"), e.get("to")) if isinstance(e, dict) else (None, None, None)
            to = "" if to is None else to
            ev = None
            if not (isinstance(lab, str) and isinstance(act, str) and isinstance(to, str)):
                why = "label, action or to is missing or is not text"
            elif act not in ("add", "remove"):
                why = f"action {act!r} is not add or remove"
            elif lab not in draft.placements:
                why = f"{lab} is not an item"
            elif p["key"] not in draft.placements[lab]["places"]:
                why = f"{lab} is not placed at {p['key']}"
            elif to == p["key"]:
                why = "to is the part itself"
            elif act == "add" and to not in keys:
                why = f"{to or 'to'} is not an existing part to add the item to"
            elif act == "add" and to in draft.placements[lab]["places"]:
                why = f"{lab} already sits at {to}"
            elif act == "add" and WHOLE in draft.placements[lab]["places"]:
                why = f"{lab} sits at the whole response, which stands alone"
            elif act == "remove" and to and to not in keys:
                why = f"{to} is not an existing part"
            elif act == "remove" and not to and len(draft.placements[lab]["places"]) < 2:
                why = f"{lab} has no other place, so it cannot be taken out without saying where it goes"
            else:
                ok, ref = draft.find_quote(e.get("buyer_words"))
                why = "" if ok else ref
                ev = {"buyer_words": one_line(e["buyer_words"]), "found_in": ref} if ok else None
            if why:
                dropped.append({"check": "M3" if act == "add" else "M4", "part": p["key"], "entry": e, "why": why})
                continue
            g = (adds if act == "add" else removes).setdefault((p["key"], to), {"labels": [], "why": [], "quotes": {}})
            if lab not in g["labels"]:
                g["labels"].append(lab)
                g["quotes"][lab] = ev
                g["why"].append(f'{lab}: "{ev["buyer_words"]}" ({cell(e.get("why", ""))})')
    for (frm, to), g in adds.items():
        found.append({"id": fid("M3", [frm, to]), "check": "M3", "parts": [frm, to], "labels": g["labels"], "evidence": " ".join(g["why"]), "quotes": g["quotes"],
                      "what": f"{len(g['labels'])} item(s) at {draft.name(frm)} are also answered at {draft.name(to)}, where they do not sit: place them there as well"})
    for (frm, to), g in removes.items():
        found.append({"id": fid("M4", [frm, to]), "check": "M4", "parts": [frm] + ([to] if to else []), "labels": g["labels"], "evidence": " ".join(g["why"]),
                      "quotes": g["quotes"],
                      "what": f"{len(g['labels'])} item(s) at {draft.name(frm)} do not belong there by the buyer's words" + (f" (they belong at {draft.name(to)})" if to else "")})
    draft.add_model_findings(found)
    return dropped


async def repair_outline(run_, draft):
    """Step 4b. Returns the "repair" part of the report."""
    before = draft.snapshot()
    draft.refresh()
    dropped = await review(run_, draft)
    draft.refresh()
    last, turns = [], 0
    for turn in range(1, REPAIR_TURNS + 1):
        if not draft.open_findings():
            break
        ans, raw = await run_.call(f"4b-repair-{turn}", TEXT_H + OUT_H, draft.message(turn, last), "OUTLINE_REPAIR")
        turns = turn
        last = []
        calls = ans.get("calls") if isinstance(ans, dict) else None
        if not isinstance(calls, list):
            run_.fault(f"4b-repair-{turn}", "the answer has no list of calls")
            last = ['your answer was not usable: send JSON only, exactly {"calls": [...]}; nothing was applied']
            continue
        if not calls:
            break
        edited = False
        for n, call in enumerate(calls, 1):
            kind, text_ = draft.apply(call, turn)
            tool = call.get("tool") if isinstance(call, dict) else "?"
            if kind == "applied":
                edited = True
                last.append(f"call {n} {tool} applied: {text_}")
            elif kind == "read":
                last.append(f"call {n} {tool} result: {text_}")
            else:
                last.append(f"call {n} {tool} REFUSED: {text_}")
        if edited:
            draft.refresh()
    fs = list(draft.findings.values())
    cnt = collections.Counter(f["state"] for f in fs)
    after = draft.snapshot()
    moved = sum(1 for lab, e in after["placements"].items() if set(e["places"]) != set(before["placements"][lab]["places"]))
    return {"turns": turns, "findings": fs,
            "changes": [{k: c[k] for k in ("turn", "tool", "finding", "reason", "did", "buyer_words", "found_in") if k in c} for c in draft.changes],
            "refusals": [{"turn": r["turn"], "call": r["call"], "message": r["message"]} for r in draft.refusals],
            "questions": draft.questions, "review_dropped": dropped, "parts_before": len(before["parts"]), "parts_after": len(after["parts"]),
            "moved_items": moved, "places_added": draft.n_added, "places_removed": draft.n_removed, "items_moved": draft.n_moved, "counts": dict(cnt), "before_titles": [(p["key"], p["title"]) for p in before["parts"]],
            "after_titles": [(p["key"], p["title"]) for p in after["parts"]]}


# ---------------------------------------------------------------- fake client
class FakeClient:
    """Returns valid JSON built from the user message, with planted faults (see PLANTED)."""

    def __init__(self):
        self.log = CallLog()
        self.model = "fake"
        self.split_done = False
        self.find_calls = 0

    async def ask(self, system, user, purpose="", *, effort=None):
        self.log.record(purpose, "fake", Usage(len(system + user) // 4, 0, 100), seconds=0.01)
        if system.startswith("You are a proposal manager reading the buyer's documents"):
            return self._find(user)
        if system.startswith("You are a proposal manager planning the response"):
            return self._structure(user)
        if system.startswith("You are a proposal manager. You are given the parts"):
            return self._place(user)
        if system.startswith("You are a proposal manager checking the draft outline"):
            return self._review_all(user)
        if system.startswith("You are a proposal manager checking one part"):
            return self._review_part(user)
        if system.startswith("You are a proposal manager correcting the draft outline"):
            return self._repair(user)
        return self._plan(user)

    def _review_all(self, user):
        keys = re.findall(r"^(S\d+) \|", user, re.M)
        same = [{"parts": keys[-2:], "why": "fake: the buyer names it twice", "certain": True}] if len(keys) >= 5 else []
        return json.dumps({"same": same, "file_of": []})

    def _review_part(self, user):
        key = re.search(r"THE PART\n(S\d+) \|", user).group(1)
        rows = re.findall(r"^([RCG]\d+) \|.* \| sits now at: (.*)$", user.split("ITEMS PLACED IN IT", 1)[1].split("THE OTHER PARTS", 1)[0], re.M)
        others = re.findall(r"^(S\d+) \|", user.split("THE OTHER PARTS", 1)[1], re.M)
        out = []
        if rows and others and not getattr(self, "misplaced_done", False):
            self.misplaced_done = True
            lab, sits = rows[0]
            nxt = next((o for o in others if int(o[1:]) > int(key[1:]) and o + " " not in sits + " "), None) or next((o for o in others if o + " " not in sits + " "), None)
            words = re.search(r"THE BUYER'S WORDS FOR IT: (.*)", user).group(1).strip()
            if nxt:
                out.append({"label": lab, "action": "add", "to": nxt, "why": "fake: the buyer's words say it is also answered there", "buyer_words": words[:60]})
            if len(words) >= 12 and words != "none" and len(rows) > 1:
                lab2, sits2 = rows[1]
                if ";" in sits2:  # it has another place: removed from this one with no new place
                    out.append({"label": lab2, "action": "remove", "to": "", "why": "fake: the buyer's words show it does not belong here", "buyer_words": words[:60]})
                else:
                    to2 = next((o for o in others if o + " " not in sits2 + " "), "")
                    out.append({"label": lab2, "action": "remove", "to": to2, "why": "fake: the buyer's words show it does not belong here", "buyer_words": words[:60]})
        return json.dumps({"findings": out})

    @staticmethod
    def _block(user, header):
        lines = user.split("\n")
        at = next(i for i, l in enumerate(lines) if l.startswith(header))
        out = []
        for l in lines[at + 1:]:
            if not l.strip():
                break
            out.append(l)
        return out

    def _repair(self, user):
        turn = int(re.search(r"^TURN (\d+) OF", user, re.M).group(1))
        rows = [l.split(" | ") for l in self._block(user, "OPEN FINDINGS") if not l.startswith("(none")]
        fs = [{"id": r[0], "check": r[1], "parts": r[3].split(", ") if r[3] != "none" else [], "labels": re.findall(r"[RCG]\d+", r[4])} for r in rows]
        parts = [l.split(" | ") for l in self._block(user, "THE PARTS")]
        proposed = {p[0]: p[3] == "proposed" for p in parts}
        groups = [l.split(" | ") for l in self._block(user, "GROUPS")] if "\nGROUPS" in user else []
        cls = lambda k: next((g[0] for g in groups if k in g[2].split(", ")), None)
        calls = []
        if not fs:
            return json.dumps({"calls": []})
        if turn == 1:
            keys = [p[0] for p in parts]
            lab0 = fs[0]["labels"][0] if fs[0]["labels"] else "R9999"
            at0 = next((l.split(" | ")[1].split(" ")[0] for l in self._block(user, "ITEMS NAMED") if l.startswith(lab0 + " |")), keys[0])
            calls.append({"tool": "move_items", "finding": fs[0]["id"], "reason": "fake: a deliberately bad call: no buyer_words", "labels": [lab0],
                          "from": at0, "to": next((k for k in keys if k != at0), keys[0])})
            hs = re.findall(r"^(H\d+) \|", user, re.M)
            if hs:
                calls.append({"tool": "read_section", "heading": hs[0]})
            return json.dumps({"calls": calls})
        for f in fs:
            base = {"finding": f["id"], "reason": f"fake: settles {f['check']}"}
            c, ps = f["check"], f["parts"]
            if turn == 2 and c == "M1":
                calls.append({"tool": "merge_parts", "keep": ps[0], "drop": ps[1], **base})
            elif turn == 2 and c == "M3":
                calls.append({"tool": "add_place", "labels": f["labels"], "to": ps[1], **base})
            elif turn == 2 and c == "M4":
                items_ = {l.split(" | ")[0]: l.split(" | ") for l in self._block(user, "ITEMS NAMED")}
                evid = next((r[5] for r in rows if r[0] == f["id"]), "")
                multi = [x for x in f["labels"] if x in items_ and ";" in items_[x][1]]
                q = re.search(r'%s: "(.*?)" \(' % re.escape(multi[0]), evid) if multi else None
                if q:
                    calls.append({"tool": "remove_place", "labels": multi[:1], "from": ps[0], "buyer_words": q.group(1), **base})
                else:
                    calls.append({"tool": "no_change", **base})
            elif turn == 2 and c == "K1":
                mates = [p[0] for p in parts if cls(p[0]) == cls(ps[0]) and not proposed[p[0]]]
                calls.append({"tool": "move_part", "part": ps[0], "after": mates[-1], **base})
            elif turn == 2 and c == "K2":
                calls.append({"tool": "remove_part", "part": ps[0], **base})
            elif turn == 2 and c == "K3":
                other = next((p[0] for p in parts if p[0] != ps[0]), ps[0])
                calls.append({"tool": "ask_customer", "question": "Which part answers the section the buyer names?", "kind": "part",
                              "options": [ps[0], other], **base})
            else:
                calls.append({"tool": "no_change", **base})
        return json.dumps({"calls": calls})

    def _find(self, user):
        self.find_calls += 1
        refs = re.findall(r"^(d\d+:\S+) \|", user, re.M)
        first = self.find_calls == 1
        parts = [{"title": "Technical response", "kind": "section", "contains": "fake", "answers": "", "group": "",
                  "cite": [refs[0]]},
                 {"title": "Certification form", "kind": "form", "contains": "fake", "answers": "", "group": "",
                  "cite": [refs[1] if len(refs) > 1 else refs[0]]}]
        if first:
            parts[1]["cite"] = ["d1:p99.9"]  # planted: a cite that is not a line given
        return json.dumps({"prescribed": "yes", "why": "fake", "order_rule": "", "parts": parts})

    def _structure(self, user):
        plabels = re.findall(r"^(P\d+) \|", user, re.M)
        crit = re.findall(r"^(C\d+) \|", user, re.M)
        not_c = crit[-1:] if len(crit) >= 3 else []  # one is not a scoring criterion
        whole = crit[-2:-1] if len(crit) >= 4 else []  # one scores the whole response
        in_parts = crit[:len(crit) - len(not_c) - len(whole)]
        ret_lab = plabels[-1] if len(plabels) >= 4 else None  # exercises returned_as: the last P label is a file S1 is returned as
        if ret_lab:
            plabels = plabels[:-1]
        parts = [{"key": "S1", "title": "Technical response", "kind": "section", "proposed": not plabels, "from": plabels[:1],
                  "limit": "20 pages", "criteria": in_parts[:3], "cite": ["H1"], "note": ""},
                 {"key": "S2", "title": "Price proposal", "kind": "section", "proposed": True, "from": [], "limit": "", "criteria": in_parts[3:],
                  "cite": [], "note": ""},
                 {"key": "S3", "title": "Certification form", "kind": "form", "from": plabels[1:2], "proposed": len(plabels) < 2, "limit": "",
                  "criteria": [], "cite": ["T1"], "note": ""}]
        for extra in plabels[2:]:  # every P label exactly once
            parts.append({"key": f"S{len(parts) + 1}", "title": f"From {extra}", "kind": "section", "proposed": False, "from": [extra],
                          "limit": "", "criteria": [], "cite": [], "note": ""})
        atts = [{"ref": "T1", "what": "a table", "decision": "send back", "as": "table", "part": "S3", "reason": "fake"},
                {"ref": "H1", "what": "a heading", "decision": "read only", "as": "", "part": "", "reason": "fake"}]
        groups = [{"key": "V1", "title": "Group 1: Technical", "parts": ["S1", "S2"]}]
        return json.dumps({"source": "buyer", "why": "fake", "parts": parts, "criteria_whole": whole,
                           "not_criteria": [{"label": c, "reason": "fake: how the evaluation is run"} for c in not_c],
                           "attachments": atts, "groups": groups,
                           "returned_as": ([{"label": ret_lab, "name": "Fake response template.xlsx", "parts": ["S1"],
                                             "why": "fake: the buyer says S1 is answered in it"}] if ret_lab else []),
                           "not_parts": []})

    def _place(self, user):
        labels = re.findall(r"^([RCG]\d+) \|", user.split("ITEMS (label", 1)[1], re.M)
        again = "FAULTS IN YOUR EARLIER ANSWER" in user
        first_gate = next((l for l in labels if l.startswith("G")), None)
        out = []
        for n, lab in enumerate(labels):
            if not again and lab in ("R1", "R2"):
                continue  # planted: two labels skipped in the first batch
            if not again and lab == "R3":
                out.append({"label": lab, "places": ["S9"], "status": "", "reason": ""})  # planted: unknown part key
                continue
            if not again and lab == "R8":
                out.append({"label": lab, "places": [], "status": "dropped", "reason": "fake"})  # planted: a status that is neither
                continue
            if lab == "R4":
                out.append({"label": lab, "places": ["V1"], "status": "", "reason": ""})  # one item at the group
                continue
            if lab == "R5":
                out.append({"label": lab, "places": [], "status": "left out", "reason": "a delivery rule: how the response is sent"})
                continue
            if lab == "R6":
                out.append({"label": lab, "places": [], "status": "no response", "reason": "fake: only states a fact about the bid"})
                continue
            if lab == "R7":
                out.append({"label": lab, "places": ["whole"], "status": "", "reason": ""})  # governs the whole response
                continue
            if lab == first_gate:
                out.append({"label": lab, "places": [], "status": "left out", "reason": "fake: a conduct rule"})  # a gate left out
                continue
            out.append({"label": lab, "places": ["S1"], "status": "", "reason": ""})
        return json.dumps({"placements": out})

    def _plan(self, user):
        body = user.split("ITEMS PLACED IN IT", 1)[1].split("RULES FOR THE WHOLE OF", 1)[0]
        labels = re.findall(r"^([RCG]\d+) \|", body, re.M)
        d = {"what_it_is": "fake", "must_show": [{"text": "fake", "labels": labels[:1]}] if labels else [],
             "items": [{"label": x, "say": "fake: asks nothing of the response" if n == 0 else "fake", "nothing_to_write": n == 0}
                       for n, x in enumerate(x for x in labels if not x.startswith("C"))], "risks": [],
             "split": {"decision": "no split", "reason": "fake", "at_part_level": [], "subsections": []}}
        if len(labels) >= 4 and not self.split_done:
            self.split_done = True
            half = len(labels) // 2
            crit = [x for x in labels if x.startswith("C")]
            rest = [x for x in labels if not x.startswith("C")]
            part_level = rest[:1] + crit[1:]  # one item and most criteria stay at part level
            body_ = rest[1:]
            d["split"] = {"decision": "split", "reason": "fake", "at_part_level": part_level, "subsections": [
                {"title": "A", "proposed": True, "labels": body_[:half] + crit[:1]},  # planted: a criterion in a subsection
                {"title": "B", "proposed": True, "labels": body_[half + 1:]}]}  # planted: body_[half] lost in the split
        return json.dumps(d)


# ---------------------------------------------------------------- helpers
def one_line(s, n=0):
    s = re.sub(r"\s+", " ", s).strip()
    return s[:n] if n else s


def read_json(p):
    return json.loads(Path(p).read_text())


class Runner:
    def __init__(self, client, out: Path, internal_texts, internal_names):
        self.client, self.out = client, out
        (out / "steps").mkdir(parents=True, exist_ok=True)
        self.internal_texts, self.internal_names = internal_texts, internal_names
        self.prompts_checked = 0
        self.calls = collections.Counter()
        self.faults = []  # (step, what)

    def fault(self, step, what):
        self.faults.append({"step": step, "fault": what})

    def assert_buyer_only(self, prompt):
        for t in self.internal_texts:
            assert t not in prompt, f"an internal fact is in a prompt: {t[:60]}"
        for n in self.internal_names:
            assert n not in prompt, f"an internal document is named in a prompt: {n}"
        self.prompts_checked += 1

    async def call(self, step, system, user, purpose):
        """One model call. Returns (parsed JSON object or None, raw answer). A failure is recorded as a fault of the step."""
        self.assert_buyer_only(system + "\n" + user)
        (self.out / "steps" / f"{step}.input.txt").write_text(system + "\n\n=====USER=====\n" + user)
        self.calls["-".join(step.split("-")[:2])] += 1
        try:
            raw = await self.client.ask(system, user, purpose, effort=EFFORT)
        except Exception as e:
            self.fault(step, f"the call failed: {type(e).__name__}: {e}")
            (self.out / "steps" / f"{step}.answer.txt").write_text(f"ERROR {type(e).__name__}: {e}")
            return None, ""
        (self.out / "steps" / f"{step}.answer.txt").write_text(raw)
        try:
            return json_object(raw), raw
        except ValueError as e:
            self.fault(step, f"the answer is not JSON: {e}")
            return None, raw


# ---------------------------------------------------------------- step 1
def gather(bid, ledger, view):
    items_raw = build_lists(ledger, view)
    if not any(i.list == "criterion" for i in items_raw):
        # No compliance matrix to give the criteria: every evaluation fact in force is handed over as a criterion item.
        from fact_extractor.outline.model import Item
        items_raw = [*items_raw, *(Item(f"criterion:{text(f, 'fact_id')}", "criterion", text(f, "fact_id"), text(f, "text"),
                                        (text(f, "fact_id"),), (), "", "fact", (), "")
                                   for f in current_facts(ledger) if text(f, "category") == "E")]
    names = {p.key: (f"{p.label}: {p.title}" if p.title and p.title not in p.label else p.label) for p in view.parts}

    def readable(place):
        if place == WHOLE:
            return "the whole proposal"
        if place == NONE:
            return "not in the proposal"
        if place.startswith(VOLUME):
            return "all of " + place[len(VOLUME):]
        return names.get(place, place)

    cur = current_facts(ledger)
    by_fact = {text(f, "fact_id"): f for f in cur}
    layout_facts = [{"fact_id": text(f, "fact_id"), "category": text(f, "category"), "text": text(f, "text")}
                    for f in cur if text(f, "category") in LAYOUT_CODES]

    docs_all = bid.manifest().documents
    buyer_docs = [d for d in docs_all if d.playbook not in INTERNAL_PLAYBOOKS]
    internal_docs = [d for d in docs_all if d.playbook in INTERNAL_PLAYBOOKS]
    headings, tables = [], []
    units_by_doc = {}  # doc no -> the units of that buyer document, in stored order
    section_of = {}  # (doc no, unit id) -> the heading it sits under
    for d in buyer_docs:
        if not d.result:
            continue
        units = read_json(bid.layout.result(d.doc_id, d.result).units)
        units_by_doc[d.no] = units
        for u in units:
            section_of[(d.no, u["id"])] = u.get("section", "")
        seen = collections.OrderedDict()
        count = collections.Counter(u.get("section", "") for u in units)
        for u in units:
            sec = u.get("section", "")
            if sec and sec not in seen:
                seen[sec] = u.get("page")
        for sec, page in seen.items():
            headings.append({"ref": f"H{len(headings) + 1}", "doc_no": d.no, "title": sec, "page": page, "units": count[sec]})
        groups = collections.OrderedDict()
        for u in units:
            if u.get("kind") == "table_row":
                groups.setdefault(re.sub(r"r\d+$", "", u["id"]), []).append(u)
        for tid, rows in groups.items():
            tables.append({"ref": f"T{len(tables) + 1}", "doc_no": d.no, "table_id": tid, "section": rows[0].get("section", ""),
                           "page": rows[0].get("page"), "rows": len(rows), "start": one_line(rows[0]["text"], 200),
                           "all_rows": [one_line(r["text"]) for r in rows]})

    def source_heading(it):
        """The heading(s) the item comes from: its units' sections, else its facts' citations' sections. "" when unknown."""
        found = []
        for ref in it.units:
            no, uid = split_ref(ref)
            found.append(section_of.get((no, uid), ""))
        if not any(found):
            for fid in it.fact_ids:
                for c in (by_fact.get(fid) or {}).get("citations") or []:
                    if isinstance(c, dict) and number(c, "level", 1) == 1:
                        found.append(c.get("section") or "")
        return "; ".join(list(dict.fromkeys(x for x in found if x))[:2])

    counter = collections.Counter()
    items = []  # dicts: label, item, hint, heading
    for it in items_raw:
        counter[it.list] += 1
        label = f"{LABEL[it.list]}{counter[it.list]}"
        hint = "; ".join(readable(p) for p in it.places)
        items.append({"label": label, "item": it, "hint": hint, "heading": source_heading(it)})
    return items, layout_facts, buyer_docs, internal_docs, headings, tables, cur, units_by_doc


# ---------------------------------------------------------------- step 1b
def find_input(buyer_docs, units_by_doc):
    """Every unit of every buyer document, in stored order, one line each: ref | kind | text."""
    out = ["THE BUYER'S DOCUMENTS, every line in order (ref | kind | text). A line of kind heading starts a section."]
    for d in buyer_docs:
        out.append(f"== document {d.no}: {d.label or d.doc_id} ({d.playbook})")
        out += [f"d{d.no}:{u['id']} | {u.get('kind', '')} | {one_line(u['text'])}" for u in units_by_doc.get(d.no, [])]
    return "\n".join(out)


def check_found(a, unit_refs):
    """Strict check of the find step's answer. Returns the list of problems; nothing is repaired."""
    if not isinstance(a, dict):
        return ["the answer is not a JSON object"]
    problems = []
    pres, parts = a.get("prescribed"), a.get("parts")
    if pres not in ("yes", "partly", "no"):
        problems.append(f"prescribed {pres!r} is not yes, partly or no")
    if not isinstance(parts, list):
        problems.append("parts is not a list")
        return problems
    if pres in ("yes", "partly") and not parts:
        problems.append(f"prescribed is {pres} but parts is empty")
    if pres == "no" and parts:
        problems.append("prescribed is no but parts is not empty")
    for i, p in enumerate(parts, 1):
        if not isinstance(p, dict):
            problems.append(f"part {i} is not an object")
            continue
        title = p.get("title")
        name = f'part {i} "{title}"' if isinstance(title, str) and title.strip() else f"part {i}"
        if not isinstance(title, str) or not title.strip():
            problems.append(f"part {i} has no title")
        if p.get("kind") not in PART_KINDS:
            problems.append(f"{name}: kind {p.get('kind')!r} is not one of {PART_KINDS}")
        cites = p.get("cite")
        if not isinstance(cites, list) or not cites or any(not isinstance(c, str) for c in cites):
            problems.append(f"{name}: no cite (a list of refs is needed)")
            continue
        for c in cites:
            if c not in unit_refs:
                problems.append(f"{name}: cite {c} is not a line you were given")
    return problems


def buyers_words(p, units_by_doc):
    """The buyer's own words for a prescribed item, in one line (at most 900 characters): a table row alone; otherwise its cited unit,
    then the units directly under it (up to the next list item, table row or heading; at most 6 units)."""
    units = units_by_doc.get(p.doc_no) or []
    at = next((i for i, u in enumerate(units) if u["id"] == p.cite), None)
    if at is None:
        return ""
    if units[at].get("kind") == "table_row":  # a row stands alone: the rows after it are other items
        return one_line(units[at]["text"])[:900]
    got = [units[at]["text"]]
    for u in units[at + 1:at + 6]:
        if u.get("kind") in ("list_item", "heading", "table_row"):
            break
        got.append(u["text"])
    return one_line(" ".join(got))[:900]


def found_from_reading(view_parts, units_by_doc):
    """The find step's answer shape, made from the parts the reading of the buyer's documents already named (no model)."""
    return {"prescribed": "yes", "why": "the reading of the buyer's documents names these parts of the proposal",
            "order_rule": "", "from_reading": True,
            "parts": [{"title": (f"{p.label} {p.title}" if p.title and p.title not in p.label else p.label), "kind": "not said",
                       "contains": buyers_words(p, units_by_doc), "answers": "", "group": p.volume, "limit": p.limit, "cite": [f"d{p.doc_no}:{p.cite}"]}
                      for p in view_parts]}


def prescribed_parts(found):
    """The parts of a found outline that is usable, with their P labels: [(label, part)]."""
    parts = (found or {}).get("parts") if isinstance(found, dict) else None
    return [(f"P{n}", p) for n, p in enumerate(parts or [], 1) if isinstance(p, dict)]


# ---------------------------------------------------------------- steps 2 to 6
def structure_input(about, buyer_docs, headings, tables, layout_facts, answer_items, crit_items, found):
    out = [f"The response to plan: {about}", "", "THE OUTLINE THE BUYER PRESCRIBES (found by reading the buyer's documents)"]
    if found is None:
        out.append("not found: the step failed")
    else:
        out.append(f"prescribed: {found.get('prescribed')}. {one_line(str(found.get('why') or ''))}")
        if found.get("prescribed") == "no":
            out.append("(none)")
        else:
            out.append(f"order or format rule: {one_line(str(found.get('order_rule') or '')) or 'none'}")
            for lab, q in prescribed_parts(found):
                out.append(f"{lab} | {q.get('title')} | {q.get('kind')} | group: {one_line(str(q.get('group') or '')) or 'none'} | "
                           f"the buyer's words: {one_line(str(q.get('contains') or ''))} | answers: {one_line(str(q.get('answers') or '')) or 'none'} | "
                           f"from: {', '.join(q.get('cite') or [])}")
    out += ["", "THE CUSTOMER'S OWN SECTIONS", "none", "", "THE BUYER'S DOCUMENTS"]
    out += [f"{d.no} | {d.label or d.doc_id} | {d.playbook}" for d in buyer_docs]
    out += ["", "HEADINGS (ref | document | page | title | units under it)"]
    out += [f"{h['ref']} | d{h['doc_no']} | p{h['page']} | {h['title']} | {h['units']}" for h in headings]
    out += ["", "TABLES, every row in full (a table's header line: ref | document | page | under heading | rows; then one row per line)"]
    for t in tables:
        out.append(f"{t['ref']} | d{t['doc_no']} | p{t['page']} | {t['section']} | {t['rows']} rows")
        out += [f"  {r}" for r in t["all_rows"]]
    out += ["", "WHAT THE BUYER SAYS ABOUT SUBMISSION, LAYOUT AND SCORING (fact id | category | text)"]
    out += [f"{f['fact_id']} | {f['category']} | {f['text']}" for f in layout_facts]
    out += ["", "WHAT HAS TO BE ANSWERED (label | kind | the heading it comes from | text)"]
    out += [item_line(x) for x in answer_items]
    out += ["", "STATEMENTS ABOUT HOW THE RESPONSE IS EVALUATED (label | text)"]
    out += [f"{x['label']} | {x['item'].text}" for x in crit_items]
    return "\n".join(out)


def check_criteria(s, c_labels):
    """Strict check of how step 2 answered every C label: in parts' criteria, criteria_whole or not_criteria. Nothing repaired."""
    problems = []
    given = set(c_labels)
    kinds = collections.defaultdict(set)  # label -> the kinds of answer it was listed under

    def listed(lab, kind):
        if lab not in given:
            problems.append(f"{lab}: not a criterion label you were given (listed under {kind})")
        kinds[lab].add(kind)

    for p in s.get("parts") or []:
        if not isinstance(p, dict):
            continue
        v = p.get("criteria")
        if v is not None and (not isinstance(v, list) or any(not isinstance(x, str) for x in v)):
            problems.append(f"{p.get('key')}: criteria is not a list of labels")
        for lab in labels_of(v):
            listed(lab, "a part's criteria")
    v = s.get("criteria_whole")
    if v is not None and (not isinstance(v, list) or any(not isinstance(x, str) for x in v)):
        problems.append("criteria_whole is not a list of labels")
    for lab in labels_of(v):
        listed(lab, "criteria_whole")
    v = s.get("not_criteria")
    if v is not None and not isinstance(v, list):
        problems.append("not_criteria is not a list")
        v = []
    for e in v or []:
        if not isinstance(e, dict) or not isinstance(e.get("label"), str):
            problems.append("a not_criteria entry has no label")
            continue
        listed(e["label"], "not_criteria")
        if not (isinstance(e.get("reason"), str) and e["reason"].strip()):
            problems.append(f"{e['label']}: in not_criteria with no reason")
    for lab in sorted(kinds, key=lambda x: (len(x), x)):
        if len(kinds[lab]) > 1:
            problems.append(f"{lab}: listed under more than one kind of answer ({', '.join(sorted(kinds[lab]))})")
    for lab in c_labels:
        if lab not in kinds:
            problems.append(f"{lab}: not answered")
    return problems


def criteria_answers(s, c_labels):
    """label -> {"places", "status", "reason"} for the C labels step 2 answered (the same shape as a placement). A label it
    did not answer is absent. Nothing is repaired: check_criteria reports a label given under two kinds, and the first kind wins here."""
    given = set(c_labels)
    out = {}
    for p in (s or {}).get("parts") or []:
        if isinstance(p, dict) and isinstance(p.get("key"), str):
            for lab in labels_of(p.get("criteria")):
                if lab in given:
                    e = out.setdefault(lab, {"places": [], "status": "", "reason": ""})
                    if p["key"] not in e["places"]:
                        e["places"].append(p["key"])
    for lab in labels_of((s or {}).get("criteria_whole")):
        if lab in given and lab not in out:
            out[lab] = {"places": [WHOLE], "status": "", "reason": ""}
    for e in (s or {}).get("not_criteria") or []:
        if isinstance(e, dict) and e.get("label") in given and e["label"] not in out:
            out[e["label"]] = {"places": [], "status": "not criteria", "reason": str(e.get("reason") or "").strip()}
    return out


def check_structure(s, c_labels, found=None):
    problems = []
    parts = s.get("parts")
    if not isinstance(parts, list) or not parts:
        return ["there is no list of parts"]
    keys = []
    for i, p in enumerate(parts, 1):
        if not isinstance(p, dict):
            problems.append(f"part {i} is not an object")
            continue
        k = p.get("key")
        if k in keys:
            problems.append(f"key {k} used twice")
        keys.append(k)
        if not (isinstance(k, str) and re.fullmatch(r"S\d+", k)):
            problems.append(f"part {i} has the key {k!r}, not S<n>")
        if p.get("kind") not in PART_KINDS:
            problems.append(f"{k}: kind {p.get('kind')!r} is not one of {PART_KINDS}")
        if not isinstance(p.get("title"), str) or not p.get("title"):
            problems.append(f"{k}: no title")
    plabels = {lab: q for lab, q in prescribed_parts(found)}
    used = collections.defaultdict(list)
    for p in parts:
        if not isinstance(p, dict):
            continue
        f = p.get("from")
        if not isinstance(f, list) or any(not isinstance(x, str) for x in f):
            problems.append(f"{p.get('key')}: from {f!r} is not a list of P labels")
            continue
        if not f and plabels and not p.get("proposed"):
            problems.append(f"{p.get('key')}: from is empty but the part is not marked proposed")
        for x in f:
            if x not in plabels:
                problems.append(f"{p.get('key')}: from {x!r} is not a P label you were given")
            else:
                used[x].append(p.get("key"))
    not_parts = s.get("not_parts", [])
    if not isinstance(not_parts, list):
        problems.append("not_parts is not a list")
        not_parts = []
    for q in not_parts:
        lab = q.get("label") if isinstance(q, dict) else None
        if lab not in plabels:
            problems.append(f"not_parts: {lab!r} is not a P label you were given")
        elif not isinstance(q.get("reason"), str) or not q.get("reason").strip():
            problems.append(f"not_parts: {lab} has no reason")
        else:
            used[lab].append("not_parts")
    returned = s.get("returned_as", [])
    if not isinstance(returned, list):
        problems.append('returned_as is not a list: send a list, empty when there is none')
        returned = []
    for n, q in enumerate(returned, 1):
        if not isinstance(q, dict):
            problems.append(f"returned_as entry {n} is not an object: send {{\"label\", \"name\", \"parts\", \"why\"}}")
            continue
        lab = q.get("label")
        if lab not in plabels:
            problems.append(f"returned_as entry {n}: label {lab!r} is not a P label you were given; use one of {', '.join(plabels) or 'none'}")
        else:
            used[lab].append("returned_as")
        if not isinstance(q.get("name"), str) or not q.get("name").strip():
            problems.append(f"returned_as {lab}: \"name\" is empty; send the buyer's name for the form, template or file")
        if not isinstance(q.get("why"), str) or not q.get("why").strip():
            problems.append(f"returned_as {lab}: \"why\" is empty; send the buyer's words that say these parts are answered in it")
        ps = q.get("parts")
        if not isinstance(ps, list) or not ps or any(not isinstance(x, str) for x in ps):
            problems.append(f"returned_as {lab}: \"parts\" must be a non-empty list of part keys, for example [\"S1\"]")
        else:
            for x in ps:
                if x not in keys:
                    problems.append(f"returned_as {lab}: part {x} does not exist; use only keys of your own parts ({', '.join(str(k) for k in keys)})")
            if len(set(ps)) != len(ps):
                problems.append(f"returned_as {lab}: a part is named twice in \"parts\"; name each part once")
    for lab, ks in used.items():
        if len(ks) > 1:
            problems.append(f"{lab} is answered more than once ({', '.join(str(k) for k in ks)})")
    if isinstance(found, dict) and found.get("prescribed") in ("yes", "partly"):
        for lab, q in plabels.items():
            if lab not in used:
                problems.append(f'{lab} "{q.get("title")}": no part comes from it and it is in neither returned_as nor not_parts')
    if s.get("source") not in ("buyer", "customer", "proposed"):
        problems.append(f"source {s.get('source')!r} is not buyer, customer or proposed")
    groups = s.get("groups", [])
    if not isinstance(groups, list):
        problems.append("groups is not a list")
        groups = []
    gkeys, in_group = [], {}
    for g in groups:
        if not isinstance(g, dict):
            problems.append("a group is not an object")
            continue
        gk = g.get("key")
        if not isinstance(gk, str) or not gk:
            problems.append(f"a group has the key {gk!r}")
        elif gk in gkeys:
            problems.append(f"group key {gk} used twice")
        elif gk in keys or gk == WHOLE:
            problems.append(f"group key {gk} is also a part key or a reserved word")
        gkeys.append(gk)
        if not isinstance(g.get("title"), str) or not g.get("title"):
            problems.append(f"group {gk}: no title")
        for k in labels_of(g.get("parts")):
            if k not in keys:
                problems.append(f"group {gk}: part {k} does not exist")
            elif k in in_group:
                problems.append(f"part {k} is in two groups ({in_group[k]} and {gk})")
            else:
                in_group[k] = gk
    return problems


def groups_of(structure):
    return [g for g in (structure or {}).get("groups", []) if isinstance(g, dict) and isinstance(g.get("key"), str)] \
        if isinstance((structure or {}).get("groups", []), list) else []


def returned_by_part(structure):
    """part key -> the names of the files it is returned as, from the structure's accepted "returned_as"."""
    out = {}
    ra = (structure or {}).get("returned_as")
    for q in ra if isinstance(ra, list) else []:
        if isinstance(q, dict) and isinstance(q.get("name"), str):
            for k in labels_of(q.get("parts")):
                out.setdefault(k, []).append(q["name"])
    return out


def parts_block(parts, groups=(), returned=None):
    returned = returned or {}
    out = [f"{p['key']} | {p['title']} | {p['kind']} | limit: {p.get('limit') or 'none'}"
           + (f" | returned as: {'; '.join(returned[p['key']])}" if returned.get(p["key"]) else "")
           + (f" | the buyer's words: {p['buyer_words']}" if p.get("buyer_words") else "") for p in parts]
    if groups:
        out += ["", "GROUPS OF PARTS (key | title | parts in it)"]
        out += [f"{g['key']} | {g.get('title')} | {', '.join(labels_of(g.get('parts')))}" for g in groups]
    return "\n".join(out)


def item_line(x):
    where = f'under "{x["heading"]}"' if x["heading"] else "heading not known"
    return f"{x['label']} | {x['item'].list} | {where} | {one_line(x['item'].text)}"


def place_input(parts, groups, batch, faults=None, returned=None):
    out = ["THE PARTS (key | title | kind | limit, then what it is returned as and the buyer's words for it where given)", parts_block(parts, groups, returned), "",
           "ITEMS (label | kind | the heading it comes from | text | compliance matrix says)"]
    for x in batch:
        out.append(item_line(x) + f" | {x['hint'] or 'no place given'}")
    if faults:
        out += ["", "FAULTS IN YOUR EARLIER ANSWER (answer again for exactly the labels above, once each):"]
        out += [f"{lab}: {why}" for lab, why in faults.items()]
    return "\n".join(out)


def check_placements(answer, asked, part_keys, group_keys):
    """Return (good: label -> entry, faults: label -> what was wrong). Nothing is repaired."""
    good, faults = {}, {}
    ok = set(part_keys) | set(group_keys) | {WHOLE}
    rows = answer.get("placements") if isinstance(answer, dict) else None
    if not isinstance(rows, list):
        return good, {lab: "no answer (the placements list is missing)" for lab in asked}
    seen = collections.Counter(r.get("label") for r in rows if isinstance(r, dict))
    for r in rows:
        if not isinstance(r, dict):
            continue
        lab = r.get("label")
        if lab not in asked:
            faults.setdefault(f"?{lab}", "a label that was not asked")
            continue
        if seen[lab] > 1:
            faults[lab] = "answered more than once"
            continue
        places = r.get("places")
        status = r.get("status")
        given = status if isinstance(status, str) and status.strip() else ("" if status in (None, "") else str(status))
        if not isinstance(places, list) or not all(isinstance(p, str) for p in places):
            faults[lab] = "places is not a list of words"
        elif not places:
            if given not in NO_PLACE:
                faults[lab] = f'places is empty but status is {given.strip() or "missing"}, not "left out" or "no response"'
            elif not (isinstance(r.get("reason"), str) and r["reason"].strip()):
                faults[lab] = f"{given} with no reason"
            else:
                good[lab] = {"places": [], "status": given, "reason": r["reason"].strip()}
        else:
            bad = [p for p in places if p not in ok]
            if given:
                faults[lab] = "a status given together with a place"
            elif bad:
                faults[lab] = f"not a part or group you were given: {', '.join(bad)}"
            elif WHOLE in places and len(places) > 1:
                faults[lab] = "whole given together with another place"
            else:
                good[lab] = {"places": places, "status": "", "reason": ""}
    for lab in asked:
        if lab not in good and lab not in faults:
            faults[lab] = "not answered"
    return good, faults


def headings_block(headings):
    return "\n".join(f"{h['ref']} | d{h['doc_no']} | p{h['page']} | {h['title']}" for h in headings)


def plan_input(part, items, headings, group, rules, returned=()):
    crit = [f"{x['label']} | {one_line(x['item'].text)}" for x in items if x["item"].list == "criterion"]
    out = ["THE PART", f"{part['key']} | {part['title']} | {part['kind']}", f"limit: {part.get('limit') or 'none'}",
           *([f"RETURNED AS: {'; '.join(returned)}"] if returned else []),
           *([f"THE BUYER'S WORDS FOR IT: {part['buyer_words']}"] if part.get("buyer_words") else []),
           "", "SCORED UNDER (label | text)", *(crit or ["none"]), "",
           "ITEMS PLACED IN IT (label | kind | the heading it comes from | text)"]
    out += [item_line(x) for x in items]
    if not items:
        out.append("(none)")
    out += ["", "THE BUYER'S HEADINGS (ref | document | page | title)", headings_block(headings)]
    if group and rules:
        out += ["", f"RULES FOR THE WHOLE OF {group.get('title')} (for context; do not list them as items)"]
        out += [item_line(x) for x in rules]
    return "\n".join(out)


def labels_of(v):
    return [x for x in v if isinstance(x, str)] if isinstance(v, list) else []


def check_plan(plan, part_labels, part_kind, rule_labels=()):
    """Own labels are the items placed in the part; rule labels (placed at its group) may be cited in must_show only."""
    own = set(part_labels)
    faults = []
    cited = []  # labels that must be this part's
    for m in plan.get("must_show") or []:
        mine = labels_of(m.get("labels")) if isinstance(m, dict) else []
        cited += [x for x in mine if x not in rule_labels]
    listed = [r.get("label") for r in plan.get("items") or [] if isinstance(r, dict)]
    cited += [x for x in listed if isinstance(x, str)]
    split = plan.get("split") if isinstance(plan.get("split"), dict) else {}
    subs = [s for s in split.get("subsections") or [] if isinstance(s, dict)]
    sub_labels = [x for s in subs for x in labels_of(s.get("labels"))]
    level = labels_of(split.get("at_part_level"))
    cited += sub_labels + level
    foreign = sorted(set(x for x in cited if x not in own))
    if foreign:
        faults.append(f"cites labels that are not this part's: {', '.join(foreign)}")
    crit_listed = sorted(x for x in listed if isinstance(x, str) and x.startswith("C"))
    if crit_listed:
        faults.append(f"criterion given an entry in 'items': {', '.join(crit_listed)}")
    omitted = [x for x in part_labels if x not in listed and not x.startswith("C")]
    if omitted:
        faults.append(f"items omitted from 'items': {', '.join(omitted)}")
    if split.get("decision") == "split":
        if part_kind in ("attachment", "table"):
            faults.append(f"a {part_kind} was split")
        count = collections.Counter(sub_labels + level)
        lost = [x for x in part_labels if count[x] == 0]
        if lost:
            faults.append(f"lost in split (in no subsection and not at part level): {', '.join(lost)}")
        twice = sorted(x for x, n in count.items() if n > 1)
        if twice:
            faults.append(f"in more than one place of the split: {', '.join(twice)}")
        crit_in_sub = [x for x in sub_labels if x.startswith("C")]
        if crit_in_sub:
            faults.append(f"criterion in a subsection: {', '.join(crit_in_sub)}")
    elif split.get("decision") != "no split":
        faults.append(f"split decision {split.get('decision')!r} is neither split nor no split")
    return faults


BUCKET_OF_STATUS = {"left out": "left_out", "no response": "no_response", "not criteria": "not_criteria"}


def bucket(places, status, group_keys):
    """Where an item went: parts, group, whole, left_out, no_response or not_criteria."""
    if not places:
        return BUCKET_OF_STATUS[status]
    if places == [WHOLE]:
        return "whole"
    if all(p in group_keys for p in places):
        return "group"
    return "in_parts"


async def run(args):
    runs, bid_id, out = Path(args[0]), args[1], Path(args[2])
    fake = "--fake" in args
    about = args[args.index("--about") + 1] if "--about" in args else "the whole response"
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    bid = Bid(Layout(runs), bid_id)
    ledger = Ledger(bid)
    if fake:
        client = FakeClient()
    else:
        S.apply_dotenv()
        import fact_extractor.llm.completion as _completion
        _completion.COMPLETION_MAX_TOKENS = 32000  # trial only: the app's 8000 covers thinking too, and the structure answer came back empty
        client = providers.completion(S.Settings.load())
    view = MatrixService(client).view(ledger)

    # ---- step 1
    items, layout_facts, buyer_docs, internal_docs, headings, tables, cur, units_by_doc = gather(bid, ledger, view)
    internal_texts = [text(f, "text") for f in ledger.state().visible() if number(f, "level", 1) != 1 and len(text(f, "text")) > 20]
    internal_names = [d.doc_id for d in internal_docs] + [d.file_name for d in internal_docs]
    run_ = Runner(client, out, internal_texts, internal_names)
    per_list = collections.Counter(x["item"].list for x in items)
    with_heading = sum(1 for x in items if x["heading"])
    print(f"1 gather: {dict(per_list)} items ({with_heading} with a source heading), {len(layout_facts)} layout facts, "
          f"{len(buyer_docs)} buyer documents, {len(headings)} headings, {len(tables)} tables")
    by_label = {x["label"]: x for x in items}
    crit_items = [x for x in items if x["item"].list == "criterion"]
    answer_items = [x for x in items if x["item"].list != "criterion"]  # requirements and pass/fail conditions
    c_labels = [x["label"] for x in crit_items]

    # ---- step 1b
    f_user = find_input(buyer_docs, units_by_doc)
    unit_refs = {f"d{d.no}:{u['id']}" for d in buyer_docs for u in units_by_doc.get(d.no, [])}
    if view.parts:
        found, raw_f, found_problems = found_from_reading(view.parts, units_by_doc), "", []
        for q in found["parts"]:
            found_problems += [f'part "{q["title"]}": cite {c} is not a line of the documents' for c in q["cite"] if c not in unit_refs]
        for q in found_problems:
            run_.fault("1b-find", q)
        (out / "1b-from-reading.json").write_text(json.dumps(found, indent=1, ensure_ascii=False))
    else:
        found, raw_f = await run_.call("1b-find", TEXT_F + OUT_F, f_user, "OUTLINE_FIND")
        found_problems = check_found(found, unit_refs) if found else ["the find call gave nothing usable"]
    if found_problems and not view.parts:
        for q in found_problems:
            run_.fault("1b-find", f"first pass: {q}")
        again = (f_user + "\n\nYOUR EARLIER ANSWER\n" + (raw_f or "(empty)")
                 + "\n\nFAULTS IN YOUR EARLIER ANSWER (answer again in full, with these put right and nothing else changed):\n"
                 + "\n".join(found_problems))
        found, raw_f = await run_.call("1b-find-again", TEXT_F + OUT_F, again, "OUTLINE_FIND")
        found_problems = check_found(found, unit_refs) if found else ["the find call gave nothing usable"]
        for q in found_problems:
            run_.fault("1b-find", q)
        if found_problems:
            found = None  # the run continues with no prescribed outline
    print(f"1b find: prescribed {(found or {}).get('prescribed', 'not found')}, {len((found or {}).get('parts') or [])} parts, "
          f"{len(found_problems)} problems")

    # ---- step 2
    s_user = structure_input(about, buyer_docs, headings, tables, layout_facts, answer_items, crit_items, found)
    def structure_checks(st):
        return (check_structure(st, c_labels, found) if st else ["the structure call gave nothing usable"],
                check_criteria(st, c_labels) if st else [])

    structure, raw = await run_.call("2-structure", TEXT_A + OUT_A, s_user, "OUTLINE_STRUCTURE")
    structure_problems, criteria_problems = structure_checks(structure)
    if structure_problems or criteria_problems:
        # Ask again once, with exactly what was wrong; nothing is repaired in code.
        for p in structure_problems + criteria_problems:
            run_.fault("2-structure", f"first pass: {p}")
        again = (s_user + "\n\nYOUR EARLIER ANSWER\n" + (raw or "(empty)")
                 + "\n\nFAULTS IN YOUR EARLIER ANSWER (answer again in full, with these put right and nothing else changed):\n"
                 + "\n".join(structure_problems + criteria_problems))
        structure, raw = await run_.call("2-structure-again", TEXT_A + OUT_A, again, "OUTLINE_STRUCTURE")
        structure_problems, criteria_problems = structure_checks(structure)
    # A fault in the criteria answer is reported and counted (the label is "not placed") but does not stop the run.
    for p in structure_problems + criteria_problems:
        run_.fault("2-structure", p)
    parts = [p for p in (structure or {}).get("parts", []) if isinstance(p, dict) and isinstance(p.get("key"), str)]
    part_keys = [p["key"] for p in parts]
    returned = returned_by_part(structure) if not structure_problems else {}
    # Each part carries the buyer's own words for the prescribed items it comes from and the files it is returned as,
    # so the placing and planning steps read what the buyer says is answered there.
    said = {lab: one_line(str(q.get("contains") or "")) for lab, q in prescribed_parts(found)}
    for p_ in (structure or {}).get("parts") or []:
        if isinstance(p_, dict):
            labs = [x for x in (p_.get("from") or []) if isinstance(x, str)]
            labs += [q.get("label") for q in ((structure or {}).get("returned_as") or [])
                     if isinstance(q, dict) and p_.get("key") in labels_of(q.get("parts"))]
            p_["buyer_words"] = " / ".join(dict.fromkeys(said[x] for x in labs if said.get(x)))
    groups = groups_of(structure)
    group_keys = [g["key"] for g in groups]
    placed = criteria_answers(structure, c_labels)  # label -> {"places", "status", "reason"}; criteria are decided in step 2
    print(f"2 structure: {len(parts)} parts, {len(groups)} groups, source {(structure or {}).get('source')}, "
          f"{len(structure_problems)} problems; criteria {len(c_labels)}: "
          f"{sum(1 for v in placed.values() if v['places'] and v['places'] != [WHOLE])} in parts, "
          f"{sum(1 for v in placed.values() if v['places'] == [WHOLE])} whole, "
          f"{sum(1 for v in placed.values() if v['status'] == 'not criteria')} not criteria, "
          f"{sum(1 for lab in c_labels if lab not in placed)} not answered")

    # ---- steps 3 and 4
    first_faults, final_faults = collections.Counter(), collections.Counter()
    batches = [answer_items[i:i + BATCH] for i in range(0, len(answer_items), BATCH)]
    if parts and not structure_problems:
        async def place_batch(n, batch):
            asked = [x["label"] for x in batch]
            ans, _ = await run_.call(f"3-place-batch{n}", TEXT_B + OUT_B, place_input(parts, groups, batch, returned=returned), "OUTLINE_PLACE")
            good, faults = check_placements(ans or {}, asked, part_keys, group_keys)
            if ans is None:
                faults = {lab: "no answer (the call failed or was not JSON)" for lab in asked}
            first = dict(faults)
            again_faults = {}
            if faults and any(not k.startswith("?") for k in faults):
                redo = [x for x in batch if x["label"] in faults]
                ans2, _ = await run_.call(f"3-place-again{n}", TEXT_B + OUT_B, place_input(parts, groups, redo, dict(faults), returned),
                                          "OUTLINE_PLACE_AGAIN")
                good2, again_faults = check_placements(ans2 or {}, [x["label"] for x in redo], part_keys, group_keys)
                if ans2 is None:
                    again_faults = {x["label"]: "no answer on the second ask" for x in redo}
                good.update(good2)
            return good, first, again_faults

        results = await asyncio.gather(*(place_batch(n, b) for n, b in enumerate(batches, 1)))
        for good, first, after in results:
            placed.update(good)
            for lab, why in first.items():
                first_faults[why] += 1
            for lab, why in after.items():
                final_faults[why] += 1
        for k in first_faults:
            run_.fault("4-check", f"first pass: {k} x{first_faults[k]}")
    still = [x["label"] for x in items if x["label"] not in placed]
    print(f"3-4 place: {len(batches)} batches, faults first pass {sum(first_faults.values())}, after asking again "
          f"{sum(final_faults.values())}, not placed {len(still)}")

    # ---- step 4b
    repair = None
    if parts and not structure_problems:
        info = {x["label"]: {"heading": x["heading"], "text": one_line(x["item"].text), "kind": x["item"].list, "hint": x["hint"]} for x in items}
        draft = Draft(parts, groups, structure.get("returned_as") or [], structure.get("not_parts") or [], placed,
                      structure.get("attachments") or [], structure.get("criteria_whole") or [], info, headings, units_by_doc)
        (out / "draft-before.json").write_text(json.dumps({**draft.snapshot(), "questions": []}, indent=1, ensure_ascii=False))
        repair = await repair_outline(run_, draft)
        (out / "draft-after.json").write_text(json.dumps({**draft.snapshot(), "questions": draft.questions}, indent=1, ensure_ascii=False))
        parts, groups, placed = draft.parts, draft.groups, draft.placements
        structure.update({"parts": parts, "groups": groups, "returned_as": draft.returned_as, "not_parts": draft.not_parts,
                          "criteria_whole": draft.criteria_whole})
        part_keys, group_keys = [p["key"] for p in parts], [g["key"] for g in groups]
        returned = returned_by_part(structure)
        c = repair["counts"]
        print(f"4b repair: {len(repair['findings'])} findings ({c.get('fixed', 0)} fixed, {c.get('asked', 0)} asked, {c.get('left', 0)} left, "
              f"{c.get('open', 0)} open), {len(repair['changes'])} changes, {len(repair['refusals'])} refusals, {repair['turns']} turns; "
              f"parts {repair['parts_before']} -> {repair['parts_after']}")

    # ---- step 5
    part_items = {k: [] for k in part_keys}
    group_rules = {g: [] for g in group_keys}
    where = {x["label"]: bucket(placed[x["label"]]["places"], placed[x["label"]]["status"], group_keys)
             for x in items if x["label"] in placed}
    for x in items:
        p = placed.get(x["label"])
        if not p:
            continue
        for k in p["places"]:
            if k in part_items:
                part_items[k].append(x)
            elif k in group_rules:
                group_rules[k].append(x)
    group_of_part = {k: g for g in groups for k in labels_of(g.get("parts"))}
    group_of_part = {k: g for k, g in group_of_part.items()}
    sem = asyncio.Semaphore(PLAN_AT_ONCE)
    plans = {}

    async def plan_part(part):
        async with sem:
            its = part_items[part["key"]]
            g = group_of_part.get(part["key"])
            rules = group_rules.get(g["key"], []) if g else []
            ans, _ = await run_.call(f"5-plan-{part['key']}", TEXT_C + OUT_C, plan_input(part, its, headings, g, rules, returned.get(part["key"], [])), "OUTLINE_PLAN")
            check = check_plan(ans, [x["label"] for x in its], part["kind"], [x["label"] for x in rules]) if ans else ["the call gave nothing usable"]
            plans[part["key"]] = {"plan": ans, "check": check, "items": len(its), "rules": len(rules)}

    if parts and not structure_problems:
        await asyncio.gather(*(plan_part(p) for p in parts))
    for k, v in plans.items():
        for c in v["check"]:
            run_.fault(f"5-plan-{k}", c)
    print(f"5 plan: {len(plans)} parts planned, {sum(1 for v in plans.values() if v['check'])} with faults")

    # ---- step 6
    buckets = ("in_parts", "group", "whole", "left_out", "no_response", "not_criteria")
    totals, how_many_places = {}, {}
    for lst in LABEL:
        labs = [x["label"] for x in items if x["item"].list == lst]
        t = {"total": len(labs), **{b: sum(1 for lab in labs if where.get(lab) == b) for b in buckets},
             "not_placed": sum(1 for lab in labs if lab in still)}
        assert sum(t[k] for k in (*buckets, "not_placed")) == t["total"], lst
        totals[lst] = t
        n = collections.Counter(min(len(placed[lab]["places"]), 3) for lab in labs if lab in placed and placed[lab]["places"])
        how_many_places[lst] = {"1 place": n[1], "2 places": n[2], "3+ places": n[3]}
    left_out = [lab for lab, b in where.items() if b == "left_out"]
    nothing_to_write = {k: sum(1 for r in ((v["plan"] or {}).get("items") or []) if isinstance(r, dict) and r.get("nothing_to_write") is True)
                        for k, v in plans.items()}
    usage = None
    entries = getattr(getattr(client, "log", None), "entries", None)
    if entries is not None:
        by = collections.defaultdict(lambda: {"calls": 0, "input_tokens": 0, "output_tokens": 0, "seconds": 0.0, "errors": 0})
        for e in entries:
            b = by[e.purpose]
            b["calls"] += 1
            b["input_tokens"] += e.usage.input_tokens
            b["output_tokens"] += e.usage.output_tokens
            b["seconds"] = round(b["seconds"] + e.seconds, 2)
            b["errors"] += 1 if e.error else 0
        usage = dict(by)
    report = {
        "model": getattr(client, "model", "?"), "effort": EFFORT, "fake": fake, "seconds": round(time.monotonic() - t0, 1),
        "prescribed": {"answer": (found or {}).get("prescribed", "not found"), "parts": len((found or {}).get("parts") or []),
                       "problems": found_problems},
        "calls": dict(run_.calls), "calls_total": sum(run_.calls.values()), "prompts_checked_for_internal_facts": run_.prompts_checked,
        "internal_facts_checked_against": len(internal_texts), "items_per_list": totals, "places_per_item": how_many_places,
        "items_with_source_heading": with_heading, "items_total": len(items),
        "first_pass_faults": dict(first_faults), "after_asking_again": dict(final_faults), "not_placed": still,
        "gates_left_out": [{"label": x["label"], "text": x["item"].text, "reason": placed[x["label"]]["reason"]}
                           for x in items if x["item"].list == "gate" and where.get(x["label"]) == "left_out"],
        "gates_no_response": [{"label": x["label"], "text": x["item"].text, "reason": placed[x["label"]]["reason"]}
                              for x in items if x["item"].list == "gate" and where.get(x["label"]) == "no_response"],
        "nothing_to_write": sum(nothing_to_write.values()),
        "structure_problems": structure_problems, "criteria_problems": criteria_problems, "attachments": (structure or {}).get("attachments"), "groups": groups,
        "returned_as": (structure or {}).get("returned_as") if not structure_problems else [],
        "parts": {k: {"items": v["items"], "rules_from_group": v["rules"], "nothing_to_write": nothing_to_write[k], "check": v["check"]}
                  for k, v in plans.items()},
        "faults": run_.faults, "usage": usage,
    }
    if repair:
        report["repair"] = {k: v for k, v in repair.items() if k not in ("counts", "before_titles", "after_titles")}
    (out / "report.json").write_text(json.dumps(report, indent=1))
    write_items(out, items, placed, where, totals)
    write_outline(out, about, items, by_label, structure, found, parts, groups, part_items, group_rules, plans, where, left_out, still,
                  placed, totals, structure_problems, headings, tables, returned, repair)
    print(f"outline: {out / 'outline.md'}")
    print(json.dumps({"calls": report["calls"], "items_per_list": totals, "places_per_item": how_many_places,
                      "nothing_to_write": report["nothing_to_write"],
                      "first_pass_faults": sum(first_faults.values()), "after_asking_again": sum(final_faults.values()),
                      "plan_faults": {k: v["check"] for k, v in plans.items() if v["check"]},
                      "structure_problems": structure_problems}, indent=1))
    return {"s2_chars": len(s_user), "batches": len(batches), "batch_chars": [len(place_input(parts or [], groups, b, returned=returned)) for b in batches],
            "plan_calls": len(parts), "plan_chars": {k: None for k in part_keys}}


def write_items(out, items, placed, where, totals):
    lines = ["# Items", "", "Totals per bucket (in parts / group / whole / left out / no response / not criteria / not placed):"]
    for lst, t in totals.items():
        lines.append(f"- {LIST_NAME[lst]} ({t['total']}): {t['in_parts']} / {t['group']} / {t['whole']} / {t['left_out']} / "
                     f"{t['no_response']} / {t['not_criteria']} / {t['not_placed']}")
    lines.append("")
    for x in items:
        it = x["item"]
        p = placed.get(x["label"])
        at = {"left_out": "left out", "no_response": "no response", "not_criteria": "not a scoring criterion"}.get(where.get(x["label"]))
        end = ("not placed" if not p else f"{at}: {p['reason']}" if at else ", ".join(p["places"]))
        lines.append(f"- **{x['label']}** ({it.list}{', ' + it.priority if it.priority else ''}) {one_line(it.text)}"
                     f"  _heading: {x['heading'] or 'not known'}; matrix: {x['hint'] or 'no place'}; placed: {end}_")
    (out / "items.md").write_text("\n".join(lines) + "\n")


def write_outline(out, about, items, by_label, structure, found, parts, groups, part_items, group_rules, plans, where, left_out, still,
                  placed, totals, problems, headings, tables, returned=None, repair=None):
    returned = returned or {}
    shown = set()

    def L(lab):
        if lab in shown or lab not in by_label:
            return lab
        shown.add(lab)
        return f"{lab} ({one_line(by_label[lab]['item'].text, 160)})"

    refs = {h["ref"]: f"{h['ref']} {h['title']} (d{h['doc_no']} p{h['page']})" for h in headings}
    refs.update({t["ref"]: f"{t['ref']} table under {t['section'] or 'no heading'} (d{t['doc_no']} p{t['page']})" for t in tables})

    def cite(c):
        return refs.get(c, str(c))

    s = structure or {}
    pres = f"{found.get('prescribed')}. {found.get('why', '')}" if found else "not found: the step failed"
    w = [f"# Outline for {about}", "", f"Buyer prescribes the outline: {pres}", "", f"Structure source: {s.get('source', 'none')}. {s.get('why', '')}", ""]
    if problems:
        w += ["Structure problems: " + "; ".join(problems), ""]
    w += ["## Coverage"]
    for lst, t in totals.items():
        w.append(f"- {LIST_NAME[lst]}: {t['total']} in all; {t['in_parts']} placed in parts, {t['group']} at a group of parts, "
                 f"{t['whole']} whole response, {t['left_out']} left out, {t['no_response']} need no response, "
                 f"{t['not_criteria']} not scoring criteria, {t['not_placed']} not placed")
    if repair:
        w += ["", "## What was checked and changed", "",
              f"Parts before ({repair['parts_before']}): " + "; ".join(f"{k} {t}" for k, t in repair["before_titles"]),
              f"Parts after ({repair['parts_after']}): " + "; ".join(f"{k} {t}" for k, t in repair["after_titles"]), "",
              f"{len(repair['findings'])} findings, {len(repair['changes'])} changes, {len(repair['refusals'])} refused calls, "
              f"{repair['turns']} turns, {repair['moved_items']} items now placed differently ({repair['places_added']} also placed, "
              f"{repair['places_removed']} taken out of a part, {repair['items_moved']} moved).", ""]
        w += [f"- {c['did']} (finding {c['finding']}: {c['reason']})" for c in repair["changes"]] or ["- No change was made."]
        w += ["", "### Questions for you"]
        for q in repair["questions"]:
            w += ["", f"- {q['question']} (finding {q['finding']})"] + [f"  - {o['label']}" for o in q["options"]] + ["  - None of these"]
        if not repair["questions"]:
            w.append("- none")
        w += ["", "### Findings left as they are"]
        for f in repair["findings"]:
            if f["state"] == "left":
                w.append(f"- {f['id']} {f['what']}: left as it is. {f.get('reason', '')}")
            elif f["state"] == "open":
                w.append(f"- {f['id']} {f['what']}: not settled.")
        if not any(f["state"] in ("left", "open") for f in repair["findings"]):
            w.append("- none")
    w += ["", "## Pass/fail conditions"]
    for x in items:
        if x["item"].list == "gate":
            p = placed.get(x["label"])
            at = ("not placed" if not p else f"{p['status']}: {p['reason']}" if not p["places"] else ", ".join(p["places"]))
            w.append(f"- {L(x['label'])}: {at}")
    w += ["", "## What to return"]
    for p in parts:
        if p.get("kind") != "section":
            w.append(f"- {p['key']} {p.get('title')} ({p['kind']}){' - limit: ' + p['limit'] if p.get('limit') else ''}")
    for q in (s.get("returned_as") or []) if returned and isinstance(s.get("returned_as"), list) else []:
        if isinstance(q, dict):
            w.append(f"- {q.get('name')} (file; answers {', '.join(labels_of(q.get('parts')))}) - {q.get('why')}")
    w += ["", "## Attachments only to be read"]
    for a in s.get("attachments") or []:
        if isinstance(a, dict) and a.get("decision") == "read only":
            w.append(f"- {a.get('ref')}: {a.get('what')} - {a.get('reason')}")
    w += ["", "## Parts"]
    by_key = {p["key"]: p for p in parts}
    group_of_part = {k: g for g in groups for k in labels_of(g.get("parts"))}
    order, done = [], set()
    for p in parts:
        g = group_of_part.get(p["key"])
        if g is None:
            order.append(("part", p))
        elif g["key"] not in done:
            done.add(g["key"])
            order.append(("group", g))

    def part_block(p):
        k = p["key"]
        w.extend(["", f"### {k} {p.get('title')} ({p.get('kind')}{', proposed' if p.get('proposed') else ''})",
                  f"Limit: {p.get('limit') or 'none'}. Scored under: {', '.join(L(c) for c in (p.get('criteria') or [])) or 'none'}.",
                  "Comes from: " + ("; ".join(cite(c) for c in (p.get('cite') or [])) or "nothing cited") + ".",
                  f"From the buyer's item {', '.join(p['from'])}." if p.get("from") else "Added (proposed)."])
        if returned.get(k):
            w.append(f"Returned as: {'; '.join(returned[k])}.")
        pl = plans.get(k)
        if not pl or not pl["plan"]:
            w.append("No plan (the call gave nothing usable).")
            return
        d = pl["plan"]
        w.extend(["", f"What it is: {d.get('what_it_is', '')}", "", "Must show:"])
        w.extend(f"- {m.get('text')} [{', '.join(L(x) for x in labels_of(m.get('labels')))}]" for m in d.get("must_show") or [] if isinstance(m, dict))
        sp = d.get("split") if isinstance(d.get("split"), dict) else {}
        if sp.get("decision") == "split":
            w.extend(["", "At section level:"] + [f"- {L(x)}" for x in labels_of(sp.get("at_part_level"))] + ["", "Subsections:"])
            for sub in sp.get("subsections") or []:
                if isinstance(sub, dict):
                    w.append(f"- {sub.get('title')}{' (proposed)' if sub.get('proposed') else ''}: {', '.join(labels_of(sub.get('labels')))}")
        else:
            w.extend(["", f"No split. {sp.get('reason', '')}"])
        w.extend(["", "Items and what to say:"])
        w.extend(f"- {L(r.get('label'))}: " + (f"Nothing to write: {r.get('say')}" if r.get("nothing_to_write") is True else f"{r.get('say')}")
                 for r in d.get("items") or [] if isinstance(r, dict))
        w.extend(["", "Risks:"] + [f"- {r}" for r in d.get("risks") or []])
        if pl["check"]:
            w.extend(["", "Checks failed: " + "; ".join(pl["check"])])

    for kind, obj in order:
        if kind == "part":
            part_block(obj)
            continue
        w += ["", f"## {obj.get('title')} ({obj['key']})", "", f"Applies to all of {obj.get('title')}:"]
        w += [f"- {L(x['label'])}" for x in group_rules.get(obj["key"], [])] or ["- nothing placed here"]
        for k in labels_of(obj.get("parts")):
            if k in by_key:
                part_block(by_key[k])
    w += ["", "## Applies to the whole response"] + [f"- {L(x['label'])}" for x in items if where.get(x["label"]) == "whole"]
    w += ["", "## Not scoring criteria"] + [f"- {L(x['label'])}: {placed[x['label']]['reason']}"
                                           for x in items if where.get(x["label"]) == "not_criteria"]
    w += ["", "## Left out"] + [f"- {L(x)}: {placed[x]['reason']}" for x in left_out]
    w += ["", "## Needs no response, for you to check"] + [f"- {L(x['label'])}: {placed[x['label']]['reason']}"
                                                          for x in items if where.get(x["label"]) == "no_response"]
    w += ["", "## Not placed (no answer)"] + [f"- {L(x)}" for x in still]
    (out / "outline.md").write_text("\n".join(w) + "\n")


if __name__ == "__main__":
    info = asyncio.run(run(sys.argv[1:]))
    if "--sizes" in sys.argv:
        print(json.dumps({k: v for k, v in info.items() if k != "plan_chars"}))
