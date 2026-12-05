"""`ask_customer`: the model ends its turn with a question and a card of choices (DECISIONS 9.40).

The model gives the question, the kind of option and the option IDs; code checks each, writes the labels (`ask.py`) and stores the
card on the turn (`ctx.asked`). Every refusal names the field, what was wrong and what to send instead, so the model can fix the
call. Order: who is calling and when (a card already asked, other tools in the round), then `kind`, how many options, repeats, IDs
of the wrong kind, IDs that do not exist, the keys a set_value refusal listed, and last the question itself.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from ..domain.records import Rec
from ..ledger import State
from . import ask
from .args import ASK_KINDS, ASK_OPTIONS, ASK_QUESTION, AskCustomerArgs
from .ctx import Ctx
from .errors import ToolError

ASK_CUSTOMER = "ask_customer"
NOTE = "The customer sees the question and the choices. Write nothing more; your turn ends."
_MARKER = re.compile(r"\[\[.*?\]\]", re.S)


def _twice(n: int) -> str:
    return "twice" if n == 2 else f"{n} times"


def _quoted(ids: Sequence[str]) -> str:
    return ", ".join(ids)


def _is_value(state: State, i: str) -> bool:
    return state.value(i) is not None


def _is_fact(state: State, i: str) -> bool:
    f = state.get(i)
    return f is not None and not f["deleted"]


def _check_caller(ctx: Ctx) -> None:
    if ctx.asked is not None:
        raise ToolError("you already asked the customer this turn; end your answer")
    if ctx.other_calls:
        raise ToolError("call ask_customer alone, after the other tools of this turn have returned")


def _check_count(options: Sequence[str]) -> None:
    low, high = ASK_OPTIONS
    n = len(options)
    if low <= n <= high:
        return
    why = ("; with one option, there is nothing to ask: go on with it" if n == 1
           else "; with none, there is nothing to ask" if n == 0 else f"; keep the {high} most likely")
    raise ToolError(f"options: give {low} to {high} IDs to choose between, not {n}{why}")


def _check_repeats(options: Sequence[str]) -> None:
    repeated = {o: options.count(o) for o in dict.fromkeys(options) if options.count(o) > 1}
    if repeated:
        raise ToolError("options: " + "; ".join(f"{o} is given {_twice(n)}" for o, n in repeated.items())
                        + "; every option must be different")


def _wrong_kind(state: State, kind: str, options: Sequence[str]) -> None:
    """An option that is a fact ID under `value`, or a value key under `fact`, is named as the wrong kind."""
    here, other = (_is_value, _is_fact) if kind == "value" else (_is_fact, _is_value)
    wrong = [o for o in options if not here(state, o) and other(state, o)]
    if not wrong:
        return
    many = len(wrong) > 1
    what = ("fact IDs" if many else "a fact ID") if kind == "value" else ("value keys" if many else "a value key")
    give, flip = ("keys", "fact") if kind == "value" else ("fact IDs", "value")
    raise ToolError(f"options: {_quoted(wrong)} {'are' if many else 'is'} {what}, but kind is \"{kind}\"; "
                    f"give {give}, or set kind to \"{flip}\"")


def _unknown(state: State, kind: str, options: Sequence[str], *, example: str) -> None:
    """An option that is no value key (`value`) or no fact (`fact`): every one is named."""
    unknown = [o for o in options if not (_is_value if kind == "value" else _is_fact)(state, o)]
    if not unknown:
        return
    if kind == "fact":
        raise ToolError(f"options: {'no fact' if len(unknown) == 1 else 'no facts'} {_quoted(unknown)}; "
                        "use fact IDs that search, get_fact or about returned")
    raise ToolError(f"options: {'no value has the key' if len(unknown) == 1 else 'no value has the keys'} {_quoted(unknown)}; "
                    "use keys exactly as get_values or the set_value refusal gives them" + (f", for example {example}" if example else ""))


def _check_listed(ctx: Ctx, kind: str, options: Sequence[str]) -> None:
    """Every key the set_value refusal of this turn listed is an option: the customer must be able to pick the one they meant."""
    left = [k for k in ctx.ambiguous_keys if k not in options]
    if kind == "value" and left:
        raise ToolError(f"options: the set_value refusal listed {len(ctx.ambiguous_keys)} keys; {_quoted(left)} "
                        f"{'is' if len(left) == 1 else 'are'} missing. Give every key it listed")


def _names(option: str, question: str) -> bool:
    return re.search(rf"(?<![\w.-]){re.escape(option)}(?![\w-])", question, re.I) is not None


def _check_question(q: str, options: Sequence[str]) -> None:
    low, high = ASK_QUESTION
    if q != q.strip():
        raise ToolError("question: must not start or end with spaces; send the question alone")
    if not low <= len(q) <= high:
        raise ToolError(f"question: it is {len(q)} characters; give {low} to {high}, one short question")
    if not q.endswith("?"):
        raise ToolError("question: must end with \"?\"; ask one question the buttons answer, for example \"Which date do you mean?\"")
    if _MARKER.search(q):
        raise ToolError("question: must not contain a [[...]] marker; write plain words, the card shows the options")
    named = [o for o in options if _names(o, q)]
    if named:
        raise ToolError(f"question: must not name the option {named[0]}; the card shows every option, so ask without listing "
                        "them, for example \"Which date did you mean?\"")


async def ask_customer_tool(ctx: Ctx, a: AskCustomerArgs) -> Rec:
    _check_caller(ctx)
    if a.kind not in ASK_KINDS:
        raise ToolError(f"kind must be \"value\" (keys of keyed values) or \"fact\" (fact IDs); got \"{a.kind}\"")
    _check_count(a.options)
    _check_repeats(a.options)
    state = ctx.ledger.state()
    example = next(iter(ctx.ambiguous_keys), "") or (state.values[0]["key"] if state.values else "")
    _wrong_kind(state, a.kind, a.options)
    _unknown(state, a.kind, a.options, example=str(example))
    _check_listed(ctx, a.kind, a.options)
    _check_question(a.question, a.options)
    ctx.asked = ask.build(state, question=a.question, kind=a.kind, ids=a.options)
    return {"ok": True, "asked": True, "note": NOTE}
