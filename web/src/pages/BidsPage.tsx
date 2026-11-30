import { useMemo, useState } from 'react';
import { Cell, Column, ProgressCircle, Row, SearchField, TableBody, TableHeader, TableView } from '@adobe/react-spectrum';
import { useNavigate } from 'react-router';
import { useBids } from '../api/queries';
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
                </Row>
              )}
            </TableBody>
          </TableView>
        )}
      </div>
    </div>
  );
}
