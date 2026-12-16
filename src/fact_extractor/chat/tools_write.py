"""The tools that change something: edit, delete, add and restore a fact, set a keyed value, raise and resolve a conflict. Each goes through `Ledger`, the one write API; the chat adds the guards and the notes to the model."""

from __future__ import annotations

import re
from collections.abc import Sequence

from pydantic import BaseModel

from ..bid.keys import figures
from ..domain.records import Rec, as_list, rec_of, strs, sub, text
from ..domain.types import Json
from ..domain.keys import clean_key
from ..ledger import State
from ..text import stems
from . import points
from .args import (
    AddFactArgs, DeleteFactArgs, EditFactArgs, RaiseConflictArgs, ResolveConflictArgs, RestoreFactArgs,
    SetValueArgs,
)
from .check import check_fact
from .ctx import Ctx
from .errors import ToolError
from .guards import check_figures_kept

STALE_NOTE = ("These facts may still state what you just changed. If one says the same thing, update it too in this turn with "
              "edit_fact, keeping the rest of its text; if it is unclear whether it should change, raise_conflict. Tell the "
              "customer which facts you updated.")


STALE_NOTE_RESTRICTED = ("These facts may still state what you just changed. If one says the same thing, update it too in this turn with "
                         "edit_fact, keeping the rest of its text. If it is unclear whether it should change, leave it and say so in "
                         "your closing line.")
OPEN_CONFLICT_NOTE_RESTRICTED = "An open conflict covers these facts: leave it as it is and say so in your closing line."


def offers(ctx: Ctx, name: str) -> bool:
    """Whether the tool can be called in this turn: the chat offers every tool; a headless turn only the ones it lists. A note that
    sends the model to a tool must check this (DECISIONS 9.38): a note naming a tool that is not offered is refused when followed."""
    return ctx.offered is None or name in ctx.offered


def open_conflict_note(ctx: Ctx) -> str:
    return OPEN_CONFLICT_NOTE if offers(ctx, "resolve_conflict") else OPEN_CONFLICT_NOTE_RESTRICTED


def dump(model: BaseModel) -> Rec:
    """The arguments of a model as plain data, without the fields that were not given."""
    raw: Json = model.model_dump(exclude_none=True)
    return rec_of(raw)


async def edit_fact_tool(ctx: Ctx, a: EditFactArgs) -> Rec:
    fields = {k: v for k, v in dump(a).items() if k in ("text", "category", "flags", "note")}
    if not fields:
        raise ToolError("nothing to change: give at least one of text, category, flags, note")
    current = ctx.ledger.state().get(a.fact_id)
    if current is not None and a.text is not None and a.values_removed is not True:
        check_figures_kept(text(current, "text"), a.text)
    f = ctx.ledger.edit_fact(a.fact_id, fields, a.reason, source="chat")
    out: Rec = {"ok": True, "fact": points.brief(f)}
    if "text" in fields:
        # Other facts may still state what this edit changed (one value written in several places).
        found = await check_fact(ctx.ledger, ctx.checker, f, source="chat", tlog=ctx.tlog, kind="edited", raise_conflicts=False)
        if found.get("may_be_out_of_date"):
            out["may_be_out_of_date"] = found["may_be_out_of_date"]
            out["note"] = STALE_NOTE if offers(ctx, "raise_conflict") else STALE_NOTE_RESTRICTED
        elif found.get("check_skipped"):
            out["check_skipped"] = found["check_skipped"]
    return out


async def delete_fact_tool(ctx: Ctx, a: DeleteFactArgs) -> Rec:
    ctx.ledger.delete(a.fact_id, a.reason, source="chat")
    return {"ok": True}


async def restore_fact_tool(ctx: Ctx, a: RestoreFactArgs) -> Rec:
    if not ctx.ledger.undoable(a.fact_id):
        raise ToolError(f"nothing to restore: {a.fact_id} was never changed")
    return {"ok": True, "fact": points.brief(ctx.ledger.restore(a.fact_id, source="chat"))}


async def add_fact_tool(ctx: Ctx, a: AddFactArgs) -> Rec:
    if not a.citation_ids:
        raise ToolError("give citation_ids: the source unit IDs (d<no>:<unit>) of the fact it relates to, from get_fact citations or search")
    unknown = [i for i in a.citation_ids if ctx.ledger.cite(i) is None]
    if unknown:
        raise ToolError(f"no source unit {', '.join(unknown)}; cite units as d<no>:<unit ID>, as get_fact shows them")
    f = ctx.ledger.add(dump(a), source="chat")
    out: Rec = {"ok": True, "fact": points.brief(f)}
    found = await check_fact(ctx.ledger, ctx.checker, f, source="chat", tlog=ctx.tlog, raise_conflicts=offers(ctx, "raise_conflict"))
    raised = strs(found, "conflicts_raised")
    if raised:
        ctx.conflict_ids.extend(raised)
        out["note"] = ("The added fact may contradict an existing one; a conflict was raised for the customer to choose. Tell "
                       "the customer, and do not resolve it yourself.")
    out.update(found)
    return out


