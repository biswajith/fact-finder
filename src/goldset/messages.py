"""The pieces of a user message that several stages share: the task prompt, a todo item, why an item failed."""

from .deps import Deps
from .schemas import Item, Task


def task_head(deps: Deps, task: Task) -> str:
    prompt = deps.prompts[task.prompt_id]
    return f"TASK PROMPT ({prompt.id})\n{prompt.text}"


def mode_head(deps: Deps, task: Task) -> str:
    return f"{task_head(deps, task)}\n\nMODE: {task.mode}; OUTPUT FORMAT: {task.output_format}"


def item_block(item: Item) -> str:
    crit = "\n".join(f"- {c}" for c in item.acceptance)
    return f"TODO ITEM {item.id}\ncase_type: {item.case_type}\ninstruction: {item.instruction}\nacceptance criteria:\n{crit}"


def bullets(lines: list[str]) -> str:
    return "\n".join(f"- {line}" for line in lines)


def reasons(item: Item) -> list[str]:
    """Why the item's last attempt failed: the code checks, the gate, the adjudicator."""
    if not item.history:
        return []
    last = item.history[-1]
    out = list(last.check_errors)
    if last.gate is not None:
        out += [f"gate {r}" for r in last.gate.failing]
    if last.verdict is not None:
        out += [f"adjudicator: {r}" for r in last.verdict.reasons]
        if last.verdict.fix_instructions:
            out.append(f"adjudicator fix: {last.verdict.fix_instructions}")
    return out


def clip(text: str, n: int = 600) -> str:
    return text if len(text) <= n else text[:n] + " ..."
