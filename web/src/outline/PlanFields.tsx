// The editors of a section's planning fields (owner, reviewer, pages, draft due, status), used by its row in the Plan table and by its own
// page. Each saves when it is left (a date and a status when they are chosen) through the planning route; a refusal puts the old value back.
import { STATUS_LIST, type Field } from '../lib/outlinePlan';
import type { LivePart } from '../lib/outlineLive';
import type { Saver } from './usePlanSave';
import styles from './plan.module.css';

interface Props { keys: string[]; field: Field; value: string; label: string; save: Saver['save']; className?: string }

/** A text box that saves its words when it is left, and shows the old ones again when the route refuses them. */
function TextBox({ keys, field, value, label, save, placeholder, className, unset, self, title, numeric }: Props & { placeholder: string; unset?: boolean; self?: boolean; title?: string; numeric?: boolean }) {
  const commit = (el: HTMLInputElement) => {
    const v = el.value.trim();
    if (v !== value) void save(keys, field, v).then((ok) => { if (!ok) el.value = value; });
  };
  return (
    <input key={value} className={`${styles.cell} ${className ?? ''}`} defaultValue={value} placeholder={placeholder} aria-label={label} title={title} inputMode={numeric ? 'numeric' : undefined}
      data-unset={unset || undefined} data-self={self || undefined} onBlur={(e) => commit(e.currentTarget)} onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); }} />
  );
}

export function OwnerField({ keys, value, label, save, placeholder = 'unassigned' }: Omit<Props, 'field'> & { placeholder?: string }) {
  return <TextBox keys={keys} field="owner" value={value} label={label} save={save} placeholder={placeholder} unset={value === ''} />;
}

export function ReviewerField({ part, no, save }: { part: LivePart; no: number; save: Saver['save'] }) {
  return (
    <TextBox keys={[part.key]} field="reviewer" value={part.reviewer} label={`Reviewer of section ${no}`} save={save} placeholder="no reviewer" unset={part.reviewer === ''} self={part.owner_is_reviewer}
      title={part.owner_is_reviewer ? 'The owner reviews their own section' : undefined} />
  );
}

export function PagesField({ part, no, save }: { part: LivePart; no: number; save: Saver['save'] }) {
  return <TextBox keys={[part.key]} field="budget" value={part.budget} label={`Pages for section ${no}`} save={save} placeholder="—" numeric className={styles.narrow} />;
}

export function DueField({ part, no, save }: { part: LivePart; no: number; save: Saver['save'] }) {
  const commit = (el: HTMLInputElement, onlyDate: boolean) => {
    if (el.value !== part.due && (!onlyDate || el.value !== '')) void save([part.key], 'due', el.value).then((ok) => { if (!ok) el.value = part.due; });
  };
  return <input key={part.due} type="date" className={styles.cell} defaultValue={part.due} aria-label={`Draft due for section ${no}`} onChange={(e) => commit(e.currentTarget, true)} onBlur={(e) => commit(e.currentTarget, false)} />;
}

export function StatusField({ part, no, save }: { part: LivePart; no: number; save: Saver['save'] }) {
  return (
    <select key={part.status} className={styles.cell} defaultValue={part.status} aria-label={`Status of section ${no}`} onChange={(e) => { const el = e.currentTarget; void save([part.key], 'status', el.value).then((ok) => { if (!ok) el.value = part.status; }); }}>
      {STATUS_LIST.map((s) => <option key={s}>{s}</option>)}
    </select>
  );
}
