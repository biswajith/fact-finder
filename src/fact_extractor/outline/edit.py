"""The customer changes a stored outline in their own words, or withdraws one of their instructions.

The outline is not made again. The draft is rebuilt from the record as the repair left it (`resume.draft_of`) and the customer's
words become an open finding of check I (`instructions.instruction_finding`). The repair agent carries it out with the checked tools
and ends with `done`, or says with `no_change` what stops it. Code keeps their words as an instruction, with what the changes did
(`instructions.instruction_of`): the words are handed back to the agent when the outline is made again. Only the parts whose plan
input changed are planned again, and a new record is made (`run.record_of`). When nothing could be done, nothing is made
(`Edited.record` is None) and the reason is returned.

An instruction is "applied" only when the agent ended it with `done`. When it changed something and then ended with `no_change`
(it could not do the rest), what it changed is kept and the instruction is "not applied" with that reason, which the chat is told
(`why_not`) beside what was done. When no tool refused it either (the reason is the agent's own claim), the agent is sent back once
with the tools it has not tried (`second_go`), and what it does then is taken; one that still ends so is marked `unbacked`.

A withdrawal calls no repair: the instruction is no longer applied again, but what it changed stays in this outline (the
coordinator's choice, not yet confirmed by the owner: DECISIONS 9.49). Its guidance stops at once: the parts it guided are planned
again.

The customer's words go to the outline's model as theirs; words that quote one of our own facts (a call, deal notes) are refused
before anything is asked (`check_quoted`). Refusals are strict and precise (`OutlineError`); nothing is stored here.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from ..domain.records import Rec, as_list, recs, strs, sub, text
from ..ledger import Ledger
from ..llm.completion import CompletionClient
from ..matrix import View
from .answer import MAX_WORDS, answerable, now
from .asking import Asker, Watch
from .building import opening
from .draft import Draft
from .errors import OutlineError
from .gather import internal_guard, one_line
from .edits import CHANGED
from .instructions import WHAT_EDIT, instruction_finding, instruction_of, next_id, withdraw
from .repair import repair_turns
from .resume import draft_of, fresh, remade, resumed_run, words_end, words_turns
from .run import record_of
from .state import Run
from .texts import P_EDIT

STALE = " (the customer's instructions are applied again), then change it"  # `resume.fresh`
NOT_CARRIED = "the instruction could not be carried out: finding {finding} is {state} after the turns{last}; nothing was changed"
QUOTED = ("the instruction quotes our own notes or a call, which never go to the outline's model: say it again without the quote")
NO_REFUSAL = ("No tool refused instruction {iid}: the reason you gave ({reason}) is your own, not a refusal by a tool. "
              "Tools you have not tried for it: {tools}. Try the one that fits now and end with done. Call no_change again only if a tool "
              "has refused it, and then give the refusal you got as the reason.")  # the one message of the second go, code-built (not a prompt file)
SECOND_GO_TURNS = 2  # the most turns of that second go
SHOWN_WORDS = 60  # characters of an instruction's words a refusal shows


@dataclass(frozen=True)
class Edited:
    """What a change in words or a withdrawal gave. `record`: the new outline (no `id`: the caller stores it), or None when nothing
    changed (nothing new is stored). `edited`, for words: {"instruction", "words", "state" ("applied"|"not applied"), "did",
    "refused", "why_not", "also_changed", "changed", and "unbacked": true with "untried" (the edit tools it did not use) when it ended
    not applied and no tool refused it}; for a withdrawal: {"withdrawn", "words", "stays"}."""

    record: Rec | None
    edited: Rec


def editable(record: Rec) -> str:
    """"" when the stored outline can be changed in words; else the reason, with what to do instead."""
    if answerable(record):
        return f"outline {text(record, 'id')} was made before it could be changed in words: make the outline again"
    return ""


def check_edit(record: Rec, *, words: str | None, withdraw: str | None) -> Rec | None:
    """The instruction to withdraw, or None for a change in words. OutlineError (what was wrong and what to send instead) when the
    request cannot be one."""
    why = editable(record)
    if why:
        raise OutlineError(why)
    if (words is None) == (withdraw is None):
        raise OutlineError("words and withdraw: send exactly one of them, words (the customer's instruction) or withdraw (the ID of one "
                           "of their instructions)")
    if words is not None:
        n = len(words.strip())
        if not 1 <= n <= MAX_WORDS:
            raise OutlineError(f"words: it is {n} characters; send 1 to {MAX_WORDS} characters of the customer's own words")
        return None
    return _withdrawable(record, str(withdraw))


def _withdrawable(record: Rec, iid: str) -> Rec:
    """The instruction of the record with this ID, not yet withdrawn."""
    given = recs(record, "instructions")
    instr = next((i for i in given if text(i, "id") == iid), None)
    if instr is None:
        have = ", ".join(f'{text(i, "id")} ("{one_line(text(i, "words"))[:SHOWN_WORDS]}")' for i in given)
        raise OutlineError(f"withdraw: {iid!r} is not one of the customer's instructions in outline {text(record, 'id')}; "
                           + (f"they are: {have}" if have else "this outline has no instructions"))
    if text(instr, "state") == "withdrawn":
        raise OutlineError(f"instruction {iid} was already withdrawn on {text(instr, 'withdrawn_at')[:10]}")
    return instr


def check_quoted(words: str, texts: Sequence[str], names: Sequence[str]) -> None:
    """OutlineError when the words hold one of our own facts (from a call or deal notes) or name one of those documents: they would
    reach the outline's model. The same match as the prompt guard (`asking.Asker`): the whole text of the fact."""
    if any(t and t in words for t in [*texts, *names]):
        raise OutlineError(QUOTED)


