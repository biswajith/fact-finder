import { useConflicts } from '../api/conflictQueries';
import { ConflictAsk } from '../conflicts/ConflictAsk';
import type { ChatMessage, ToolStep } from '../lib/chatEvents';
import { planOf } from '../lib/planView';
import { docLabels } from '../lib/factsView';
import { useCurrentBid } from '../shell/useCurrentBid';
import styles from './Chat.module.css';
import { ChatMarkdown } from './Markdown';
import { Tools, WorkLine } from './PlanViews';
import { AskCard, type AskActions } from './AskCard';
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
        return c ? <ConflictAsk key={id} bid={bid.bid_id} c={c} labels={labels} link /> : <div key={id} className={styles.small}>Conflict {id}{conflicts.isPending ? '' : ' is not available.'}</div>;
      })}
    </>
  );
}

interface Shown { role: 'user' | 'assistant'; text: string; tools: ToolStep[]; conflictIds: string[]; planning: ChatMessage['planning']; report?: ChatMessage['report']; ask?: ChatMessage['ask']; streaming?: boolean }

/** What a reply carries under its words: the conflicts it raised, what it changed, and the question it asks with choices. */
function Under({ bid, m, asking }: { bid: string; m: Shown; asking?: AskActions }) {
  return (
    <>
      {m.conflictIds.length > 0 && <ConflictRefs ids={m.conflictIds} />}
      {m.report && <ReportBlock bid={bid} report={m.report} />}
      {m.ask && asking && <AskCard ask={m.ask} actions={asking} />}
    </>
  );
}

/** One message of the chat, or the answer that is still arriving. `waiting` marks the plan shown in the tray, which is not repeated here. `asking` says what the card under the message can do; `onMore` is given only to the latest answer while the chat is idle, and then a \"Show ...\" button sends its label. */
export function Message({ bid, m, waiting, asking, onMore }: { bid: string; m: Shown; waiting?: boolean; asking?: AskActions; onMore?: (label: string) => void }) {
  if (m.role === 'user') return <div className={`${styles.msg} ${styles.user}`}>{m.text}</div>;
  const plan = planOf(m.text, m.planning);
  const words = plan ? plan.body : m.text;
  return (
    <div className={`${styles.msg} ${styles.bot}`}>
      {!plan && <Tools tools={m.tools} />}
      {plan && !waiting && <WorkLine bid={bid} plan={plan} tools={m.tools} streaming={m.streaming} />}
      {waiting && <div className={styles.small}>Waiting for your go-ahead on the plan below.</div>}
      {words.trim() && <ChatMarkdown bid={bid} text={words} streaming={m.streaming} onMore={onMore} />}
      <Under bid={bid} m={m} asking={asking} />
    </div>
  );
}

export const shownOf = (m: ChatMessage): Shown => ({ role: m.role === 'user' ? 'user' : 'assistant', text: m.text, tools: m.tools ?? [], conflictIds: m.conflict_ids ?? [], planning: m.planning, report: m.report, ask: m.ask });
