/** What the planned Overview is made of, and the pure moves on its layout (shared by the page and the chat). */
import { sections, overviews } from '../durham';

export type Role = 'manager' | 'writer';
export type CardKey = 'submission' | 'gates' | 'dates' | 'buyer' | 'scoring' | 'contract' | 'requirements' | 'questions' | 'buyerTold' | 'risks' | 'insuranceAll' | 'whatChanged';
export type WidgetKey = 'buyerTold' | 'risks' | 'insuranceAll' | 'whatChanged';

export interface Overview {
  role: Role; order: CardKey[]; hidden: CardKey[];
  /** The reader moved or hid a card (by hand or by asking): the assistant only suggests from here. */
  arranged: boolean;
  standard: boolean;
  suggestion: 'none' | 'shown' | 'dismissed' | 'added';
}

export const STANDARD: CardKey[] = ['submission', 'gates', 'dates', 'buyer', 'scoring', 'contract', 'requirements', 'questions'];
export const ALWAYS: CardKey[] = ['gates', 'submission', 'dates'];
export const ORDERS: Record<Role, CardKey[]> = {
  manager: ['gates', 'submission', 'dates', 'buyerTold', 'contract', 'scoring', 'requirements', 'risks', 'buyer'],
  writer: ['requirements', 'buyer', 'buyerTold', 'scoring', 'risks', 'contract', 'gates', 'submission', 'dates'],
};
export const initialOverview = (role: Role = 'manager'): Overview => ({ role, order: [...ORDERS[role]], hidden: [], arranged: false, standard: false, suggestion: 'none' });

export const WIDGETS: Record<WidgetKey, { title: string; rows: { row: string; text: string }[]; foot: string }> = {
  buyerTold: {
    title: 'What the buyer told us',
    rows: [
      { row: 'Budget', text: 'The City has a figure set aside but would not give it on the call; expect it to be tested in the demonstrations.' },
      { row: 'Priorities', text: 'A go-live before the next fiscal year, and as little customisation of Oracle as possible.' },
      { row: 'Incumbent', text: 'The buyer said it is unhappy with its current support partner but did not name it.' },
    ],
    foot: 'From the call transcript (level 2). Mock text.',
  },
  risks: {
    title: 'Risks for the writer',
    rows: [
      { row: 'Fixed price', text: 'Prices are indicative first and refined later, but the contract is fixed-price: price the unknowns.' },
      { row: 'Direct contact', text: 'Contacting City staff directly can disqualify the proposal: route everything through the named contact.' },
    ],
    foot: `From the library. ${overviews.All.counts.risk} risk facts in this bid.`,
  },
  insuranceAll: {
    title: 'Insurance levels we must hold',
    rows: [
      { row: 'General liability', text: 'At least $1,000,000 per occurrence and $2,000,000 aggregate.' },
      { row: 'Automobile', text: 'At least $1,000,000 combined single limit when vehicles are used.' },
      { row: "Workers' compensation", text: 'As North Carolina General Statute Chapter 97 requires, with employers liability limits.' },
      { row: 'Umbrella or excess', text: 'The City of Durham named as an additional insured.' },
    ],
    foot: 'Made from your chat request: 9 insurance facts read. Mock text.',
  },
  whatChanged: {
    title: 'What changed',
    rows: [
      { row: 'Addendum 1', text: 'The questions deadline moved by one week; the proposal due date did not change.' },
      { row: 'Addendum 1', text: 'Appendix A, the Model Services Contract, is now attached.' },
    ],
    foot: 'From the new addendum. Mock text.',
  },
};
export const isWidget = (k: CardKey): k is WidgetKey => k in WIDGETS;

export const NOT_FOUND: Partial<Record<CardKey, string>> = {
  scoring: 'the weight of each criterion in points or percent',
  contract: 'liquidated damages and a payment schedule',
  buyerTold: 'who signs for the buyer',
};

export const sectionOf = (k: CardKey) => sections.find((s) => s.key === k);
export const titleOf = (k: CardKey) => (isWidget(k) ? WIDGETS[k].title : sectionOf(k)?.title ?? k);

/** The cards shown now, in order. The standard view is the eight built-in cards in the usual order. */
export function visibleCards(o: Overview): CardKey[] {
  return o.standard ? STANDARD : o.order.filter((k) => !o.hidden.includes(k));
}

export type Op = 'hide-scoring' | 'dates-first' | 'add-insurance' | 'add-changed';

export function applyOp(o: Overview, op: Op): Overview {
  const n = { ...o, standard: false };
  if (op === 'hide-scoring') return { ...n, hidden: n.hidden.includes('scoring') ? n.hidden : [...n.hidden, 'scoring'], arranged: true };
  if (op === 'dates-first') return { ...n, order: ['dates', ...n.order.filter((k) => k !== 'dates')], arranged: true };
  const key: CardKey = op === 'add-insurance' ? 'insuranceAll' : 'whatChanged';
  const rest = n.order.filter((k) => k !== key);
  const at = Math.max(0, rest.indexOf('dates') + 1);
  return { ...n, order: [...rest.slice(0, at), key, ...rest.slice(at)], arranged: key === 'insuranceAll' ? true : n.arranged };
}

export function move(o: Overview, key: CardKey, dir: -1 | 1): Overview {
  const vis = o.order.filter((k) => !o.hidden.includes(k));
  const at = vis.indexOf(key);
  const other = vis[at + dir];
  if (at < 0 || !other) return o;
  const order = [...o.order];
  const a = order.indexOf(key), b = order.indexOf(other);
  [order[a], order[b]] = [order[b], order[a]];
  return { ...o, order, arranged: true };
}