def _started(client: CompletionClient, ledger: Ledger, view: View, *, record: Rec,
             watch: Watch, closed: Mapping[str, Rec]) -> tuple[Run, Draft, list[str], list[str]]:
    """The run and the draft of the stored outline, rebuilt, and shown as it stood (`building.opening`); the bid checked first. (run,
    draft, internal texts, internal names). No model is asked."""
    g = fresh(ledger, view, record, then=STALE)
    texts, names = internal_guard(ledger, g)
    run = resumed_run(record, g, Asker(client, texts, names, watch.progress, watch.build), closed=closed)
    d = draft_of(record, g, skip=None, closed=closed)
    opening(run.asker, d)
    return run, d, texts, names


async def edit_outline(client: CompletionClient, ledger: Ledger, view: View, *, record: Rec, words: str,
                       watch: Watch = Watch(), closed: Mapping[str, Rec] | None = None) -> Edited:
    """The outline after the customer's instruction in their own words (`Edited`). `closed`: the record's questions already answered
    with no change (`stored.closed_questions`).

    OutlineError when the request cannot be one (`check_edit`), when the bid changed since the outline was made, when the words quote
    one of our own facts, when an internal fact reaches a prompt, or when the agent left the instruction unsettled. Nothing is stored
    here."""
    check_edit(record, words=words, withdraw=None)
    said = words.strip()
    run, d, texts, names = _started(client, ledger, view, record=record, watch=watch, closed=dict(closed or {}))
    check_quoted(said, texts, names)
    iid = next_id(d.instructions)
    d.findings[iid] = instruction_finding(iid, said, d, what=WHAT_EDIT)
    since = (len(d.changes), len(d.refusals))
    _, turns = await words_turns(run, d, iid, step="8-edit", purpose=P_EDIT, saying="Changing the outline", what=NOT_CARRIED)
    if unbacked(d, iid, since=since):
        turns += await second_go(run, d, iid, since=since)
    got = edited_of(d, iid, since=since, words=said)
    if not got["changed"]:
        return Edited(None, got)
    instr = instruction_of(d, iid, since=since[0], words=said, source="words", at=now())
    if got["state"] != "applied":
        instr.update(state="not applied", reason=got["why_not"])
    d.instructions.append(instr)
    await remade(run, d, record, turns=turns)
    return Edited(record_of(run, client, view), got)


def tried(d: Draft, iid: str, since: int) -> set[str]:
    """The tools that changed something for the instruction since `since` (where this edit's changes start)."""
    return {text(c, "tool") for c in d.changes[since:] if c.get("finding") == iid}


