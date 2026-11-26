import { useMemo, useState } from 'react';
import { ActionBar, ActionBarContainer, ActionGroup, AlertDialog, DialogContainer, Item } from '@adobe/react-spectrum';
import type { Bid } from '../api/types';
import { countsOf, filterDocs, filterUploads, phaseOf, type Filter } from '../lib/intakeView';
import { InlineError } from '../ui/InlineError';
import type { DocumentActions } from './useDocumentActions';
import { DocumentsTable, itemsOf } from './DocumentsTable';
import { Inspector } from './Inspector';
import styles from './DocumentsStep.module.css';
import step from './Step.module.css';
import type { Uploads } from './useUploads';

const FILTERS: [Filter, string][] = [['all', 'All'], ['review', 'To review'], ['confirmed', 'Confirmed'], ['problems', 'Problems']];

/** The table of documents with its filter, its selection bar, the details of the open row and the remove confirmation. */
export function DocumentsCard({ bid, uploads, actions }: { bid: Bid; uploads: Uploads; actions: DocumentActions }) {
  const [selected, setSelected] = useState<Set<string> | 'all'>(new Set());
  const [open, setOpen] = useState<number | null>(null);
  const [filter, setFilter] = useState<Filter>('all');
  const [removing, setRemoving] = useState<number[] | null>(null);
  const docs = bid.documents;
  const counts = countsOf(docs, uploads.items);
  const items = useMemo(() => itemsOf(filterDocs(docs, filter), filterUploads(uploads.items, filter)), [docs, filter, uploads.items]);
  const picked = items.filter((i) => i.kind === 'doc' && (selected === 'all' || selected.has(i.id))).map((i) => Number(i.id));
  const confirmable = picked.filter((no) => docs.some((d) => d.no === no && phaseOf(d) === 'review'));
  const current = docs.find((d) => d.no === open) ?? null;
  const clear = () => setSelected(new Set());

  return (
    <section className={step.card} aria-label="Uploaded documents">
      <div className={styles.toolbar}>
        <ActionGroup selectionMode="single" disallowEmptySelection selectedKeys={[filter]} onSelectionChange={(k) => setFilter([...k][0] as Filter)} density="compact" aria-label="Show">
          {FILTERS.map(([key, label]) => <Item key={key}>{`${label} ${counts[key]}`}</Item>)}
        </ActionGroup>
        <div className={styles.grow} />
        <span className={styles.small}>Select a row to see its details.</span>
      </div>
      {actions.error ? <InlineError title="That change was not saved" error={actions.error} /> : null}
      <ActionBarContainer height={Math.min(660, 72 + items.length * 80)}>
        <DocumentsTable
          bid={bid} items={items} selected={selected} onSelect={setSelected} onOpen={setOpen}
          onAction={(k, d) => { if (k === 'open') setOpen(d.no); if (k === 'confirm') void actions.confirm([d.no]); if (k === 'remove') setRemoving([d.no]); }}
          onRetry={uploads.retry} onDismiss={uploads.dismiss}
        />
        <ActionBar
          isEmphasized selectedItemCount={selected === 'all' ? 'all' : selected.size} onClearSelection={clear}
          onAction={(k) => { if (k === 'confirm') void actions.confirm(confirmable).then(clear); if (k === 'remove') setRemoving(picked); }}
          disabledKeys={confirmable.length ? [] : ['confirm']}
        >
          <Item key="confirm">Confirm</Item>
          <Item key="remove">Remove</Item>
        </ActionBar>
      </ActionBarContainer>
      <p className={styles.foot}>Documents are read in the order they were issued, not the order you add them. Issue dates decide which document wins.</p>
      {current && <Inspector bid={bid} doc={current} onChange={(p) => actions.change(current.no, p)} onClose={() => setOpen(null)} onRemove={() => setRemoving([current.no])} />}
      <DialogContainer onDismiss={() => setRemoving(null)}>
        {removing && (
          <AlertDialog
            title={removing.length === 1 ? 'Remove this document?' : `Remove ${removing.length} documents?`} variant="destructive" primaryActionLabel="Remove" cancelLabel="Keep"
            onPrimaryAction={() => { void actions.remove(removing).then(() => { setOpen(null); clear(); }); }}
          >
            {removing.length === 1 ? docs.find((d) => d.no === removing[0])?.file_name : `${removing.length} documents`} will be taken out of the bid. Its facts will not be read.
          </AlertDialog>
        )}
      </DialogContainer>
    </section>
  );
}
