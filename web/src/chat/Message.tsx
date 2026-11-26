import { useConflicts } from '../api/conflictQueries';
import { ConflictCard } from '../conflicts/ConflictCard';
import type { ChatMessage, ToolStep } from '../lib/chatEvents';
import { planOf } from '../lib/planView';
import { docLabels } from '../lib/factsView';
import { useCurrentBid } from '../shell/useCurrentBid';
import styles from './Chat.module.css';
import { ChatMarkdown } from './Markdown';
import { PlanCard } from './PlanCard';

export function Tools({ tools }: { tools: ToolStep[] }) {
  if (tools.length === 0) return null;
  return (
    <ul className={styles.tools}>
      {tools.map((t, i) => <li key={i} className={t.ok ? undefined : styles.toolBad}>{t.ok ? '✓' : '✕'} {t.label}{t.ok ? '' : ' (failed)'}</li>)}
    </ul>
  );
}

/** The conflicts the assistant raised or showed, as the same cards the Conflicts page has, each with a link into it. */
export function ConflictRefs({ ids }: { ids: string[] }) {
  const bid = useCurrentBid();
  const conflicts = useConflicts(bid.bid_id);
  const labels = docLabels(bid.documents);
  return (
    <>
      {ids.map((id) => {
        const c = conflicts.data?.find((x) => x.id === id);
        return c ? <ConflictCard key={id} bid={bid.bid_id} c={c} labels={labels} link /> : <div key={id} className={styles.small}>Conflict {id}{conflicts.isPending ? '' : ' is not available.'}</div>;
      })}
    </>
  );
}

interface Shown { role: 'user' | 'assistant'; text: string; tools: ToolStep[]; conflictIds: string[]; planning: ChatMessage['planning']; streaming?: boolean }

/** One message of the chat, or the answer that is still arriving. */
export function Message({ bid, m }: { bid: string; m: Shown }) {
  if (m.role === 'user') return <div className={`${styles.msg} ${styles.user}`}>{m.text}</div>;
  const plan = planOf(m.text, m.planning);
  const words = plan ? plan.body : m.text;
  return (
    <div className={`${styles.msg} ${styles.bot}`}>
      <Tools tools={m.tools} />
      {plan && <PlanCard bid={bid} plan={plan} />}
      {words.trim() && <ChatMarkdown bid={bid} text={words} streaming={m.streaming} />}
      {m.conflictIds.length > 0 && <ConflictRefs ids={m.conflictIds} />}
    </div>
  );
}

export const shownOf = (m: ChatMessage): Shown => ({ role: m.role, text: m.text, tools: m.tools ?? [], conflictIds: m.conflict_ids ?? [], planning: m.planning });
