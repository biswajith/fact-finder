import { describe, expect, it } from 'vitest';
import type { Widget } from '../api/types';
import { keptTry, pinnedFrom, sourcesText, triedAs, usesText, wantsWriting, widgetPreview } from './widgetsView';

const widget = (over: Partial<Widget> = {}): Widget => ({
  id: 'wg_0123456789', title: 'Deadlines', about: 'Every deadline', scope: { codes: ['D'], flags: [], words: [], skip_levels: [], without: [], fact_ids: [] },
  shape: 'writeup', refresh: 'on_open', origin: 'bid', version: 1, made: 'test', created: '', pinned_from: '', writeup_id: '', chart_id: '',
  generated_at: '', stale: false, writing: false, error: null, fact_count: 3, sources: [], ...over,
});

describe('the facts a widget uses', () => {
  it('are told by count and source, never by category', () => {
    const sources = [{ level: 1, label: 'the RFP and addenda', count: 12 }, { level: 4, label: 'our notes', count: 1 }];
    expect(sourcesText(sources)).toBe('12 from the RFP and addenda, 1 from our notes');
    expect(usesText(13, sources)).toBe('Uses 13 facts: 12 from the RFP and addenda, 1 from our notes');
    expect(usesText(1, [{ level: 2, label: 'the call', count: 1 }])).toBe('Uses 1 fact: 1 from the call');
    expect(usesText(0, [])).toBe('Uses 0 facts');
  });
});

describe('a widget is written when shown', () => {
  it('when nothing is written yet or it is out of date', () => {
    expect(wantsWriting(widget())).toBe(true);
    expect(wantsWriting(widget({ writeup_id: 'w_1', stale: true }))).toBe(true);
    expect(wantsWriting(widget({ writeup_id: 'w_1' }))).toBe(false);
  });

  it('never when asked only by hand, a chart, being written, or failing', () => {
    expect(wantsWriting(widget({ refresh: 'by_hand' }))).toBe(false);
    expect(wantsWriting(widget({ shape: 'chart' }))).toBe(false);
    expect(wantsWriting(widget({ writing: true }))).toBe(false);
    expect(wantsWriting(widget({ error: 'no key' }))).toBe(false);
  });
});

describe('the cards', () => {
  it('know which chat block they were pinned from', () => {
    expect(pinnedFrom([widget({ pinned_from: 'w_9' })], 'w_9')?.id).toBe('wg_0123456789');
    expect(pinnedFrom([widget()], 'w_9')).toBeUndefined();
  });

  it('say what they hold while the layout is edited', () => {
    expect(widgetPreview(widget())).toBe('Not written yet');
    expect(widgetPreview(widget({ writing: true }))).toBe('Being written');
    expect(widgetPreview(widget({ writeup_id: 'w_1' }))).toBe('A summary from 3 facts');
    expect(widgetPreview(widget({ shape: 'chart', chart_id: 'c_1', fact_count: 1 }))).toBe('A chart from 1 fact');
  });
});

describe('a trial write-up', () => {
  const scope = { codes: ['D'], words: ['due'] };
  const tried = { id: 'w_1', as: triedAs('Every deadline ', scope) };
  it('is kept while the draft asks for the same thing from the same facts', () => {
    expect(keptTry(tried, 'Every deadline', { codes: ['D'], words: ['due'] })).toBe('w_1');
  });
  it('is not kept once what it asks for or its facts change, or when there was none', () => {
    expect(keptTry(tried, 'Every deadline, with its date', scope)).toBe('');
    expect(keptTry(tried, 'Every deadline', { codes: ['D'] })).toBe('');
    expect(keptTry(undefined, 'Every deadline', scope)).toBe('');
  });
});
