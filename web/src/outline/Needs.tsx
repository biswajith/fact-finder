// What needs the user, one card at a time: what the check asked while drafting, the open questions, the open conflicts, the items left out, and the items not placed.
import { useNavigate } from 'react-router';
import { useConflicts } from '../api/conflictQueries';
import { useFactDocuments } from '../api/factQueries';
import { Places } from '../conflicts/ConflictAsk';
import { useAnswerRows } from '../conflicts/answerRows';
import { docLabels } from '../lib/factsView';
import { AnsweredQuestions, OutlineQuestionCard } from '../chat/OutlineQuestions';
import type { OutlineAnswering } from '../chat/outlineAnswering';
import type { Conflict, OutlineItem } from '../api/types';
import { NEED_TAG, aboutText, conflictLines, conflictQuestion, itemLines, needItems, placeText, putBackText, type NeedItem } from '../lib/needsDeck';
import { isOpen } from '../lib/conflictsView';
import { conflictLink } from '../lib/outlineView';
import { needsOf, numberedTitle } from '../lib/outlinePageView';
import { InlineError } from '../ui/InlineError';
import { OTHER, QuestionCard } from '../ui/QuestionCard';
import { QuestionDeck, type DeckApi, type DeckItem } from '../ui/QuestionDeck';
import { useO } from './ctx';
import styles from './outline.module.css';

type Of<K extends NeedItem['kind']> = Extract<NeedItem, { kind: K }>;

/** Stands in for a conflict that is not loaded yet: it has no answers, so only the way into the Conflicts page shows. */
const NONE = { id: '', title: '', options: [], exclusive: [], clashes: [], sources: [], fact_ids: [], status: 'resolved' } as unknown as Conflict;

function Asked({ n, api }: { n: Of<'asked'>; api: DeckApi }) {
  return (
    <QuestionCard tag={NEED_TAG.asked} question={n.text} picked={api.picked} onPick={(o) => api.choose(o.id)}
      options={[{ id: 'next', label: 'Next', detail: 'I will ask you properly when the outline is made.' }]} />
  );
}

/** An open conflict: every place it is stated, the same rows as its card on the Conflicts page (the assistant's suggestions, or its own answers and settle it in words; not a real conflict; ask the buyer), and a way into that page. */
function ConflictCard({ n, api }: { n: Of<'conflict'>; api: DeckApi }) {
  const { o, bid } = useO();
  const navigate = useNavigate();
  const found = useConflicts(bid).data?.find((x) => x.id === n.c.id);
  const labels = docLabels(useFactDocuments(bid).data ?? []);
  // The rows need the conflict as the Conflicts list has it; until it has loaded (or when it is settled) only the way into the page is offered.
  const rows = useAnswerRows(bid, found ?? NONE, api);
  const own = found && isOpen(found) ? rows.options : [];
  const options = [...own, { id: 'open', label: 'Open in Conflicts', detail: 'See where each side is stated' }];
  return (
    <>
      {found && <Places bid={bid} c={found} labels={labels} />}
      <QuestionCard tag={NEED_TAG.conflict} question={conflictQuestion(found, n.c)} about={conflictLines(n.c, o.parts)}
        options={options} panels={rows.panels} live={rows.live} picked={api.picked}
        onPick={(opt) => { if (opt.id === 'open') navigate(conflictLink(bid, n.c.id)); else rows.onPick(opt); }} />
      {rows.error && <InlineError title="The answer was not saved" error={rows.error} />}
    </>
  );
}

/** An item the outline left out: leave it, or put it back through the change box. */
function LeftOutCard({ item, api }: { item: OutlineItem; api: DeckApi }) {
  const { openComposer, blocked } = useO();
  const off = blocked !== '';
  return (
    <QuestionCard tag={NEED_TAG.left} question={`Should ${item.label} stay out of the outline?`} about={itemLines(item)} picked={api.picked}
      options={[{ id: 'leave', label: 'Leave it out', detail: item.reason || undefined }, { id: 'back', label: 'Put it back', off }]}
      onPick={(o) => { if (o.id === 'back') openComposer(putBackText(item.label)); api.choose(o.id); }}
      onOther={off ? undefined : (text) => { openComposer(aboutText(item.label, text)); api.choose(OTHER); }} />
  );
}

/** An item no section took: place it in a section through the change box, or leave it. */
function NotPlacedCard({ item, api }: { item: OutlineItem; api: DeckApi }) {
  const { o, numbers, openComposer, blocked } = useO();
  const off = blocked !== '';
  const choose = (key: string) => {
    const p = o.parts.find((x) => x.key === key);
    if (!p) return;
    openComposer(placeText(item.label, numberedTitle(numbers[p.key] ?? 0, p.title)));
    api.choose('place');
  };
  const panel = (
    <select className={styles.placeSelect} aria-label={`Section for ${item.label}`} defaultValue="" onChange={(e) => choose(e.target.value)}>
      <option value="" disabled>Choose a section…</option>
      {o.parts.map((p) => <option key={p.key} value={p.key}>{numberedTitle(numbers[p.key] ?? 0, p.title)}</option>)}
    </select>
  );
  return (
    <QuestionCard tag={NEED_TAG.notplaced} question={`Where should ${item.label} go?`} about={itemLines(item)} picked={api.picked}
      options={[{ id: 'place', label: 'Place it in a section', off: off || o.parts.length === 0 }, { id: 'later', label: 'Leave it for now' }]}
      panels={{ place: panel }} onPick={(opt) => api.choose(opt.id)}
      onOther={off ? undefined : (text) => { openComposer(aboutText(item.label, text)); api.choose(OTHER); }} />
  );
}

/** The queue: what the assistant could not decide alone. */
export function Needs() {
  const { o, chat, run, go } = useO();
  const n = needsOf(o);
  const total = n.total + (run?.asking.length ?? 0);
  const live = o.answerable && !chat.sending && !chat.noKey;
  const answering: OutlineAnswering = { live, onOther: (text) => chat.say(text), onPick: (label, outline_choice) => chat.say(label, { outline_choice }) };
  const cards: DeckItem[] = needItems(o, run?.asking ?? []).map((x) => ({
    id: x.id, tag: NEED_TAG[x.kind],
    render: (api) => {
      switch (x.kind) {
        case 'asked': return <Asked n={x} api={api} />;
        case 'question': return <OutlineQuestionCard outlineId={o.id} q={x.q} answering={answering} picked={api.picked} onChosen={api.choose} />;
        case 'conflict': return <ConflictCard n={x} api={api} />;
        case 'left': return <LeftOutCard item={x.item} api={api} />;
        case 'notplaced': return <NotPlacedCard item={x.item} api={api} />;
      }
    },
  }));
  return (
    <div aria-label="Needs you">
      <h2 className={styles.viewTitle}>Needs you</h2>
      <p className={styles.viewSub} aria-live="polite">{total === 0 ? 'All clear. Nothing is open, left out or not placed.' : `${total} to look at. The assistant could not decide these alone.`}</p>
      <QuestionDeck items={cards} done={{ label: 'Go to the Plan', onPress: () => go({ t: 'plan' }) }} />
      <AnsweredQuestions answers={o.answers} level={2} />
    </div>
  );
}
