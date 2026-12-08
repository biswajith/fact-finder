/** The scripted conversations: the reply is chosen by the bids in context and by what was typed. No model, no server. */
import { conflicts, sections } from '../durham';
import type { Op } from './overviewData';
import { namesOf, shortName } from './bids';

export type Part = string | { fact: string; label?: string } | { to: string; label: string };
export interface Cell { text: string; bid: string; fact?: string }
export type Block =
  | { kind: 'text'; parts: Part[] }
  | { kind: 'list'; items: Part[][] }
  | { kind: 'table'; head: string[]; rows: { label: string; cells: Cell[] }[] }
  | { kind: 'openDurham'; label: string };
export type Action = { kind: 'overview'; op: Op; done: string } | { kind: 'fact'; done: string };
/** What the assistant did before it answered: one summary line that opens into steps. */
export interface Work { summary: string; steps: string[] }
export type Msg =
  | { id: string; kind: 'user'; text: string }
  | { id: string; kind: 'divider'; text: string }
  | { id: string; kind: 'bot'; blocks: Block[]; work: Work }
  | { id: string; kind: 'plan'; steps: Part[][]; assumed?: string; action: Action; status: 'waiting' | 'yes' | 'no' | 'undone'; work: Work };

let n = 0;
export const uid = () => `m${++n}`;
const bot = (w: Work, ...blocks: Block[]): Msg => ({ id: uid(), kind: 'bot', blocks, work: w });

/** The work line: where it looked, how many facts, how many checks. */
function work(ctx: string[], facts: number, checks: number, steps?: string[]): Work {
  const where = ctx.length ? namesOf(ctx) : 'all your narrative proposals';
  return {
    summary: `Looked in ${where} · ${facts} facts · ${checks} check${checks === 1 ? '' : 's'} ✓`,
    steps: steps ?? [`Read the question`, `Looked in ${where}`, `Found ${facts} facts that fit`, `Checked ${checks} figure${checks === 1 ? '' : 's'} against the source ✓`],
  };
}
const text = (...parts: Part[]): Block => ({ kind: 'text', parts });

const rowOf = (section: string, pick: (r: { row: string; text: string }) => boolean) => sections.find((s) => s.key === section)?.rows.find(pick);
const submit = rowOf('submission', () => true)!;
const email = sections.find((s) => s.key === 'submission')!.rows[1];
const qdue = rowOf('dates', (r) => r.text.startsWith('Questions due'))!;
const payment = rowOf('contract', (r) => r.row === 'Pricing and payment')!;
const insurance = rowOf('contract', (r) => r.row === 'Insurance and bonds')!;
const clip = (s: string, k = 150) => (s.length > k ? `${s.slice(0, k).replace(/[,;:.\s]+\S*$/, '')}…` : s);
const openConflicts = conflicts.filter((c) => c.status === 'open').length;

export const MOCK_OPEN: Record<string, number> = { durham: openConflicts, caldera: 3, northgate: 1 };
const OTHER: Record<string, { pay: string; ins: string }> = {
  caldera: { pay: 'Net 45 days on approved invoices; 5% retained until completion.', ins: 'General liability $5,000,000; professional $2,000,000.' },
  northgate: { pay: 'Monthly valuations, paid within 30 days.', ins: 'Public liability $10,000,000; employers $5,000,000.' },
};

export const suggestionsFor = (ctx: string[], onPlanned: boolean): string[] => {
  if (ctx.length === 0) return ["What's due in the next month?", 'Which bids still have open conflicts?', 'Which bids are ready for go/no-go?'];
  if (ctx.length === 1 && ctx[0] === 'durham') {
    const own = ['When are proposals due and how do we send them?', 'Set the proposal due time to 2pm'];
    return onPlanned ? ['Hide Scoring', 'Put the key dates first', 'Add a card listing every insurance level we must hold', own[0]] : [...own, 'Which conflicts are still open?'];
  }
  if (ctx.length === 1) return ['What did the latest addendum change?', 'Which must-knows were not found?'];
  return ['Compare payment terms and insurance levels', 'Set the proposal due time to 2pm'];
};

const plan = (w: Work, steps: Part[][], action: Action, assumed?: string): Msg => ({ id: uid(), kind: 'plan', steps, action, assumed, status: 'waiting', work: w });