# --- keyed values ---------------------------------------------------------------------------------------


def names_key(values: Sequence[Rec], key: str, said: str) -> bool:
    """Whether the customer's messages name this key: one of its thing-words (proposal.due: "proposal"), or its value's figure when
    no other key of the kind holds a figure they quoted ("the $7,900,000 is out of date")."""
    thing, _, attribute = key.rpartition(".")
    if stems(thing.replace("-", " ")) & stems(said):
        return True
    quoted = figures(said)
    siblings = [v for v in values if v["key"] != key and text(v, "key").rpartition(".")[2] == attribute]
    mine = next((v for v in values if v["key"] == key), None)
    return mine is not None and bool(figures(text(mine, "value")) & quoted) and not any(figures(text(v, "value")) & quoted for v in siblings)


def ambiguous_key(values: Sequence[Rec], key: str, said: str) -> list[Rec]:
    """The other keys the customer may have meant, or [] when the key is clearly the one: other keys measure the same thing
    (the same attribute: users, due, limit) and the customer's messages name none of this key's own words. Code decides this,
    not the model: a wrong guess silently changes the wrong value."""
    attribute = key.rpartition(".")[2]
    siblings = [v for v in values if v["key"] != key and text(v, "key").rpartition(".")[2] == attribute]
    if not siblings or not said or names_key(values, key, said):
        return []
    return [v for v in values if text(v, "key").rpartition(".")[2] == attribute]


# Attributes that are a date in the bid. A key with one of them can be confused with every other key with one of them: the customer
# says "the date" or "the deadline" and each of proposal.due, award.date, go-live.date, contract.start fits (a test bid, 2026-12-05: the
# chat took "the buyer moved the date to January 2" for proposal.due). Same-attribute siblings alone would miss this, as the
# attributes differ (due, date, start).
DATE_ATTRIBUTES = frozenset({"date", "due", "deadline", "start", "end", "expiry", "expires", "open", "close", "closing", "opening"})
MAX_CANDIDATES = 12


def confusable_keys(values: Sequence[Rec], key: str) -> list[str]:
    """The keys the customer could mean when a plan says `key` and they did not name it: `key` first, then every other key with
    the same attribute, and, when the attribute is a date's (`DATE_ATTRIBUTES`), every other key with a date attribute. Fewer
    than two keys means nothing to choose between: []."""
    attribute = key.rpartition(".")[2]
    kinds = DATE_ATTRIBUTES if attribute in DATE_ATTRIBUTES else {attribute}
    keys = [text(v, "key") for v in values if text(v, "key") != key and text(v, "key").rpartition(".")[2] in kinds]
    return [key, *keys][:MAX_CANDIDATES] if keys else []


def _mentions(key: str, said: str) -> bool:
    return re.search(rf"(?<![\w.-]){re.escape(key)}(?![\w-])", said, re.I) is not None


def guessed_keys(ctx: Ctx, assumed: str, steps: Sequence[str]) -> list[str]:
    """The keys to ask the customer about, when a plan's assumption names a keyed value they did not (DECISIONS 9.40): the plan
    guesses which of several values they mean. Only a plan with an `assumed` is checked (setting a value is guarded by set_value
    itself); the keys are looked for in the assumption and the steps, as whole tokens. A key the customer named, or picked on a
    card last turn, is not a guess. [] when nothing is guessed."""
    if not assumed.strip() or not ctx.said:
        return []
    values = ctx.ledger.state().values
    mentioned = " ".join([assumed, *steps])
    for v in values:
        key = text(v, "key")
        if key in ctx.chosen or not _mentions(key, mentioned) or names_key(values, key, ctx.said):
            continue
        found = confusable_keys(values, key)
        if found:
            return found
    return []


RECORDS_NOTE = ("These facts keep their wording as records of what each source said; every reading of them now shows the current "
                "value. Do not edit them unless the customer asked for the records to change.")
OPEN_CONFLICT_NOTE = ("An open conflict covers these facts: resolve it too with resolve_conflict, with the choice the customer "
                      "stated.")
KEPT_NOTE = ("The key already held that value, the bid team's, under review against a document read after the team set it. "
             "Setting it again chose Keep ours on that conflict (kept_conflict), which is now resolved: the team's value "
             "stands, decided, and nothing else changed.")


