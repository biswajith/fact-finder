// What the call speakers step shows: a colour for each person, who counts as team, and the changes one click makes.
import type { Speaker, SpeakerPatch } from '../api/types';

export const SIDE_LABEL: Record<string, string> = { buyer: 'Buyer', ours: 'Our team', other: 'Other party' };
const SIDES = ['buyer', 'ours', 'other'];

/** The model's suggestion, or null when it had none ("unknown" is the server's word for no suggestion). */
export const suggestionOf = (s: Speaker): string | null => (SIDES.includes(s.proposed) ? s.proposed : null);

export const openCount = (speakers: Speaker[]): number => speakers.filter((s) => !s.side || s.side === 'unknown').length;
export const changedCount = (speakers: Speaker[]): number => speakers.filter((s) => s.side && suggestionOf(s) && s.side !== suggestionOf(s)).length;

/** Each person with no side takes the suggested one; a person with no suggestion stays open. */
export function acceptAll(speakers: Speaker[]): SpeakerPatch[] {
  return speakers.flatMap((s) => {
    const side = suggestionOf(s);
    return !s.side && side ? [{ id: s.id, side }] : [];
  });
}

/** The names of one call's speakers mapped to a colour index, in the order they appear. */
export const colourIndex = (speakers: Speaker[]): Map<string, number> => new Map(speakers.map((s, i) => [s.name, i]));

/** How many lines each person speaks, from the lines of the call. */
export function lineCounts(lines: { speaker: string }[]): Map<string, number> {
  const out = new Map<string, number>();
  for (const l of lines) if (l.speaker) out.set(l.speaker, (out.get(l.speaker) ?? 0) + 1);
  return out;
}

