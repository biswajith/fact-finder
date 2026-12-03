import { AlertDialog, Button, DialogTrigger, Item, ProgressCircle, TabList, TabPanels, Tabs } from '@adobe/react-spectrum';
import { useStatus } from '../api/queries';
import { useDraftMatrix, useMatrix } from '../api/matrixQueries';
import type { MatrixView } from '../api/types';
import { draftCopy, headLine } from '../lib/matrixView';
import { useCurrentBid } from '../shell/useCurrentBid';
import { InlineError } from '../ui/InlineError';
import { PageHead } from '../ui/PageHead';
import page from '../ui/Page.module.css';
import { useParam } from '../ui/useParam';
import { BlocksPanel } from './BlocksPanel';
import styles from './MatrixPage.module.css';
import { OutlinePanel } from './OutlinePanel';
import { RowsPanel } from './RowsPanel';

const TABS = ['rows', 'blocks', 'outline'];

/** Ask the model for what the matrix is missing, after saying how many calls that is. */
function DraftButton({ view, bid }: { view: MatrixView; bid: string }) {
  const draft = useDraftMatrix(bid);
  const copy = draftCopy(view);
  const noKey = useStatus().data?.has_key === false;
  if (draft.isPending) {
    return <div className={styles.busy}><ProgressCircle size="S" isIndeterminate aria-label="Drafting" />Drafting: asking the model…</div>;
  }
  return (
    <DialogTrigger>
      <Button variant={copy.again ? 'secondary' : 'accent'} isDisabled={noKey}>{copy.button}</Button>
      <AlertDialog title={copy.title} variant={copy.again ? 'warning' : 'confirmation'} primaryActionLabel={copy.action}
        cancelLabel="Cancel" onPrimaryAction={() => draft.mutate(copy.again)}>
        {copy.body}
      </AlertDialog>
    </DialogTrigger>
  );
}

function Problems({ view }: { view: MatrixView }) {
  const failed = view.docs.filter((d) => d.error);
  if (!failed.length && !view.problems.length) return null;
  return (
    <div className={styles.warn} role="status">
      {failed.map((d) => <div key={d.no}>{d.label}: the model could not be asked ({d.error}).</div>)}
      {view.problems.map((p) => <div key={p}>{p}</div>)}
    </div>
  );
}

function NotDrafted({ view }: { view: MatrixView }) {
  return (
    <div className={`${page.card} ${page.empty}`}>
      {view.docs.length ? 'Not drafted yet. Drafting cuts each buyer document into its sections, reads the proposal\u2019s outline, and proposes where each requirement is answered. You confirm each place.'
        : 'No buyer document is read yet. Read the RFP first (Documents).'}
    </div>
  );
}

function Body({ view, bid }: { view: MatrixView; bid: string }) {
  const [asked, setTab] = useParam('tab');
  const tab = TABS.includes(asked) ? asked : 'rows';
  if (!view.docs.some((d) => d.status === 'read')) return <NotDrafted view={view} />;
  return (
    <div className={page.card}>
      <Tabs aria-label="Compliance matrix" selectedKey={tab} onSelectionChange={(k) => setTab(String(k))}>
        <TabList>
          <Item key="rows">Requirements</Item>
          <Item key="blocks">RFP sections</Item>
          <Item key="outline">Proposal outline</Item>
        </TabList>
        <TabPanels>
          <Item key="rows"><RowsPanel view={view} bid={bid} /></Item>
          <Item key="blocks"><BlocksPanel view={view} bid={bid} /></Item>
          <Item key="outline"><OutlinePanel view={view} /></Item>
        </TabPanels>
      </Tabs>
    </div>
  );
}

/** The buyer-facing compliance matrix: every requirement the proposal must answer, where it is answered, and the answer. */
export function MatrixPage() {
  const bid = useCurrentBid();
  const matrix = useMatrix(bid.bid_id);
  const v = matrix.data;
  const read = v?.docs.some((d) => d.status === 'read');
  return (
    <div className={page.page}>
      <PageHead title="Compliance matrix" sub={headLine(v)}>
        {v && <DraftButton view={v} bid={bid.bid_id} />}
        {read && <a className={styles.download} href={`/api/bids/${bid.bid_id}/matrix.xlsx`} download>Download for the buyer (.xlsx)</a>}
      </PageHead>
      {matrix.isError && <InlineError title="The matrix could not be loaded" error={matrix.error} />}
      {matrix.isLoading && <div className={page.center}><ProgressCircle isIndeterminate aria-label="Loading" /></div>}
      {v && <Problems view={v} />}
      {v && <Body view={v} bid={bid.bid_id} />}
    </div>
  );
}
