import { useEffect, useState } from 'react';
import { ActionButton, Button, DatePicker, Flex, Item, LabeledValue, NumberField, Picker, Text, TextField, Well } from '@adobe/react-spectrum';
import { parseDate } from '@internationalized/date';
import Close from '@spectrum-icons/workflow/Close';
import Delete from '@spectrum-icons/workflow/Delete';
import type { Bid, BidDocument, DocumentPatch } from '../api/types';
import { FORMAT_LABEL, formatOf, gapsOf, isCall, levelWords, isInternal, phaseOf, playbookOf, typeLabel } from '../lib/intakeView';
import { FileBadge } from './FileBadge';
import { DocumentPictures } from './DocumentPictures';
import styles from './Inspector.module.css';

interface Props {
  bid: Bid;
  doc: BidDocument;
  onChange: (patch: DocumentPatch) => void;
  onClose: () => void;
  onRemove: () => void;
}

function useEscape(onClose: () => void): void {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !document.querySelector('[role="dialog"], [role="listbox"]')) onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);
}

/** The short name a document goes by; sent when the field is left or Enter is pressed. */
function LabelField({ doc, onChange }: Pick<Props, 'doc' | 'onChange'>) {
  const [value, setValue] = useState(doc.label);
  useEffect(() => setValue(doc.label), [doc.label]);
  const commit = () => {
    const v = value.trim();
    if (v && v !== doc.label) onChange({ label: v });
    else setValue(doc.label);
  };
  return (
    <TextField label="Label" value={value} onChange={setValue} onBlur={commit} onKeyDown={(e) => e.key === 'Enter' && commit()}
      isDisabled={phaseOf(doc) === 'read'} width="100%" description="The short name conflicts and citations use." />
  );
}

function Replaces({ bid, doc, locked, onChange }: Pick<Props, 'bid' | 'doc' | 'onChange'> & { locked: boolean }) {
  const bases = bid.documents.filter((d) => d.no !== doc.no && (d.playbook === 'rfp' || d.playbook === 'reissued-rfp'));
  return (
    <Picker label="Replaces" isRequired items={bases} selectedKey={doc.previous ?? null} isDisabled={locked} placeholder="Choose the earlier issue" width="100%"
      onSelectionChange={(k) => onChange({ previous: k ? String(k) : null })}>
      {(x) => <Item key={x.doc_id}>{x.label}</Item>}
    </Picker>
  );
}

function Issue({ bid, doc, locked, onChange }: Pick<Props, 'bid' | 'doc' | 'onChange'> & { locked: boolean }) {
  const role = playbookOf(bid, doc.playbook)?.role;
  return (
    <Flex gap="size-150">
      {role === 'change' && (
        <NumberField label="Issue number" isRequired minValue={1} value={doc.issue_number ?? Number.NaN} isDisabled={locked} width="size-1600"
          onChange={(n) => onChange({ issue_number: Number.isNaN(n) ? null : n })} />
      )}
      <DatePicker label="Issue date" isRequired={role !== 'base'} value={doc.issue_date ? parseDate(doc.issue_date) : null} isDisabled={locked}
        validationState={role !== 'base' && !doc.issue_date ? 'invalid' : undefined} errorMessage="An addendum, a call or notes need the date they were issued"
        onChange={(v) => onChange({ issue_date: v ? v.toString() : null })} />
    </Flex>
  );
}

function Fields({ bid, doc, onChange }: Pick<Props, 'bid' | 'doc' | 'onChange'>) {
  const locked = phaseOf(doc) !== 'review';
  return (
    <>
      <LabelField doc={doc} onChange={onChange} />
      <Picker label="Document type" items={bid.playbooks} selectedKey={doc.playbook} isDisabled={locked} width="100%" description={playbookOf(bid, doc.playbook)?.description}
        onSelectionChange={(k) => k && onChange({ playbook: String(k) })}>
        {(x) => <Item key={x.name}>{typeLabel(x.name)}</Item>}
      </Picker>
      {doc.playbook === 'reissued-rfp' && <Replaces bid={bid} doc={doc} locked={locked} onChange={onChange} />}
      <Issue bid={bid} doc={doc} locked={locked} onChange={onChange} />
    </>
  );
}

/** The details of one document, beside the table: what it is, its number and date, and whether to confirm it. */
export function Inspector({ bid, doc, onChange, onClose, onRemove }: Props) {
  useEscape(onClose);
  const pb = playbookOf(bid, doc.playbook);
  const phase = phaseOf(doc);
  const gaps = gapsOf(doc);
  const pdf = formatOf(doc.file_name) === 'pdf';
  return (
    <aside className={styles.panel} aria-label={`Details of ${doc.file_name}`}>
      <Flex alignItems="start" gap="size-100" marginBottom="size-150">
        <FileBadge name={doc.file_name} />
        <div className={styles.grow}>
          <h3 className={styles.title}>{doc.file_name}</h3>
          <div className={styles.small}>d{doc.no} · {FORMAT_LABEL[formatOf(doc.file_name)]}</div>
        </div>
        <ActionButton isQuiet aria-label="Close details" onPress={onClose}><Close /></ActionButton>
      </Flex>
      <Flex direction="column" gap="size-200">
        <div className={styles.small}>
          {doc.proposed.by === 'model' ? 'The model suggested this type.' : 'Suggested by the rules: they only tell an addendum by its own words.'}
          {!doc.proposed.checked && ' Not found in the document; check it.'}
        </div>
        <Fields bid={bid} doc={doc} onChange={onChange} />
        <Flex gap="size-300">
          <LabeledValue label="Counts as" value={levelWords(pb)} />
          <LabeledValue label="Shared outside" value={isInternal(pb) ? 'No, internal' : 'Yes'} />
        </Flex>
        {isCall(bid, doc) && (
          <Well role="region" aria-label="Speakers">
            {doc.speakers.length ? `${doc.speakers.length} speakers found. You place each one on a side in the next step.` : 'No speakers found yet. The next step finds them with the model.'}
          </Well>
        )}
        {pdf && (
          <div>
            <div className={styles.small}>First page</div>
            <img className={styles.page} src={`/api/bids/${bid.bid_id}/documents/${doc.no}/pages/1.png`} alt={`Page 1 of ${doc.file_name}`} />
          </div>
        )}
        <DocumentPictures bid={bid.bid_id} no={doc.no} read={phase === 'read'} />
        <Flex gap="size-100" justifyContent="end">
          <ActionButton isQuiet isDisabled={phase === 'read'} onPress={onRemove}><Delete /><Text>Remove</Text></ActionButton>
          <div className={styles.grow} />
          {phase === 'review'
            ? <Button variant="accent" isDisabled={gaps.length > 0} onPress={() => onChange({ confirmed: true })}>Confirm</Button>
            : <Button variant="secondary" isDisabled={phase === 'read'} onPress={() => onChange({ confirmed: false })}>Edit</Button>}
        </Flex>
        {gaps.length > 0 && phase === 'review' && <span className={`${styles.small} ${styles.right}`}>Add the {gaps.join(' and ').toLowerCase()} to confirm.</span>}
      </Flex>
    </aside>
  );
}
