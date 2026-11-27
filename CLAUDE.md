# fact-extractor

When someone writes "Ayar, ..." or brings a support ticket about the app, load the `ayar` skill (`.claude/skills/ayar/SKILL.md`) and follow it.

Why the code is the way it is: `docs/DECISIONS.md`. Never call a model in tests or diagnosis without asking: run commands with `OPENAI_API_KEY=` (empty).
