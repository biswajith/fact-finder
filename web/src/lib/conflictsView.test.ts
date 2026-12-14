import { describe, expect, it } from 'vitest';
import type { Conflict } from '../api/types';
import { answerIndexes, answerOf, askIndex, askedOpen, namedByPlace, rowMeta, answerState, askedTag, cardsActive, cardsText, clashBetween, continueMessage, filterConflicts, isOpen, keepPolling, leadOf, needsAnswer, needsAnswerBuyerLine, openCount, originCounts, originLabel, pickShown, readGroups, readPlaces, runActive, runProblem, runText, sameWords, talkChoice, talkMessage, togglePick, wouldClash } from './conflictsView';
import { answeredBy, approverLine, chipLabel } from './conflictsView';

const c = (origin: string, status: string): Conflict => ({ id: `${origin}${status}`, origin, status, kind: '', title: '', fact_ids: [], options: [] }) as unknown as Conflict;
const list = [c('check', 'open'), c('check', 'resolved'), c('key', 'open'), c('ladder', 'resolved')];

describe('filterConflicts', () => {
  it('filters by origin and by status', () => {
    expect(filterConflicts(list, { origin: 'all', status: 'open' }).map((x) => x.origin)).toEqual(['check', 'key']);
    expect(filterConflicts(list, { origin: 'check', status: 'all' })).toHaveLength(2);
    expect(filterConflicts(list, { origin: 'ladder', status: 'open' })).toHaveLength(0);
    expect(filterConflicts(list, { origin: 'all', status: 'resolved' })).toHaveLength(2);
  });

  it('puts a plan that breaks a rule first and keeps the rest in the server\'s order', () => {
    const breach = { ...c('ladder', 'open'), id: 'b', reason: 'breaks a rule' } as Conflict;
    const got = filterConflicts([c('xref', 'open'), c('check', 'open'), breach, c('key', 'open')], { origin: 'all', status: 'open' });
    expect(got.map((x) => x.origin)).toEqual(['ladder', 'xref', 'check', 'key']);
  });

  it('counts the open ones and the open ones of each origin', () => {
    expect(openCount(list)).toBe(2);
    expect(originCounts(list, 'open')).toEqual({ check: 1, key: 1 });
    expect(isOpen({ status: 'needs_review' })).toBe(true);
  });
});

describe('words', () => {
  it('names an origin, and an unknown one by its own name', () => {
    expect(originLabel('key')).toBe('Value');
    expect(originLabel('team')).toBe('Team correction');
    expect(originLabel('other')).toBe('other');
  });

  it('says how a conflict was settled in plain words', () => {
    const place = { label: 'Page 17: 3.2 Forms', text: 'The form is A.', question: false, citation: { id: 'p17.1' } };
    const ours = { label: 'Keep ours', text: '2027-03-15', question: false, citation: null };
    const opts = [place, ours];
    const r = (x: object) => ({ resolution: { at: '', ...x }, options: opts }) as unknown as Pick<Conflict, 'resolution' | 'options'>;
    expect(answerOf(r({ option: 1, label: 'Keep ours', text: '' }))).toBe('Settled: Keep ours');
    expect(answerOf(r({ option: 0, label: 'Page 17: 3.2 Forms', text: 'The form is A.' }))).toBe('Settled: we go with Page 17: 3.2 Forms');
    expect(answerOf(r({ option: null, label: '', text: 'The annex form applies' }))).toBe('Settled: The annex form applies');
    expect(answerOf(r({ option: null, label: 'Not a real conflict', text: 'Both name one form', dismissed: true }))).toBe('Not a real conflict: Both name one form');
    expect(answerOf(r({ option: null, label: 'Not a real conflict', text: '', dismissed: true }))).toBe('Not a real conflict');
    expect(answerOf({ resolution: null, options: [] })).toBe('Settled: your choice');
  });

  it('offers only the answers that mean something: not one named by its place, not "Ask the buyer"', () => {
    const o = (label: string, text: string, question = false, cited = true) => ({ label, text, question, citation: cited && text ? { id: 'x' } : null });
    const c = { options: [o('Page 4: 2.1 Forms', 'The form is A.'), o('Keep ours', '2027-03-15', false, false), o('Use the document', 'x', false, false), o('Ask the buyer', '', true)] };
    expect(answerIndexes(c as unknown as Conflict)).toEqual([1, 2]);
    expect(askIndex(c as unknown as Conflict)).toBe(3);
    expect(askIndex({ options: [] } as unknown as Conflict)).toBe(-1);
    expect(namedByPlace(c.options[0] as unknown as Conflict['options'][number])).toBe(true);
    expect(namedByPlace(c.options[1] as unknown as Conflict['options'][number])).toBe(false);
  });

  it('counts the buyer questions (asked and open) and marks them in the list', () => {
    const asked = { asked: { label: 'Ask the buyer', text: 'q', at: '' }, status: 'open', origin: 'check' };
    expect(askedOpen([asked, { ...asked, status: 'resolved' }, { ...asked, asked: null }] as unknown as Conflict[])).toBe(1);
    expect(rowMeta(asked as unknown as Conflict)).toBe('Check · open · asked the buyer');
    expect(rowMeta({ ...asked, status: 'resolved' } as unknown as Conflict)).toBe('Check · resolved');
  });

  it("leads with what was found, else with what this kind of conflict is", () => {
    expect(leadOf({ description: 'Two dates.', meaning: 'Facts differ.' })).toBe('Two dates.');
    expect(leadOf({ description: '', meaning: 'Facts differ.' })).toBe('Facts differ.');
  });
});

