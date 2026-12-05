# Plan: the app writes who spoke, the model writes what was said

Status: plan only (2026-12-04). Nothing is built. The prompt wording below needs the user's approval.

## The problem

On the Caldera call a fact read "Priya asks whether Caldera holds win-theme sessions." The line was Marcus Bell's, and
the app had stored Marcus Bell as its speaker. The model typed the wrong name when it wrote the plain sentence.

Counted offline on that call: 123 sentences, 40 start with the speaker's name, 1 names the wrong speaker.

## Why it can happen

Who spoke a line is recorded twice:

1. **The app's record.** Each line of a call has a speaker. It is worked out once for the whole call, shown on the
   intake screen, and a person confirms the speakers there.
2. **The model's sentence.** The instructions ask for a sentence that stands on its own and names the person, so the
   model types the speaker's name again. Nothing checks this copy.

The copy people read is the unchecked one.

A correction to what I said in the chat: the app's record is not taken from the transcript by code alone. A model call
finds who speaks each line, and code keeps only names the document itself writes. So the record can be wrong too. The
point of this plan still holds: there should be one record of who spoke, in the place a person reviews, and not a second
copy that nobody checks.

## The idea

- The model writes only what was said.
- The app puts the recorded speaker in front, in one place, when it builds the bid's fact list.

Example:

- Today, typed by the model: "Priya asks whether Caldera holds win-theme sessions."
- After, the model writes: "Does Caldera run win-theme sessions today?"
- The app shows: "Marcus Bell: Does Caldera run win-theme sessions today?"

## Why in one place

A fact's sentence is used as it is in about 40 places: the fact list, search, the chat, conflicts, the rule check,
grouping, summaries, widgets, the compliance matrix. Only two of them (the chat and the conflict "who said it" line)
add the recorded speaker today.

If the model stopped writing the name and nothing else changed, "who said it" would vanish from most of the app. Adding
it in 40 places is how things get missed. So the app adds it once, where the bid's fact list is built, and every place
gets it without being touched.

## Steps

1. **Instruction for calls.** One new line in the call instructions (wording below).
2. **Add the speaker when the bid's list is built.** For a fact whose lines all have the same recorded speaker, the
   shown text becomes "Name: sentence". This is the step that already sets each call fact's level from who spoke, so
   it uses the speakers as they are now. If a person corrects a speaker later, the name follows at the next build.
3. **Remove what this makes unneeded.** The chat adds "X speaking" to each call fact today, and the conflict view has
   its own "who said it" line. Review both and delete what the new text already covers.
4. **Leave these as they are:**
   - A fact that spans both sides (our question, their "yes") already shows the transcript's own words.
   - A fact shown in the transcript's own words keeps them. When those words do not already carry the name (a line in
     the middle of someone's turn), the app adds the name in front the same way.
   - A fact a person edited keeps the person's text.
5. **Version.** The call instructions get a new version, so calls are read again and other document types are not.
6. **Docs.** An entry in DECISIONS, for the Java port.

## Wording to approve

One line added to the call instructions, under the rules for a conversation:

> Do not name the speaker in a statement: who spoke is recorded with the unit and shown with the fact. State what was
> said. Name the organisation or person it is about, and anyone else it mentions, as the unit does.

## What this does not fix

- **Other people named in a sentence** ("asks Neil whether…"). The model still writes those. Today's earlier change
  (C6) covers them: the model must point to the line a name came from. Whether to refuse a sentence that names someone
  found in none of its lines is a separate decision.
- **A wrong speaker in the app's record.** That shows on the intake screen, where a person can correct it.
- **Deal notes.** Their lines have no speaker in the same way. Not in this plan.

## Open questions

1. The exact form shown: "Marcus Bell: …" or "Marcus Bell (our side): …".
2. Whether searching for a person's name should find every line they spoke. With the name in the text, it will.
3. Chat and search eval cases that expect today's wording on call facts need a look before the change.

## How to check

- Offline tests: the text is built from the recorded speaker; a mixed-speaker fact is untouched; an edited fact is
  untouched; a corrected speaker shows at the next build.
- Then one reading of the Caldera call, which costs model tokens, so ask first. Look for:
  - no sentence that starts with a speaker's name typed by the model;
  - every call fact shows its recorded speaker;
  - the rule check still raises only the planned action (one more model call).
- A single run is noisy. Say so in the result.

## Details

- Call instructions: `src/fact_extractor/playbooks/call-transcript.md` (its `version` goes from 1 to 2).
- Where each line gets its speaker: `extract/speakers.py` `find_voices`, kept on the document as `voices`; sides and
  names in `speakers`, confirmed at intake (`bid/intake.py`).
- Where levels are set from who spoke: `bid/levels.py` `apply_levels`, called from `bid/build.py`.
- Speaker added today only in: `chat/points.py` `_speaking`, `ledger/voices.py`.
- The fact: `f_919dfca2ff`, unit `p3.13` of the call in the Caldera bid.
