import { describe, expect, it } from 'vitest';
import type { Speaker } from '../api/types';
import { SIDE_LABEL, acceptAll, changedCount, colourIndex, lineCounts, openCount, suggestionOf } from './speakersView';

const sp = (name: string, side: string, proposed: string): Speaker => ({ id: name, name, side, proposed, why: '', organisation: '', title: '', note: '', acts_for: '' });

describe('call speakers', () => {
  const speakers = [sp('Dana', '', 'buyer'), sp('Tom', 'ours', 'ours'), sp('Kevin', '', 'unknown'), sp('Ann', 'buyer', 'other')];

  it('names the sides, and an unknown side has no word', () => {
    expect(['buyer', 'ours', 'other', 'unknown'].map((k) => SIDE_LABEL[k] ?? '')).toEqual(['Buyer', 'Our team', 'Other party', '']);
  });

  it('treats "unknown" as no suggestion', () => {
    expect(speakers.map(suggestionOf)).toEqual(['buyer', 'ours', null, 'other']);
  });

  it('counts who is still open and who was moved off the suggestion', () => {
    expect(openCount(speakers)).toBe(2);
    expect(changedCount(speakers)).toBe(1);
  });

  it('accepts only the suggestions of people with no side', () => {
    expect(acceptAll(speakers)).toEqual([{ id: 'Dana', side: 'buyer' }]);
  });

  it('gives each person a colour in the order they appear, and counts their lines', () => {
    expect([...colourIndex(speakers)]).toEqual([['Dana', 0], ['Tom', 1], ['Kevin', 2], ['Ann', 3]]);
    expect([...lineCounts([{ speaker: 'Dana' }, { speaker: '' }, { speaker: 'Dana' }, { speaker: 'Tom' }])]).toEqual([['Dana', 2], ['Tom', 1]]);
  });
});
