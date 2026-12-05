> Archived (2026-12-05): built, or superseded. The code as built is described in DECISIONS 9.40 and docs/CHAT.md.

# Plan: the chat asks with choices (`ask_customer`)

Status: built (backend) 2026-12-04: steps 1 and 2 (tool, checks, labels, loop stop, stored `ask`, safety net, `choice` on the API, next turn). Card and Playwright (step 3), eval case and Java-port to-do (step 4) are not done. Built as DECISIONS 9.40.

## The problem

On Caldera the customer asked to move a date to January 2. `set_value` refused because four keyed dates fit (the
selection, go-live, migration and shortlist-demonstration dates; `ambiguous_key`, DECISIONS 7). Changing nothing was right.
But the model then wrote the question as prose with four fact links. The customer had to type an answer ("the go-live
one"), and the next turn had to read that answer from words again, which is the same guess the refusal exists to avoid.
The question also left out each date's current value, so the four were hard to tell apart.

## The decision

A new chat tool, `ask_customer`, works like Claude's AskUserQuestion: it ends the turn and the interface shows a card
with one button per choice. Unlike AskUserQuestion, **the model never writes an option's text.** It names the options by
ID (a value key or a fact ID). Code checks every ID and writes each button's label from the stored data, so a choice
cannot be dropped, reworded or made up. A click sends back the chosen ID, and code treats that ID as named by the customer.

This follows the rule for chat tools in DECISIONS (written for the chart tool, 2026-12-04): the description says exactly what the
tool needs, code checks it strictly, and every refusal says what was wrong and what to send, so the model can fix the
call itself. Nothing is silently accepted, cut or repaired.

## The tool

### Arguments (`args.py`, `AskCustomerArgs`, `extra="forbid"`)

| field | type | rule |
|---|---|---|
| `question` | string | Required. One question, 10 to 200 characters, ending in `?`. No `[[...]]` markers. It must not contain any option's key or fact ID: the card shows the options. |
| `kind` | `"value"` or `"fact"` | Required. `value`: the options are keys of keyed values (from `get_values` or a `set_value` refusal). `fact`: they are fact IDs (from `search`, `get_fact`, `about`). |
| `options` | list of strings | Required. 2 to 12 IDs of that kind, all different. |

There is no free-text option and no `label` field. Code always adds a last button, "None of these", which puts the
cursor in the message box.

### Description (`tooltext.py`, `ASK_CUSTOMER`)

It states, in this order:
- When to call it: the customer must pick one of several known things before you can go on. Above all, after `set_value`
  refuses as Ambiguous, call it with every key the refusal lists.
- What it does: it ends your turn. The customer sees the question and one button per option, with a label code writes
  from the stored value or fact. Their pick comes back next turn as the key or fact ID they chose.
- What it needs, field by field, as in the table above, including "do not list the options in the question".
- What it is not for: a question with no fixed answers ("what is the new figure?"). Ask that in your answer text.
- Call it alone in its round, after any other tools, and at most once a turn.

### Checks, each with its own error (`tools_ask.py`)

Order matters: the shape is checked first (pydantic, `bad_arguments`), then each rule below. Each error names the field,
what was wrong, and what to send instead. The wording is a draft; the tests assert each one.

1. Bad `kind`: `kind must be "value" (keys of keyed values) or "fact" (fact IDs); got "date"`.
2. Too few or too many: `options: give 2 to 12 IDs to choose between, not 1; with one option, there is nothing to ask: go on with it`.
3. Repeats: `options: go-live.date is given twice; every option must be different`.
4. Unknown IDs, kind `value`: `options: no value has the key golive.date; use keys exactly as get_values or the set_value refusal gives them, for example selection.date`. Kind `fact`: `options: no fact f_123; use fact IDs that search, get_fact or about returned`. Every unknown ID is named, not just the first.
5. Wrong kind: an option that is a fact ID under `value` (or a key under `fact`): `options: f_5abdb7d08b is a fact ID, but kind is "value"; give keys, or set kind to "fact"`.
6. A `set_value` refusal this turn left out: `options: the set_value refusal listed 4 keys; migration.date is missing. Give every key it listed`.
7. Question length, missing `?`, a marker, or an option ID in the question: one error for each, naming the rule.
8. Called with other tools in the same round: `call ask_customer alone, after the other tools of this turn have returned`.
9. A second call in the turn: `you already asked the customer this turn; end your answer`.
10. While a plan that waits for a yes is being shown: refused the same way other tools are refused outside their phase (`guards.check_phase`).

### What a successful call does

- It stores the ask on the turn (`ctx.asked`): question, kind, options with their code-written labels, and an `ask_id`.
- It returns `{"ok": true, "asked": true, "note": "The customer sees the question and the choices. Write nothing more; your turn ends."}`.
- The round loop stops after it, like a plan that waits (`rounds.py`, `r.waiting`): no more tool rounds, no compose. The
  reply text is the question.
- The stored reply gets `ask: {ask_id, question, kind, options: [{id, label, detail}]}`, and `planning.status` is `ASKED`,
  so the next message is routed as the answer to the chat's own question (`asked_route`, DECISIONS 9.32).

### Labels (code only)

- `value`: the key in words, then the current value, then where it comes from. For example
  "Go-live date: 1 March 2027 (Dates, 1. Introduction)". The detail line is the fact text it was read from, cut to 120 characters.
- `fact`: the fact's text cut to 120 characters, then its section.

## The safety net: an ambiguity always ends in a card

If `set_value` refused as Ambiguous this turn and the turn ends without a successful `ask_customer` (the model wrote prose,
or its calls kept failing), code builds the card itself from the refused keys, with the question
"Which value did you mean to change?". The customer never gets the prose-only question again. The turn log records
`"ask": "by code"` so we can count how often the model misses it.

## The answer comes back

- **The card (`Message.tsx`, new `AskCard.tsx`):** the question, one button per option (label and detail line), and
  "None of these". While it is the last message, the buttons can be clicked. After that, it shows the option that was
  picked and the buttons are disabled.
- **The request:** a click posts the message `text` (the option's label, so the history reads well) with
  `choice: {ask_id, option}`. The API refuses with 400 when there is no stored ask with that `ask_id` as the last
  assistant message, or when the option is not one of its options. A typed message has no `choice` and is handled as today.
- **The next turn:** `asked_prompt` gets one more line: "The customer picked: <key or fact ID> (<label>)". For `value`,
  the picked key goes on `ctx.chosen`, and `ambiguous_key` returns `[]` for a key in it: the customer named it by clicking,
  so `set_value` on that key goes through and `set_value` on another sibling key is still checked as today.

## What it replaces

- **The prose question after an Ambiguous refusal.** The `set_value` refusal text changes to "Change nothing. Call
  ask_customer with kind "value" and these keys: ...". DECISIONS 7 gets a line on the card.
- **Later, `propose_plan`'s `question`.** That is the other way the chat asks (while exploring, as text). It can only ask
  open questions, so it stays for now. Once the card works, a second step decides whether exploring may call
  `ask_customer` too. That needs a measured eval run, so it is not part of this change.

## What is left alone

- `ambiguous_key` itself: when something is ambiguous is unchanged.
- Plan approvals ("yes" judged by `judge.py`) and conflict choices. Both could use the card later.
- The Java port: this app is its reference. The port will need the tool, the `choice` field and the card. Note it in the
  port's to-do when this lands.

## Tests

Offline, with `OPENAI_API_KEY=` empty. No model calls without asking first.

- **Unit (`tests/chat/test_chat_ask.py`):** every check above, with its error text. Labels for both kinds. The safety
  net builds the card when the model wrote prose. A picked key makes `ambiguous_key` return `[]` for that key only. The
  round loop stops after the tool.
- **API:** `choice` with a wrong `ask_id` or option gets 400. A good `choice` reaches the turn.
- **Playwright (`web/e2e`):** with a canned turn (`route.fulfill`), the card shows four buttons with their values.
  Clicking one sends the `choice`, the card then shows it as picked and disabled, and "None of these" puts the cursor in
  the message box. The rules in CLAUDE.md apply ("done means": build, `--repeat-each=3`, the whole suite, a break that
  turns each new test red).
- **Eval (ask first, one run per side):** the existing `ambiguous-*` chat cases, plus a new Caldera case that moves "the
  date" to January 2 and expects an ask with all four keys and no change. A second message carries the `choice` and expects
  the go-live date changed and nothing else.

## Order of work

1. Tool, checks, labels, `ctx.asked`, loop stop, the stored `ask`, and the safety net (backend, unit tests).
2. The `choice` on the API and the next turn (`asked_prompt`, `ctx.chosen`), with API tests.
3. The card and the click (web, Playwright).
4. The eval case, run once per side after approval. DECISIONS entry, `docs/CHAT.md`, and a to-do line for the Java port.

1 and 3 touch different files and can run in parallel once the stored `ask` shape above is fixed. 2 needs 1.
