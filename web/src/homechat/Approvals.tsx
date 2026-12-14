import { useApprovals } from '../api/companyQueries';
import { useFactDocuments } from '../api/factQueries';
import type { Approval } from '../api/types';
import { ConflictAsk } from '../conflicts/ConflictAsk';
import { approvalsLine } from '../lib/approvalsView';
import { docLabels } from '../lib/factsView';
import { useActingAs } from '../shell/useActingAs';
import { InlineError } from '../ui/InlineError';
import styles from './HomeChat.module.css';

function ApprovalCard({ a }: { a: Approval }) {
  const labels = docLabels(useFactDocuments(a.bid_id).data ?? []);
  return (
    <li className={styles.approval}>
      <div className={styles.approvalBid}>{a.bid_name}</div>
      <ConflictAsk bid={a.bid_id} c={a.conflict} labels={labels} link />
    </li>
  );
}

/** Written by the app, not the model: the exceptions the role in "Acting as" has to approve, across every bid, each as the card of the
 *  Conflicts page. Answering is a click on the card. */
export function Approvals() {
  const [role] = useActingAs();
  const found = useApprovals(role);
  const list = found.data ?? [];
  return (
    <section className={styles.approvals} aria-label="From the app">
      <div className={styles.from}>From the app</div>
      {found.isError ? <InlineError title="The exceptions could not be loaded" error={found.error} />
        : <p className={styles.approvalsLine}>{role !== null && found.isPending ? 'Looking for the exceptions waiting for the ' + role + '.' : approvalsLine(role, list)}</p>}
      {list.length > 0 && <ul className={styles.approvalList}>{list.map((a) => <ApprovalCard key={`${a.bid_id}/${a.conflict.id}`} a={a} />)}</ul>}
    </section>
  );
}