def untried(d: Draft, iid: str, since: int) -> list[str]:
    """The tools that carry out an instruction (`CHANGED`) that no change of this edit made for it, in the tool table's order."""
    done = tried(d, iid, since)
    return [t for t in CHANGED if t not in done]


def unbacked(d: Draft, iid: str, *, since: tuple[int, int]) -> bool:
    """Whether the instruction ended not applied with no tool refusal behind it: the reason is the agent's own claim."""
    refused = [r for r in d.refusals[since[1]:] if sub(r, "call").get("finding") == iid]
    return text(d.findings[iid], "state") != "fixed" and not refused


async def second_go(run: Run, d: Draft, iid: str, *, since: tuple[int, int]) -> int:
    """Send an instruction that ended not applied with no refusal back to the agent, once (up to `SECOND_GO_TURNS` turns), with the
    tools it has not tried (`NO_REFUSAL`); what it does then is taken as it ends. An agent that does nothing leaves the finding as it
    was. OutlineError as `words_turns` says when it asks the customer. Returns the turns used."""
    f = d.findings[iid]
    before = f["state"], f["reason"]
    f["state"], f["reason"] = "open", ""
    d.named_in.pop(iid, None)  # its turns count from 1 again
    told = NO_REFUSAL.format(iid=iid, reason=before[1] or "(none)", tools=", ".join(untried(d, iid, since[0])))
    refused = len(d.refusals)
    turns = await repair_turns(run.asker, d, step="8-edit-again", purpose=P_EDIT, saying="Looking at the instruction again",
                               first=[told], turns_left=SECOND_GO_TURNS)
    if f["state"] in ("open", "not settled"):
        f["state"], f["reason"] = before
    else:
        words_end(d, iid, refused=refused, what=NOT_CARRIED)
    return turns


def edited_of(d: Draft, iid: str, *, since: tuple[int, int], words: str) -> Rec:
    """What the instruction did, as the chat tells it: what its calls did, what was refused and why, why it is not applied (it ended
    with no_change, after changes or none), and what the checks changed after it for other findings. `since`: where this edit's
    changes and refusals start."""
    f = d.findings[iid]
    mine = [c for c in d.changes[since[0]:] if c.get("finding") == iid and c.get("tool") in CHANGED]
    others = [c for c in d.changes[since[0]:] if c.get("finding") != iid and c.get("tool") in CHANGED]
    refused = [text(r, "message") for r in d.refusals[since[1]:] if sub(r, "call").get("finding") == iid]
    done = text(f, "state") == "fixed"
    out: Rec = {"instruction": iid, "words": words, "state": "applied" if done else "not applied", "did": as_list(text(c, "did") for c in mine),
                "refused": as_list(refused), "why_not": "" if done else text(f, "reason"), "also_changed": as_list(text(c, "did") for c in others),
                "changed": bool(mine)}
    if unbacked(d, iid, since=since):
        out.update(unbacked=True, untried=as_list(untried(d, iid, since[0])))
    return out


async def withdraw_instruction(client: CompletionClient, ledger: Ledger, view: View, *, record: Rec, instruction: str,
                               watch: Watch = Watch(), closed: Mapping[str, Rec] | None = None) -> Edited:
    """The outline with one of the customer's instructions withdrawn (`Edited`): it is not applied again when the outline is made
    again, and the parts it guided are planned again without it; what it changed stays. No
    repair call is made. A new record is always made: the instructions changed.

    OutlineError when the request cannot be one (`check_edit`) or the bid changed since the outline was made. Nothing is stored here."""
    check_edit(record, words=None, withdraw=instruction)
    run, d, _, _ = _started(client, ledger, view, record=record, watch=watch, closed=dict(closed or {}))
    instr = next(i for i in d.instructions if text(i, "id") == instruction)
    withdraw(instr, now())
    await remade(run, d, record, turns=0)
    stays = as_list(strs(instr, "did"))
    return Edited(record_of(run, client, view), {"withdrawn": instruction, "words": text(instr, "words"), "stays": stays})

