"""The chat's skills: the loader (`chat/skills.py`), the list in the system prompt and `use_skill`. No model is called."""

import pytest
from chatkit import ctx_of
from ledger_kit import make_bid

from fact_extractor.chat.errors import ToolError
from fact_extractor.chat.holder import ModelHolder
from fact_extractor.chat.prompt import system_prompt
from fact_extractor.chat.skills import SKILLS, SkillFileError, parse_skill, parse_skills, skill_list
from fact_extractor.chat.tools import BY_NAME, READ_TOOLS, TOOL_SPECS
from fact_extractor.ledger import Ledger
from fact_extractor.llm import Scripted

GOOD = "---\nname: a-skill\nwhen: asked about a thing\n---\nDo this, then that.\n"


def test_a_skill_file_gives_its_name_when_and_body():
    s = parse_skill("a-skill.md", GOOD)
    assert (s.name, s.when, s.body) == ("a-skill", "asked about a thing", "Do this, then that.")


@pytest.mark.parametrize("file, raw, why", [
    ("a-skill.md", "name: a-skill\nwhen: x\n\nbody\n", "header between two ---"),
    ("a-skill.md", "---\nname: a-skill\n---\nbody\n", "needs name and when"),
    ("a-skill.md", "---\nname: a-skill\nwhen: x\nmore: y\n---\nbody\n", "header line"),
    ("a-skill.md", "---\nname: a-skill\nname: a-skill\nwhen: x\n---\nbody\n", "header line"),
    ("other.md", GOOD, "must be the file's name"),
    ("Bad_Name.md", "---\nname: Bad_Name\nwhen: x\n---\nbody\n", "lower-case words"),
    ("a-skill.md", "---\nname: a-skill\nwhen:   \n---\nbody\n", "when is empty"),
    ("a-skill.md", "---\nname: a-skill\nwhen: x\n---\n\n  \n", "body is empty"),
])
def test_a_bad_skill_file_is_refused_with_what_is_wrong(file, raw, why):
    with pytest.raises(SkillFileError, match=why):
        parse_skill(file, raw)


def test_a_name_used_twice_or_no_file_is_refused():
    with pytest.raises(SkillFileError, match="given twice"):
        parse_skills([("a-skill.md", GOOD), ("a-skill.md", GOOD)])
    with pytest.raises(SkillFileError, match="no skill files"):
        parse_skills([])


def test_the_list_is_one_line_per_skill_and_is_in_the_static_system_prompt():
    two = parse_skills([("a-skill.md", GOOD), ("b-skill.md", GOOD.replace("a-skill", "b-skill").replace("a thing", "b thing"))])
    assert skill_list(two) == "a-skill: asked about a thing\nb-skill: asked about b thing"
    assert "company-rules" in SKILLS and all(f"{s.name}: {s.when}" in system_prompt() for s in SKILLS.values())
    assert system_prompt() == system_prompt() and "{skills}" not in system_prompt()
    assert "use_skill" in system_prompt()


async def skill(ctx, **args):
    """The tool called with these arguments (its own argument is called name, so `use` of chatkit cannot pass it)."""
    return await BY_NAME["use_skill"].run(ctx, args)


@pytest.fixture
def ctx(tmp_path):
    return ctx_of(Ledger(make_bid(tmp_path, [])), ModelHolder(Scripted()))


async def test_use_skill_gives_the_body(ctx):
    got = await skill(ctx, name="company-rules")
    assert got == {"skill": "company-rules", "text": SKILLS["company-rules"].body}


async def test_an_unknown_skill_is_refused_listing_the_skills(ctx):
    with pytest.raises(ToolError, match="the skills are: company-rules"):
        await skill(ctx, name="nope")


async def test_use_skill_takes_a_name_and_nothing_else(ctx):
    with pytest.raises(ToolError):
        await skill(ctx)
    with pytest.raises(ToolError):
        await skill(ctx, name="company-rules", more=1)


def test_use_skill_only_reads_so_it_works_while_exploring():
    assert BY_NAME["use_skill"].changes == () and "use_skill" in READ_TOOLS
    spec = next(t for t in TOOL_SPECS if t["function"]["name"] == "use_skill")["function"]
    assert spec["parameters"]["required"] == ["name"]
