import { useConflicts } from '../api/conflictQueries';
import { ConflictCard } from '../conflicts/ConflictCard';
import type { ChatMessage, ToolStep } from '../lib/chatEvents';
import { planOf } from '../lib/planView';
import { docLabels } from '../lib/factsView';
import { useCurrentBid } from '../shell/useCurrentBid';
import styles from './Chat.module.css';
import { ChatMarkdown } from './Markdown';
import { Tools, WorkLine } from './PlanViews';
import { ReportBlock } from './ReportBlock';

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

interface Shown { role: 'user' | 'assistant'; text: string; tools: ToolStep[]; conflictIds: string[]; planning: ChatMessage['planning']; report?: ChatMessage['report']; streaming?: boolean }

/** One message of the chat, or the answer that is still arriving. `waiting` marks the plan shown in the tray, which is not repeated here. */
export function Message({ bid, m, waiting }: { bid: string; m: Shown; waiting?: boolean }) {
  if (m.role === 'user') return <div className={`${styles.msg} ${styles.user}`}>{m.text}</div>;
  const plan = planOf(m.text, m.planning);
  const words = plan ? plan.body : m.text;
  return (
    <div className={`${styles.msg} ${styles.bot}`}>
      {!plan && <Tools tools={m.tools} />}
      {plan && !waiting && <WorkLine bid={bid} plan={plan} tools={m.tools} streaming={m.streaming} />}
      {waiting && <div className={styles.small}>Waiting for your go-ahead on the plan below.</div>}
      {words.trim() && <ChatMarkdown bid={bid} text={words} streaming={m.streaming} />}
      {m.conflictIds.length > 0 && <ConflictRefs ids={m.conflictIds} />}
      {m.report && <ReportBlock bid={bid} report={m.report} />}
    </div>
  );
}

export const shownOf = (m: ChatMessage): Shown => ({ role: m.role, text: m.text, tools: m.tools ?? [], conflictIds: m.conflict_ids ?? [], planning: m.planning, report: m.report });
