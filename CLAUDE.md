# fact-extractor

When someone writes "Ayar, ..." or brings a support ticket about the app, load the `ayar` skill (`.claude/skills/ayar/SKILL.md`) and follow it.

Why the code is the way it is: `docs/DECISIONS.md`.

## General, never tuned to one RFP

Prompts and code must work for any RFP, proposal or deal, never for one test document.

- No words, names, numbers or examples from a test RFP (Durham, Ulster, Caldera) in prompts, code rules or tool messages.
- Fix the principle behind a failure, not the single case. If a change only makes one eval case pass, it is a patch: say so.
- Before trusting a prompt or code fix, test it on cases it was not written against: another bid, another kind of
  conflict or document. Say how many cases and runs back a claim; one run on the cases that drove the fix proves nothing. Never call a model in tests or diagnosis without asking: run commands with `OPENAI_API_KEY=` (empty).

## Playwright tests (`web/e2e`)

- Explore the app with the Playwright MCP (`.mcp.json`) on a server of its own, never on 8797 (the suite's) or 8765 (a real one):
  `OPENAI_API_KEY= uv run python web/e2e/server.py --port 8798 --root web/e2e/.scratch-mcp`. Stop it when done.
- The code the MCP reports is a draft. In a spec: relative URLs (`baseURL` is set); `getByRole` with the accessible name,
  scoped to its row, region or dialog; no MCP refs, `nth()`, CSS classes, or `getByTestId` unless our code sets that
  `data-testid` (React Spectrum's `rsp-*` IDs are not ours); real `route.fulfill` handlers; `await expect(...)`
  assertions, not `waitFor`.
- Data: set it up through the API. A test that makes a named bid calls `removeBid` first; a chat test calls `resetChat`
  (`web/e2e/helpers.ts`). Never leave Durham changed for the tests after it.
- Assert behavior, scoped, never just the text you typed; wait for something present before asserting something gone. No
  `try/catch` or conditionals around assertions, no `waitForTimeout`, `networkidle` or `force`.
- Done means: `npm run build`, then the new tests with `--repeat-each=3` and, once, only the existing specs the change
  affects (`npm --prefix web run e2e -- <spec files>`), not the whole suite; and a break in the app that turns each new test
  red. Show the output.
