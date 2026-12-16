"""`use_skill`: the how-to of one area, loaded when the model asks (`skills.py`). Read only."""

from __future__ import annotations

from ..domain.records import Rec
from .args import UseSkillArgs
from .ctx import Ctx
from .errors import ToolError
from .skills import SKILLS


async def use_skill_tool(ctx: Ctx, a: UseSkillArgs) -> Rec:
    skill = SKILLS.get(a.name)
    if skill is None:
        raise ToolError(f"no skill {a.name!r}; the skills are: {', '.join(SKILLS)}")
    return {"skill": skill.name, "text": skill.body}
