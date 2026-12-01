import { useMemo, useState } from 'react';
import { ActionButton, AlertDialog, Cell, Column, DialogContainer, ProgressCircle, Row, SearchField, TableBody, TableHeader, TableView } from '@adobe/react-spectrum';
import Delete from '@spectrum-icons/workflow/Delete';
import { useNavigate } from 'react-router';
import type { BidSummary } from '../api/types';
import { useBids, useDeleteBid } from '../api/queries';
import { bidStatus, dayLabel, filterBids } from '../lib/bidsView';
import { Chip } from '../ui/Chip';
import { InlineError } from '../ui/InlineError';
import { PageHead } from '../ui/PageHead';
import page from '../ui/Page.module.css';
import styles from './BidsPage.module.css';
import { NewBidDialog } from './NewBidDialog';

const NOT_SET = <span className={page.muted}>Not set</span>;

export function BidsPage() {
  const navigate = useNavigate();
  const bids = useBids();
  const [q, setQ] = useState('');
  const [deleting, setDeleting] = useState<BidSummary | null>(null);
  const remove = useDeleteBid();
  const rows = useMemo(() => filterBids(bids.data ?? [], q), [bids.data, q]);
  return (
    <div className={page.page}>
      <PageHead title="Bids" sub="Every bid your team is reading, from its documents to its fact list.">
        <NewBidDialog />
      </PageHead>
      <div className={page.card}>
        <div className={styles.tools}>
          <SearchField label="Search" value={q} onChange={setQ} width="size-3600" placeholder="Bid or customer" />
        </div>
        {remove.isError && <InlineError title="The bid could not be deleted" error={remove.error} />}
        {bids.isError && <InlineError title="The bids could not be loaded" error={bids.error} />}
        {bids.isPending && <div className={page.center}><ProgressCircle isIndeterminate aria-label="Loading the bids" /></div>}
        {bids.data && (
          <TableView
            aria-label="Bids"
            density="spacious"
            height={Math.min(560, 41 + Math.max(rows.length, 1) * 49)}
            onAction={(k) => navigate(`/bids/${String(k)}`)}
            renderEmptyState={() => <div className={page.empty}>{bids.data.length ? 'No bids match.' : 'No bids yet. Make the first one with New bid.'}</div>}
          >
            <TableHeader>
              <Column key="name" width="2fr">Bid</Column>
              <Column key="customer">Customer</Column>
              <Column key="due" width={120}>Due</Column>
              <Column key="docs" align="end" width={110}>Documents</Column>
              <Column key="facts" align="end" width={90}>Facts</Column>
              <Column key="status" width={130}>Status</Column>
              <Column key="modified" width={130}>Changed</Column>
              <Column key="actions" width={64} hideHeader>Actions</Column>
            </TableHeader>
            <TableBody items={rows}>
              {(b) => (
                <Row key={b.bid_id}>
                  <Cell><strong>{b.name}</strong></Cell>
                  <Cell>{b.customer || NOT_SET}</Cell>
                  <Cell>{b.due ?? NOT_SET}</Cell>
                  <Cell>{b.documents}</Cell>
                  <Cell>{b.facts || ''}</Cell>
                  <Cell>{bidStatus(b) === 'read' ? <Chip tone="ok">Read</Chip> : <Chip tone="warn">Documents</Chip>}</Cell>
                  <Cell>{dayLabel(b.modified)}</Cell>
                  <Cell>
                    <ActionButton isQuiet aria-label={`Delete ${b.name}`} onPress={() => setDeleting(b)}><Delete /></ActionButton>
                  </Cell>
                </Row>
              )}
            </TableBody>
          </TableView>
        )}
      </div>
      <DialogContainer onDismiss={() => setDeleting(null)}>
        {deleting && (
          <AlertDialog
            title="Delete this bid?" variant="destructive" primaryActionLabel="Delete" cancelLabel="Keep"
            onPrimaryAction={() => remove.mutate(deleting.bid_id)}
          >
            {deleting.name}, its {deleting.documents === 1 ? 'document' : `${deleting.documents} documents`}, facts, changes and chat will be deleted. This cannot be undone.
          </AlertDialog>
        )}
      </DialogContainer>
    </div>
  );
}