export function reply(input: string, ctx: string[]): Msg[] {
  const t = input.toLowerCase();
  if (ctx.length === 0) {
    if (t.includes('conflict')) {
      return [bot(
        work(ctx, 22, 3, ['Read the question', 'Counted open conflicts in 3 read bids', 'Left out Transit Hub CCTV: still being read', 'Checked 3 counts against each bid ✓']),
        text('Open conflicts, most first:'),
        { kind: 'list', items: [
          [{ to: '/bids/durham/conflicts', label: 'Durham' }, `: ${MOCK_OPEN.durham} open`],
          ['Caldera: 3 open'], ['Northgate: 1 open'],
        ] },
        text('Transit Hub CCTV is still being read, so it is left out.'),
      )];
    }
    if (t.includes('go/no-go') || t.includes('ready')) {
      return [bot(
        work(ctx, 41, 3),
        text('Two bids are ready for a go/no-go decision:'),
        { kind: 'list', items: [
          [{ to: '/bids/durham/overview', label: 'Durham' }, ': all gates read, 2 still open.'],
          ['Northgate: 2 of its must-knows were not found, so the gates are not complete yet.'],
        ] },
      )];
    }
    if (t.includes('due') || t.includes('month') || t.includes('next')) {
      return [bot(
        work(ctx, 4, 2),
        text('One bid falls due in the next month. Soonest first:'),
        { kind: 'list', items: [
          ['Northgate Library Fit-out: 20 Dec 2026, in 12 days'],
          ['Caldera Water Treatment: 12 Mar 2027'],
          ['Durham: proposals were due 10 Jun 2024, already submitted ', { fact: 'f_816716ee8a' }],
        ] },
      )];
    }
    return [bot(work(ctx, 0, 0, ['Read the question', 'Found nothing to look up']), text('Add a narrative proposal to ask about its facts, or try one of the suggested questions. This mock only knows those.'))];
  }
  if (ctx.length === 1 && ctx[0] !== 'durham') {
    const name = shortName(ctx[0]);
    if (t.includes('addendum') || t.includes('review')) {
      return [bot(
        work(ctx, 6, 2),
        text(`Addendum 2 was read for ${name}. It moved two dates:`),
        { kind: 'list', items: [
          ['Questions due: 28 Jan 2027, one week later.'],
          ['Site visit: 9 Feb 2027, three days earlier.'],
        ] },
        text('The proposal due date did not change.'),
      )];
    }
    if (t.includes('must-know') || t.includes('not found')) {
      return [bot(
        work(ctx, 9, 2),
        text(`Two must-knows were not found in what was read for ${name}:`),
        { kind: 'list', items: [['Who may bid: no eligibility rule was stated.'], ['Bid bond: no amount or form was stated.']] },
        text('Both are gates, so they matter before a go/no-go.'),
      )];
    }
    return [bot(work(ctx, 0, 0, ['Read the question', 'Found nothing to look up']), text(`${name} is a mock bid here, so there are few facts to look up. Open Durham to see the full chat.`))];
  }
  if (ctx.length === 1) {
    if (t.includes('hide') && t.includes('scoring')) {
      return [plan(work(ctx, 5, 1, ['Read the request', 'Found the Scoring card on the Overview', 'Checked that nothing is deleted ✓']), [['Hide the Scoring card on the Overview.'], ['Leave its facts where they are: nothing is deleted.']], { kind: 'overview', op: 'hide-scoring', done: 'Overview, Scoring hidden' })];
    }
    if (t.includes('key dates') && (t.includes('first') || t.includes('top'))) {
      return [plan(work(ctx, 37, 1, ['Read the request', 'Found the Key dates card', 'Checked the order of the other cards ✓']), [['Move the Key dates card to the top of the Overview.'], ['Keep every other card in its order.']], { kind: 'overview', op: 'dates-first', done: 'Overview, Key dates moved first' })];
    }
    if (t.includes('insurance') && (t.includes('card') || t.includes('add'))) {
      return [plan(
        work(ctx, 9, 9, ['Read the request', 'Looked up insurance facts in Durham', 'Found 9 insurance facts', 'Drafted a card and checked 9 figures ✓']),
        [['Look up the insurance facts (9 found).', { fact: 'f_70f601ebcf' }], ['Write a card listing each level, and check every figure against its fact.'], ['Add the card "Insurance levels we must hold" after Key dates.']],
        { kind: 'overview', op: 'add-insurance', done: 'Overview, card "Insurance levels we must hold" added' },
        'every insurance type counts, including umbrella and workers’ compensation',
      )];
    }
    if (t.includes('set ') || t.includes('change') || t.includes('due time') || t.includes('2pm')) {
      return [plan(
        work(ctx, 3, 1, ['Read the request', 'Looked up the proposal due time', 'Found the fact and 2 pages that repeat it', 'Checked the time against the RFP ✓']),
        [['Look up the proposal due time.', { fact: 'f_816716ee8a' }], ['Set the time on that fact to 2:00 pm ET.'], ['Rewrite the Submission and Key dates summaries.']],
        { kind: 'fact', done: 'Proposals due time 2:00 pm ET' },
        'you mean Eastern time, as the RFP says',
      )];
    }
    if (t.includes('conflict')) {
      const open = conflicts.filter((c) => c.status === 'open').slice(0, 3);
      return [bot(
        work(ctx, open.length * 2, 3),
        text(`${MOCK_OPEN.durham} conflicts are open. The first three:`),
        { kind: 'list', items: open.map((c) => [clip(c.title, 110), ' ', { fact: c.fact_ids[0] }] as Part[]) },
        { kind: 'list', items: [[{ to: '/bids/durham/conflicts', label: 'Open the Conflicts page' }]] },
      )];
    }
    if (t.includes('due') || t.includes('send') || t.includes('submit') || t.includes('email') || t.includes('when') || t.includes('question')) {
      return [bot(
        work(ctx, 14, 2),
        text(submit.text.replace(/\.$/, ''), ' ', { fact: submit.fact_ids[0] }, '.'),
        text(clip(email.text, 170), ' ', { fact: email.fact_ids[0] }),
        text(clip(qdue.text, 90), ': 24 May 2024. ', { fact: qdue.fact_ids[0] }),
      )];
    }
    const card = t.match(/what matters most on the (.+) card/);
    if (card) {
      const s = sections.find((x) => x.title.toLowerCase() === card[1]);
      if (s?.rows.length) {
        const top = s.rows.slice(0, 2);
        return [bot(
          work(ctx, s.fact_count, top.length, ['Read the question', `Read the ${s.title} card and its ${s.fact_count} facts`, 'Picked what a bid manager acts on first', `Checked ${top.length} figures against the source ✓`]),
          text(`Two things on ${s.title} to act on first:`),
          { kind: 'list', items: top.map((r) => [`${r.row}: ${clip(r.text, 140)} `, ...(r.fact_ids?.[0] ? [{ fact: r.fact_ids[0] }] : [])] as Part[]) },
        )];
      }
      return [bot(work(ctx, 6, 1), text(`This card was made by the assistant for Durham. Its main point: the buyer wants go-live before the next fiscal year with as little customisation of Oracle as possible.`))];
    }
    return [bot(work(ctx, 0, 0, ['Read the question', 'Found nothing to look up']), text('In this mock I only answer the suggested questions. Try one of them.'))];
  }
  if (t.includes('set ') || t.includes('change') || t.includes('hide') || t.includes('update') || t.includes('edit')) {
    return [bot(work(ctx, 0, 0, ['Read the request', 'Saw more than one bid in the chat', 'Changes need exactly one bid']), text('I can’t change facts while comparing bids. Open Durham to change this.'), { kind: 'openDurham', label: 'Open Durham' })];
  }
  return [bot(
    work(ctx, 6 * ctx.length, 4),
    text('Each cell names the bid it comes from:'),
    {
      kind: 'table', head: ['', ...ctx.map(shortName)],
      rows: [
        { label: 'Payment terms', cells: ctx.map((b) => b === 'durham' ? { text: clip(payment.text, 120), bid: 'Durham', fact: payment.fact_ids[0] } : { text: OTHER[b]?.pay ?? 'Net 30 days on approved invoices.', bid: shortName(b) }) },
        { label: 'Insurance levels', cells: ctx.map((b) => b === 'durham' ? { text: clip(insurance.text, 120), bid: 'Durham', fact: insurance.fact_ids[0] } : { text: OTHER[b]?.ins ?? 'Public liability $5,000,000.', bid: shortName(b) }) },
      ],
    },
  )];
}