describe('the ask card', () => {
  const ask = {
    options: [{ label: 'Keep A' }, { label: 'Use B' }, { label: 'Use C' }, { label: 'Ask the buyer' }],
    exclusive: [3],
    clashes: [{ a: 0, b: 1, why: 'keep', reason: 'one keeps' }, { a: 0, b: 3, why: 'ask', reason: 'asks' }, { a: 1, b: 3, why: 'ask', reason: 'asks' }, { a: 2, b: 3, why: 'ask', reason: 'asks' }, { a: 1, b: 2, why: 'same', reason: 'same fact' }],
    status: 'open',
  } as unknown as Conflict;

  it('lets several be picked, and Ask the buyer stand alone', () => {
    expect(togglePick(ask, [1], 2)).toEqual([1, 2]);
    expect(togglePick(ask, [1, 2], 3)).toEqual([3]);
    expect(togglePick(ask, [3], 1)).toEqual([1]);
    expect(togglePick(ask, [1, 2], 1)).toEqual([2]);
  });

  it('says what a toggle would clash with before it is picked', () => {
    expect(wouldClash(ask, [1], 0)).toBe('Keep A and Use B: one keeps');
    expect(wouldClash(ask, [0], 2)).toBe('');
    expect(wouldClash(ask, [1], 3)).toBe('');
    expect(clashBetween(ask, 1, 0)?.why).toBe('keep');
  });

  it('enables Answer for picks or words, and not for a clash', () => {
    expect(answerState(ask, [], '  ').canAnswer).toBe(false);
    expect(answerState(ask, [], 'own words').canAnswer).toBe(true);
    expect(answerState(ask, [2], '').canAnswer).toBe(true);
    const s = answerState(ask, [0, 1], 'words');
    expect(s).toEqual({ canAnswer: false, talkItThrough: true, clash: 'Keep A and Use B: one keeps' });
    expect(answerState(ask, [1, 2], '').clash).toBe('Use B and Use C: same fact');
  });

  it('writes the message to the chat for picks that clash, with the reasons and any own words', () => {
    const c = { ...ask, id: 'd:1', title: 'Two dates' } as unknown as Conflict;
    expect(talkMessage(c, [0, 1], '')).toBe('I picked "Keep A" and "Use B" on "Two dates"; they clash: one keeps What should I do?');
    expect(talkMessage(c, [0, 1, 2], ' later ')).toBe('I picked "Keep A", "Use B" and "Use C" on "Two dates"; they clash: one keeps same fact My own words: "later". What should I do?');
    expect(talkChoice(c, [0, 1], '  ')).toEqual({ conflict_id: 'd:1', options: [0, 1], text: null });
    expect(talkChoice(c, [0, 1], ' later ')).toEqual({ conflict_id: 'd:1', options: [0, 1], text: 'later' });
  });

  it('tags an asked conflict only while it is open', () => {
    expect(askedTag({ asked: { option: null, label: 'Ask the buyer', text: '', at: '' }, status: 'open' })).toBe('Asked the buyer');
    expect(askedTag({ asked: { option: null, label: 'x', text: '', at: '' }, status: 'resolved' })).toBe('');
    expect(askedTag({ asked: null, status: 'open' })).toBe('');
  });
});

type Run = NonNullable<Conflict['run']>;
const run = (over: Partial<Run> = {}): Run => ({
  run_id: 'run_1', conflict_id: 'k:1', status: 'running', steps: [], entries: [], closing: '', reason: '', error: '', cost: 0, queued_at: '', started_at: '', finished_at: '', ...over,
});
const withCards = (cards: Conflict['cards']): Pick<Conflict, 'cards'> => ({ cards });

