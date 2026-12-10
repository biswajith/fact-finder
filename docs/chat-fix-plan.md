# Chat: what is still parked

Rewritten 2026-12-10, after stages 1-5 of the chat fix plan landed (commits a0b4abe to 0a5c52b). Only the items we
parked are here. What was built, and why, is in DECISIONS 9.55-9.56. The full plan as it stood, with the section numbers
those entries cite (5.2, 8.x, 9.x), is `git show 0a5c52b:docs/chat-fix-plan.md`.

Rules that still apply: any change to model-facing wording needs the owner's approval. Each fix runs only the cases it
targets, about $0.15, and the full set runs once.

## Parked

1. **A correction does not undo the wrong change.** The user says "Sorry, I meant the 3rd one" after the chat renamed the
   4th part, and the chat renames the 3rd without putting the 4th back. Or the user says "No wait, not that one" after a
   delete, and the chat deletes the right fact but never restores the wrong one. The chat is told what its last turn changed
   (the last-turn note), and that is not enough. This matters more now that named changes run without a yes.
   Proposed fix, by code: when the last turn changed something and the new message corrects it, the plan must first put
   that change back, or it is sent back. This needs one short new sentence for the model, for approval.
   Cases: `bd-rename-then-correct`, `bu-correct-before-delete`.
2. **Check questions are read as plain questions.** "Does the outline follow the RFP?" gets kind `question`, not
   `check`, so the approved "list only the problems" note is never used. Those replies run 266-333 words.
   Cases: `check-then-fix`, `check-reply-is-short` (the first reply of each).
3. **The extra tick-off round.** In about 20 of 35 turns the loop spends a model call that only ticks plan steps (about 6%
   of turn time). Code cannot tell when a free-text step is done. Proposed wording change in `prompts/plan-execute.md`,
   for approval: mark a step done in the same reply as the call that finishes it, including the last step. This needs a
   run to check that steps are not ticked too early.
4. **The on-screen note covers the outline only.** The last table, calendar or chart the conversation made is not named
   to the model. This needs wording for approval.
5. **After an edit the chat card still draws the whole outline.** Showing only the changed parts, with a link to the
   whole outline, is web work. It was left out of stage 4, to be done if shorter replies are not enough.
6. **"Put X under Y" leaves X as an empty part.** The outline editor moves the items and keeps the emptied part.
   Case: `bd-nest-part`.
7. **A renamed buyer part's original title is not shown** on the outline page or the chat card, only in the downloaded
   outline. Showing it needs `buyer_title` on the API wire.

## Not yet done

- **The full test set, once (about $1):** the 33 work-session cases, the 16 blind cases, and the old chat eval
  (`evals/chat/durham.yaml`; 34 of its 48 cases run, and the other 14 name documents Durham never had). Asked
  2026-12-10, "not yet".
- **The Java port's recorded answers.** The owner chose to refresh them once all stages land, and they now have.