def _known_key(state: State, a: SetValueArgs) -> None:
    """A key no value has is added only with `new`; a key that is not one is the ledger's to refuse."""
    key = clean_key(a.key)
    if key and a.new is not True and state.value(key) is None:
        raise ToolError(f"no value has the key {key}; read the keys with get_values, or give new: true to add a new key")


def refuse_if_ambiguous(ctx: Ctx, state: State, key: str) -> None:
    """Refuse a key the customer did not name among several of a kind, unless they clicked it on a card last turn. The refusal sends
    the model to ask_customer with the keys, which are kept for it (it must offer all) and for the safety net."""
    others = [] if key in ctx.chosen else ambiguous_key(state.values, key, ctx.said)
    if not others:
        return
    listed = others[:12]
    shown = "; ".join(f"{v['key']} = {v['value']}" for v in listed)
    if not offers(ctx, "ask_customer"):
        raise ToolError("Ambiguous: the customer did not name which of these values to change. Change nothing for this key and say so "
                        "in your closing line. The values: " + shown)
    ctx.ambiguous_keys = [text(v, "key") for v in listed]
    raise ToolError("Ambiguous: the customer did not name which of these values to change. Change nothing. Call ask_customer "
                    "with kind \"value\" and these keys: " + shown)


async def set_value_tool(ctx: Ctx, a: SetValueArgs) -> Rec:
    state = ctx.ledger.state()
    key = a.key.strip().lower()
    before = state.value(key)
    refuse_if_ambiguous(ctx, state, key)
    _known_key(state, a)
    v = ctx.ledger.set_value(a.key, a.value, a.kind, reason=a.reason, source="chat", new=a.new is True)
    if v.get("unchanged"):
        return {"ok": True, "unchanged": True, "note": "The key already holds that value; nothing was written."}
    if v.get("kept"):
        return {"ok": True, "key": v["key"], "value": v["value"], "kept_conflict": v["kept"], "note": KEPT_NOTE}
    state = ctx.ledger.state()
    out: Rec = {"ok": True, "key": v["key"], "old": before["value"] if before else None, "new": v["value"]}
    records = [f for f in state.visible() if f.get("key") == v["key"] and f.get("value_now")]
    if records:
        out["facts_left_as_records"] = [f["fact_id"] for f in records]
        out["note"] = RECORDS_NOTE
    behind = set(strs(before or {}, "fact_ids"))
    open_conflicts = [c["id"] for c in state.conflicts if c["status"] == "open" and set(strs(c, "fact_ids")) & behind]
    if open_conflicts and a.kind == "decision":
        out["open_conflicts"] = open_conflicts
        out["note"] = (text(out, "note") + " " + open_conflict_note(ctx)).strip()
    return out


# --- conflicts ----------------------------------------------------------------------------


async def raise_conflict_tool(ctx: Ctx, a: RaiseConflictArgs) -> Rec:
    options = as_list([dump(o) for o in a.options])
    c = ctx.ledger.raise_conflict(a.title, a.description, [*a.fact_ids], options=options, source="chat")
    ctx.conflict_ids.append(text(c, "id"))
    return {"ok": True, "conflict_id": c["id"], "note": "The customer will see this and choose. Do not resolve it yourself."}


def _check_can_answer(known: Rec | None) -> None:
    """A conflict the tool may not answer: a company-rule one (a person's click does it) or one already resolved."""
    if known is not None and known.get("origin") == "policy":
        raise ToolError("a company-rule conflict is answered only by a person's click on its card on the Conflicts page, as the role that "
                        "approves it: nothing was changed. Tell the customer to click the card; never answer it, approve it or decline it yourself.")
    if known is not None and known["status"] == "resolved":
        chosen = text(sub(known, "resolution"), "label")
        raise ToolError(f"that conflict is already resolved{f' (as: {chosen})' if chosen else ''}, so nothing was changed. Tell the "
                        "customer; they can reopen it on the Conflicts page if they want to choose again.")


async def resolve_conflict_tool(ctx: Ctx, a: ResolveConflictArgs) -> Rec:
    if a.dismissed and a.option is not None:
        raise ToolError("dismissed (not a real conflict) takes no option: leave option out, and give the customer's words as text")
    if a.option is not None and a.text is not None:
        raise ToolError("give option or text, not both: option is an index from list_conflicts, text a custom answer")
    _check_can_answer(ctx.ledger.state().conflict(a.conflict_id))
    c = (ctx.ledger.dismiss(a.conflict_id, a.text, source="chat") if a.dismissed
         else ctx.ledger.resolve(a.conflict_id, a.option, a.text, source="chat"))
    out: Rec = {"ok": True, "status": c["status"], "resolution": c["resolution"]}
    if c.get("asked"):
        out.update(asked=c["asked"], note="Ask the buyer was recorded: nothing changed and the conflict stays open until the customer chooses.")
    return out