describe('the run behind an answer', () => {
  it('shows the steps while it is queued or going, and the page keeps asking until it ends', () => {
    expect(runText(run({ status: 'queued' }))).toEqual({ tone: 'working', headline: 'Waiting to apply your answer…', lines: [] });
    expect(runText(run({ steps: ['Looked up due dates', 'Changed fact f_d2'] }))).toEqual({ tone: 'working', headline: 'Applying your answer…', lines: ['Looked up due dates', 'Changed fact f_d2'] });
    expect([runActive(run()), runActive(run({ status: 'queued' })), runActive(run({ status: 'applied' })), runActive(null)]).toEqual([true, true, false, false]);
    expect(keepPolling([{ run: run(), cards: [] }, { run: null, cards: [] }])).toBe(true);
    expect(keepPolling([{ run: run({ status: 'applied' }), cards: [] }, { run: null, cards: [] }])).toBe(false);
    expect(keepPolling(undefined)).toBe(false);
  });

  it('says what an applied run wrote, in words, and that nothing else changed when it wrote nothing', () => {
    const entries = [{ id: 'c_1', line: 'Edited fact [f_d2]: Bids due March 3' }];
    expect(runText(run({ status: 'applied', entries }))).toEqual({ tone: 'done', headline: 'Applied.', lines: ['Edited fact [f_d2]: Bids due March 3'] });
    expect(runText(run({ status: 'applied' }))?.lines).toEqual(['No other fact needed changing.']);
  });

  it('gives the reason of a run that was not applied or failed, and offers the way out for those only', () => {
    expect(runText(run({ status: 'not_applied', reason: 'the words do not say which date' }))).toEqual({ tone: 'problem', headline: 'Not applied: the words do not say which date', lines: [] });
    expect(runText(run({ status: 'failed', error: 'the server stopped' }))?.headline).toBe('The run failed: the server stopped');
    expect([runProblem(run({ status: 'not_applied' })), runProblem(run({ status: 'failed' })), runProblem(run({ status: 'applied' })), runProblem(run()), runProblem(null)]).toEqual([true, true, false, false, false]);
  });

  it('shows nothing for a cancelled run or an answer with no run', () => {
    expect(runText(run({ status: 'cancelled' }))).toBeNull();
    expect(runText(null)).toBeNull();
  });

  it('writes the message that carries on in the chat, with the reason, never choosing for the customer', () => {
    const c = { id: 'k:1', title: 'Two dates' };
    const said = continueMessage({ ...c, run: run({ status: 'not_applied', reason: 'no date named' }) });
    expect(said).toContain('"Two dates" [k:1]');
    expect(said).toContain('it was not applied (no date named)');
    expect(said).toContain('ask me before you change anything');
    expect(continueMessage({ ...c, run: run({ status: 'failed', error: 'down' }) })).toContain('the run failed (down)');
  });
});

describe('the cards an answer makes stale', () => {
  const card = (id: string, title: string, state: Conflict['cards'][number]['state']) => ({ id, title, state });

  it('says which are being rewritten, then which were', () => {
    expect(cardsText(withCards([]))).toBe('');
    expect(cardsText(withCards([card('buyer', 'Buyer information', 'running'), card('dates', 'Key dates', 'queued')]))).toBe('Rewriting 2 cards on the Overview: Buyer information, Key dates');
    expect(cardsText(withCards([card('buyer', 'Buyer information', 'done')]))).toBe('Rewrote 1 card on the Overview: Buyer information');
    expect(cardsText(withCards([card('buyer', 'Buyer information', 'done'), card('dates', 'Key dates', 'failed')]))).toBe('Rewrote 2 cards on the Overview: Buyer information, Key dates (Key dates could not be written)');
    expect(cardsActive(withCards([card('buyer', 'B', 'queued')]))).toBe(true);
    expect(keepPolling([{ run: null, cards: [card('buyer', 'B', 'running')] }])).toBe(true);
    expect(keepPolling([{ run: null, cards: [card('buyer', 'B', 'done')] }])).toBe(false);
  });
});

describe('the Overview strip', () => {
  it('lists every open conflict, an asked one too, and no resolved one', () => {
    const asked = { ...c('raised', 'open'), id: 'asked', asked: { option: null, label: 'Ask the buyer', text: '', at: '' } } as unknown as Conflict;
    const got = needsAnswer([c('check', 'resolved'), asked, c('key', 'open')]);
    expect(got.map((x) => x.id)).toEqual(['asked', 'keyopen']);
    expect(askedTag(got[0])).toBe('Asked the buyer');
    expect(needsAnswer([c('check', 'resolved')])).toEqual([]);
  });
  it('says how many are asked of the buyer, and nothing when none is', () => {
    const asked = (id: string) => ({ ...c(id, 'open'), asked: { option: null, label: 'Ask the buyer', text: '', at: '' } }) as unknown as Conflict;
    expect(needsAnswerBuyerLine([c('a', 'open')])).toBe('');
    expect(needsAnswerBuyerLine([asked('a'), c('b', 'open')])).toBe('1 of them is asked of the buyer.');
    expect(needsAnswerBuyerLine([asked('a'), asked('b')])).toBe('2 of them are asked of the buyer.');
  });
});

