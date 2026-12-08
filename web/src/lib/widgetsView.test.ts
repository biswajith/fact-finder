import { describe, expect, it } from 'vitest';
import type { Widget } from '../api/types';
import { formText, keptTry, pinnedFrom, sourcesText, tableCsv, triedAs, usesText, wantsWriting, widgetPreview } from './widgetsView';

const widget = (over: Partial<Widget> = {}): Widget => ({
  id: 'wg_0123456789', title: 'Deadlines', about: 'Every deadline', scope: { codes: ['D'], flags: [], words: [], skip_levels: [], without: [], fact_ids: [], playbooks: [] },
  shape: 'writeup', columns: [], refresh: 'on_open', origin: 'bid', version: 1, made: 'test', created: '', pinned_from: '', writeup_id: '', table_id: '', chart_id: '',
  generated_at: '', stale: false, writing: false, error: null, fact_count: 3, sources: [], planned: '', changes: null, ...over,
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
    expect(pinnedFrom([widget({ shape: 'table', table_id: 't_9', pinned_from: 't_9' })], 't_9')?.shape).toBe('table');
    expect(pinnedFrom([widget({ pinned_from: 't_9' })], 'c_9')).toBeUndefined();
  });

  it('say what they hold while the layout is edited', () => {
    expect(widgetPreview(widget())).toBe('Not written yet');
    expect(widgetPreview(widget({ writing: true }))).toBe('Being written');
    expect(widgetPreview(widget({ writeup_id: 'w_1' }))).toBe('A summary from 3 facts');
    expect(widgetPreview(widget({ shape: 'chart', chart_id: 'c_1', fact_count: 1 }))).toBe('A chart from 1 fact');
  });
});

describe('a try', () => {
  const draft = { about: 'Every deadline ', scope: { codes: ['D'], words: ['due'] }, shape: 'table', columns: ['Deadline', 'Date'] };
  const tried = { id: 't_1', as: triedAs(draft) };
  it('is kept while the draft asks for the same thing from the same facts, drawn the same way', () => {
    expect(keptTry(tried, { ...draft, about: 'Every deadline', scope: { codes: ['D'], words: ['due'] } })).toBe('t_1');
  });
  it('is not kept once what it asks for, its facts or its columns change, or when there was none', () => {
    expect(keptTry(tried, { ...draft, about: 'Every deadline, with its date' })).toBe('');
    expect(keptTry(tried, { ...draft, scope: { codes: ['D'] } })).toBe('');
    expect(keptTry(tried, { ...draft, columns: ['Deadline', 'When'] })).toBe('');
    expect(keptTry(tried, { ...draft, shape: 'writeup', columns: [] })).toBe('');
    expect(keptTry(undefined, draft)).toBe('');
  });
});

describe('a table', () => {
  it('says how it is drawn', () => {
    expect(formText('table', ['Deadline', 'Date'])).toBe('A table: Deadline · Date');
    expect(formText('writeup', [])).toBe('A summary in a few sections');
  });
  it('copies as CSV a spreadsheet reads, quotes and commas included', () => {
    expect(tableCsv(['Item', 'Limit'], [['Liability, general', '$1,000,000 "each"']]))
      .toBe('"Item","Limit"\n"Liability, general","$1,000,000 ""each"""');
  });
  it('is written when shown, like a summary', () => {
    expect(wantsWriting(widget({ shape: 'table', columns: ['a', 'b'] }))).toBe(true);
    expect(wantsWriting(widget({ shape: 'table', table_id: 't_1' }))).toBe(false);
    expect(widgetPreview(widget({ shape: 'table', table_id: 't_1' }))).toBe('A table from 3 facts');
  });
});
