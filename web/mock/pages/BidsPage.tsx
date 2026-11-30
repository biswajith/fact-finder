import { useMemo, useState } from 'react';
import { Button, Cell, Column, Row, SearchField, TableBody, TableHeader, TableView } from '@adobe/react-spectrum';
import Add from '@spectrum-icons/workflow/Add';
import { bids } from '../durham';
import { Chip } from '../ui/Chip';
import { PageHead } from '../ui/PageHead';
import page from '../ui/Page.module.css';
import { useRoute } from '../router';
import { useIntake } from '../store';
import styles from './BidsPage.module.css';

const day = (iso: string) => new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });

export function BidsPage() {
  const { go } = useRoute();
  const { reset } = useIntake();
  const [q, setQ] = useState('');
  const rows = useMemo(() => bids.filter((b) => `${b.name} ${b.customer}`.toLowerCase().includes(q.toLowerCase())), [q]);
  return (
    <div className={page.page}>
      <PageHead title="Bids" sub="Every bid your team is reading, from its documents to its fact list.">
        <Button variant="accent" onPress={() => { reset(); go('/bids/transit-hub-cctv/intake'); }}><Add /><span>New bid</span></Button>
      </PageHead>
      <div className={page.card}>
        <div className={styles.tools}>
          <SearchField label="Search" value={q} onChange={setQ} width="size-3600" placeholder="Bid or customer" />
        </div>
        <TableView
          aria-label="Bids"
          density="spacious"
          height={Math.min(560, 41 + rows.length * 49)}
          onAction={(k) => go(`/bids/${String(k)}`)}
          renderEmptyState={() => <div className={page.empty}>No bids match.</div>}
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
                <Cell>{b.customer || <span className={page.muted}>Not set</span>}</Cell>
                <Cell>{b.due ?? <span className={page.muted}>Not set</span>}</Cell>
                <Cell>{b.documents}</Cell>
                <Cell>{b.facts || ''}</Cell>
                <Cell>{b.facts ? <Chip tone="ok">Read</Chip> : <Chip tone="warn">Documents</Chip>}</Cell>
                <Cell>{day(b.modified)}</Cell>
              </Row>
            )}
          </TableBody>
        </TableView>
      </div>
    </div>
  );
}
