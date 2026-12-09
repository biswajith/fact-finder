import { describe, expect, it } from 'vitest';
import type { OverviewArrangement } from '../api/types';
import { addedByAssistant, barOf, isLocked, roleName, suggestionAddLabel, whyOf, whyText } from './arrangementView';

const NONE: OverviewArrangement = {
  planned: false, planned_by: '', planned_at: '', role: '', roles: [], arranged_by_reader: false, standard: false, why: [], left_off: [], suggestions: [], locked: [],
};
const PLANNED: OverviewArrangement = { ...NONE, planned: true, planned_by: 'assistant', role: 'bid_manager', roles: ['bid_manager', 'bid_writer'], locked: ['gates', 'submission', 'dates'] };

describe('the bar', () => {
  it('shows only for a bid the assistant laid out', () => {
    expect(barOf(undefined).visible).toBe(false);
    expect(barOf(NONE).visible).toBe(false);
    expect(barOf(PLANNED).visible).toBe(true);
  });
  it('says who it is laid out for and lets the role change', () => {
    const b = barOf(PLANNED);
    expect(b.byline).toBe('Laid out for this bid by the assistant, for a bid manager');
    expect(b.roleLocked).toBe('');
    expect(b.banner).toBe('');
    expect(b.standardLabel).toBe('Show the standard Overview');
    expect(barOf({ ...PLANNED, role: 'bid_writer' }).byline).toContain('for a bid writer');
  });
  it('locks the role and tells the reader once they arranged it', () => {
    const b = barOf({ ...PLANNED, arranged_by_reader: true });
    expect(b.roleLocked).toMatch(/arranged/);
    expect(b.roleLocked).toContain('Back to the assistant’s layout');
    expect(b.wayBack).toBe('Back to the assistant’s layout');
    expect(b.banner).toBe('You arranged this Overview. The assistant will only suggest changes now.');
  });
  it('locks the role on the standard Overview and offers the way back, with no banner', () => {
    const b = barOf({ ...PLANNED, standard: true, arranged_by_reader: true });
    expect(b.roleLocked).toMatch(/standard/);
    expect(b.standardLabel).toBe('Back to the assistant’s layout');
    expect(b.banner).toBe('');
    expect(b.wayBack).toBe('');
  });
  it('offers no way back before the reader arranges', () => {
    expect(barOf(PLANNED).wayBack).toBe('');
  });
});

describe('the reasons', () => {
  const why = [
    { key: 'scoring', title: 'Scoring', kind: 'left_off', text: 'Scoring left off: nothing cites it' },
    { key: 'gates', title: 'Gates', kind: 'kept', text: 'Always shown' },
    { key: 'risks', title: 'Risks', kind: 'library', text: 'Risks added from the library: 4 facts on this bid' },
    { key: 'told', title: 'What the buyer told us', kind: 'added', text: 'A call transcript was uploaded' },
    { key: 'buyer', title: 'Buyer', kind: 'kept', text: 'Buyer facts' },
  ];
  it('groups kept, added, library, then left off, keeping the order within a group', () => {
    const l = whyOf({ why, role: 'bid_manager' }, []);
    expect(l.rows.map((r) => r.key)).toEqual(['gates', 'buyer', 'told', 'risks', 'scoring']);
    expect(l.order).toMatch(/Gates/);
    expect(whyOf({ why, role: 'bid_writer' }, []).order).toMatch(/Requirements/);
  });
  it('names the widgets the reader added after the layout', () => {
    const shown = [
      { key: 'gates', title: 'Gates', widget: false, planned: false },
      { key: 'told', title: 'What the buyer told us', widget: true, planned: true },
      { key: 'w-ins', title: 'Insurance levels', widget: true, planned: false },
    ];
    expect(whyOf({ why, role: 'bid_manager' }, shown).byYou).toEqual([{ key: 'w-ins', title: 'Insurance levels' }]);
  });
  it('puts the card name first once', () => {
    expect(whyText(why[0])).toEqual({ lead: 'Scoring', rest: ' left off: nothing cites it' });
    expect(whyText(why[1])).toEqual({ lead: 'Gates', rest: ': Always shown' });
  });
});

describe('cards', () => {
  it('marks what the assistant made or picked', () => {
    expect(addedByAssistant({ id: 'w1', planned: 'changed' }, [])).toBe(true);
    expect(addedByAssistant({ id: 'w2', planned: '' }, [{ key: 'w2', kind: 'library' }])).toBe(true);
    expect(addedByAssistant({ id: 'w3', planned: '' }, [{ key: 'w3', kind: 'kept' }])).toBe(false);
  });
  it('locks a card only on a planned, non-standard Overview', () => {
    expect(isLocked(PLANNED, 'gates')).toBe(true);
    expect(isLocked(PLANNED, 'buyer')).toBe(false);
    expect(isLocked({ ...PLANNED, standard: true }, 'gates')).toBe(false);
    expect(isLocked(NONE, 'gates')).toBe(false);
    expect(isLocked(undefined, 'gates')).toBe(false);
  });
  it('words a suggestion', () => {
    expect(suggestionAddLabel({ kind: 'add', title: 'What changed' })).toBe('Add What changed');
    expect(suggestionAddLabel({ kind: 'show', title: 'Scoring' })).toBe('Show Scoring');
    expect(roleName('bid_writer')).toBe('Bid writer');
  });
});
