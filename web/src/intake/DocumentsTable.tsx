import { ActionMenu, Badge, Cell, Column, Flex, Item, ProgressCircle, Row, StatusLight, TableBody, TableHeader, TableView } from '@adobe/react-spectrum';
import MagicWand from '@spectrum-icons/workflow/MagicWand';
import type { Bid, BidDocument } from '../api/types';
import {
  FORMAT_LABEL, formatOf, gapsOf, isInternal, phaseOf, playbookOf, suggestedByModel, typeLabel, type Upload,
} from '../lib/intakeView';
import { FileBadge } from './FileBadge';
import styles from './DocumentsStep.module.css';

export type TableItem = { id: string; kind: 'doc'; doc: BidDocument } | { id: string; kind: 'upload'; upload: Upload };

export const itemsOf = (docs: BidDocument[], uploads: Upload[]): TableItem[] => [
  ...uploads.map((upload): TableItem => ({ id: upload.key, kind: 'upload', upload })),
  ...docs.map((doc): TableItem => ({ id: String(doc.no), kind: 'doc', doc })),
];

function Status({ doc }: { doc: BidDocument }) {
  const gaps = gapsOf(doc);
  const phase = phaseOf(doc);
  if (phase === 'read') return <StatusLight variant="positive">Read</StatusLight>;
  if (phase === 'confirmed') return gaps.length ? <StatusLight variant="negative">{`Needs ${gaps[0].toLowerCase()}`}</StatusLight> : <StatusLight variant="positive">Confirmed</StatusLight>;
  return gaps.length ? <StatusLight variant="notice">{`Check: ${gaps[0].toLowerCase()}`}</StatusLight> : <StatusLight variant="info">Ready to confirm</StatusLight>;
}

function Suggested({ doc }: { doc: BidDocument }) {
  if (doc.proposed.playbook && doc.proposed.playbook !== doc.playbook) return <span className={styles.suggested}>Changed by you</span>;
  return suggestedByModel(doc)
    ? <span className={styles.suggested}><MagicWand size="XS" /> Suggested by the model</span>
    : <span className={styles.suggested}>Suggested by the rules</span>;
}

function FileCell({ name, meta }: { name: string; meta: string }) {
  return (
    <div className={styles.fileCell}>
      <FileBadge name={name} />
      <div>
        <div className={styles.name} title={name}>{name}</div>
        <div className={styles.meta}>{meta}</div>
      </div>
    </div>
  );
}

function docMeta(d: BidDocument): string {
  const pages = d.pages > 0 ? ` · ${d.pages} ${d.pages === 1 ? 'page' : 'pages'}` : '';
  return `${FORMAT_LABEL[formatOf(d.file_name)]}${pages}`;
}

function DocRow({ doc, bid, onAction }: { doc: BidDocument; bid: Bid; onAction: (key: string, doc: BidDocument) => void }) {
  const pb = playbookOf(bid, doc.playbook);
  return (
    <Row key={String(doc.no)}>
      <Cell textValue={doc.file_name}><FileCell name={doc.file_name} meta={docMeta(doc)} /></Cell>
      <Cell textValue={doc.label}>{doc.label}</Cell>
      <Cell textValue={typeLabel(bid, doc.playbook)}>
        <div>
          <div>{typeLabel(bid, doc.playbook)}{isInternal(pb) && <Badge variant="purple" UNSAFE_className={styles.internal}>Internal</Badge>}</div>
          <Suggested doc={doc} />
        </div>
      </Cell>
      <Cell>{doc.issue_number ?? <span className={styles.small}>-</span>}</Cell>
      <Cell>{doc.issue_date ?? <span className={styles.small}>-</span>}</Cell>
      <Cell><Status doc={doc} /></Cell>
      <Cell>
        <ActionMenu aria-label={`Actions for ${doc.file_name}`} isQuiet onAction={(k) => onAction(String(k), doc)} disabledKeys={phaseOf(doc) === 'review' ? [] : ['confirm']}>
          <Item key="open">Open details</Item>
          <Item key="confirm">Confirm</Item>
          <Item key="remove">Remove from bid</Item>
        </ActionMenu>
      </Cell>
    </Row>
  );
}

function UploadRow({ upload, onRetry, onDismiss }: { upload: Upload; onRetry: () => void; onDismiss: () => void }) {
  const failed = upload.state === 'failed';
  return (
    <Row key={upload.key}>
      <Cell textValue={upload.name}><FileCell name={upload.name} meta={failed ? upload.error : 'Uploading and reading'} /></Cell>
      <Cell>-</Cell>
      <Cell>-</Cell>
      <Cell>-</Cell>
      <Cell>-</Cell>
      <Cell>
        {failed ? <StatusLight variant="negative">Could not add</StatusLight>
          : <Flex alignItems="center" gap="size-100"><ProgressCircle size="S" isIndeterminate aria-label={`Reading ${upload.name}`} /><span className={styles.small}>Reading</span></Flex>}
      </Cell>
      <Cell>
        {failed ? (
          <ActionMenu aria-label={`Actions for ${upload.name}`} isQuiet onAction={(k) => (k === 'retry' ? onRetry() : onDismiss())}>
            <Item key="retry">Try again</Item>
            <Item key="dismiss">Remove</Item>
          </ActionMenu>
        ) : null}
      </Cell>
    </Row>
  );
}

interface TableProps {
  bid: Bid;
  items: TableItem[];
  selected: Set<string> | 'all';
  onSelect: (keys: Set<string> | 'all') => void;
  onOpen: (no: number) => void;
  onAction: (key: string, doc: BidDocument) => void;
  onRetry: (key: string) => void;
  onDismiss: (key: string) => void;
}

/** The documents of the bid, and the files still on their way up, in one table. */
export function DocumentsTable({ bid, items, selected, onSelect, onOpen, onAction, onRetry, onDismiss }: TableProps) {
  return (
    <TableView
      aria-label="Documents of this bid"
      selectionMode="multiple"
      selectedKeys={selected}
      onSelectionChange={(k) => onSelect(k === 'all' ? 'all' : new Set([...k].map(String)))}
      onAction={(k) => { const it = items.find((x) => x.id === String(k)); if (it?.kind === 'doc') onOpen(it.doc.no); }}
      overflowMode="wrap"
      density="spacious"
      renderEmptyState={() => <div className={styles.small}>Nothing here.</div>}
    >
      <TableHeader>
        <Column key="file" width="2fr" minWidth={200}>File</Column>
        <Column key="label" width={130}>Label</Column>
        <Column key="type" width="1.2fr" minWidth={150}>Type</Column>
        <Column key="no" width={64} align="end">No.</Column>
        <Column key="date" width={108}>Issued</Column>
        <Column key="status" width={176}>Status</Column>
        <Column key="act" width={48} hideHeader>Actions</Column>
      </TableHeader>
      <TableBody items={items}>
        {(it) => (it.kind === 'doc'
          ? DocRow({ doc: it.doc, bid, onAction })
          : UploadRow({ upload: it.upload, onRetry: () => onRetry(it.id), onDismiss: () => onDismiss(it.id) }))}
      </TableBody>
    </TableView>
  );
}