describe('sameWords', () => {
  it('ignores case, spaces and trailing punctuation', () => {
    expect(sameWords('The fee is  £5.', 'the fee is £5')).toBe(true);
  });
  it('tells different words apart', () => {
    expect(sameWords('The fee is £5', 'The fee is £6')).toBe(false);
    expect(sameWords('Due 5.5 days', 'Due 55 days')).toBe(false);
  });
});

describe('pickShown', () => {
  const rows = ['a', 'b', 'c'].map((id) => ({ id }) as unknown as Conflict);
  it('shows the one named', () => expect(pickShown(rows, 'b', 0)?.id).toBe('b'));
  it('shows the first when nothing was shown before', () => expect(pickShown(rows, '', 0)?.id).toBe('a'));
  it('shows the row that took the place of one that left', () => expect(pickShown(rows, 'gone', 1)?.id).toBe('b'));
  it('clamps to the last row', () => expect(pickShown(rows, 'gone', 5)?.id).toBe('c'));
  it('shows nothing when there are no rows', () => expect(pickShown([], 'a', 0)).toBeUndefined());
});

describe('readPlaces', () => {
  const src = (fact_id: string, text: string) => ({ fact_id, doc_no: 1, doc_label: 'RFP', page: '2', section: 'A', text, said: '' });
  it('leaves out the source that restates the title, and a fact named twice', () => {
    const c = { title: 'One page says X, another says Y', sources: [src('q', 'One page says X, another says Y.'), src('a', 'X'), src('b', 'Y'), src('a', 'X')] };
    expect(readPlaces(c).map((s) => s.fact_id)).toEqual(['a', 'b']);
  });
});

describe('readGroups', () => {
  const place = (unit_id: string, section = 'S', page = '1') => ({ doc_label: 'RFP', section, page, text: `words of ${unit_id}`, unit_id });
  it('gives one group for each side with the line of each place, a place stated twice once, and no group for a side with no place', () => {
    const c = { sides: [{ text: 'Due 1 June', places: [place('p1.4', '2.1 Schedule', '3'), place('p1.4', '2.1 Schedule', '3'), place('p2.3', '', '9')] },
      { text: 'Due 15 June', places: [place('p5.2', '7.2 Dates', '12')] }, { text: 'Nowhere', places: [] }] } as unknown as Conflict;
    expect(readGroups(c)).toEqual([
      { text: 'Due 1 June', places: [{ line: 'RFP · 2.1 Schedule · page 3', text: 'words of p1.4', unit_id: 'p1.4' }, { line: 'RFP · page 9', text: 'words of p2.3', unit_id: 'p2.3' }] },
      { text: 'Due 15 June', places: [{ line: 'RFP · 7.2 Dates · page 12', text: 'words of p5.2', unit_id: 'p5.2' }] },
    ]);
  });
  it('is empty for a conflict without sides', () => {
    expect(readGroups({ sides: [] } as unknown as Conflict)).toEqual([]);
  });
});

describe('a company-rule conflict', () => {
  const rule = { id: 'r1', name: 'Price validity', words: 'Prices are valid for 90 days.', approver: 'VP of Sales', no_exceptions: false };
  const policy = { ...c('policy', 'open'), rule } as unknown as Conflict;
  it('is a filter origin named "Company rule", and its chip adds the rule\'s name', () => {
    expect(originLabel('policy')).toBe('Company rule');
    expect(chipLabel(policy)).toBe('Company rule · Price validity');
    expect(chipLabel(c('key', 'open'))).toBe('Value');
    expect(rowMeta(policy)).toBe('Company rule · open');
  });
  it('says who approves, or that the rule has no exceptions', () => {
    expect(approverLine(rule)).toBe('VP of Sales approves an exception to this rule');
    expect(approverLine({ ...rule, approver: '', no_exceptions: true })).toBe('This rule has no exceptions');
  });
  it('adds the role and the day to the record of an answer, only for a rule or a role', () => {
    const done = (extra: object, r: object = rule) => ({ resolution: { at: '2026-12-13T09:00:00Z', ...extra }, rule: r }) as unknown as Conflict;
    expect(answeredBy(done({ acting_as: 'VP of Sales' }))).toBe('acting as VP of Sales · 13 Dec 2026');
    expect(answeredBy(done({}))).toBe('13 Dec 2026');
    expect(answeredBy(done({}, null as unknown as object))).toBe('');
    expect(answeredBy({ resolution: null } as unknown as Conflict)).toBe('');
  });
});
