import { useEffect, useRef, useState } from 'react';
import styles from './BidsPage.module.css';

const Caret = () => <svg width="9" height="9" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M3 6l5 5 5-5" /></svg>;

/** A filter button that opens a list of checkboxes: how many are ticked shows on the button. Closes on a click outside or Escape. */
export function FilterMenu<T extends string>({ label, options, value, onChange }: { label: string; options: { key: T; label: string }[]; value: T[]; onChange: (v: T[]) => void }) {
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const down = (e: MouseEvent) => { if (!wrap.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener('mousedown', down);
    return () => document.removeEventListener('mousedown', down);
  }, [open]);
  return (
    <div className={styles.menu} ref={wrap} onKeyDown={(e) => { if (e.key === 'Escape') setOpen(false); }}>
      <button type="button" className={styles.filter} data-on={value.length > 0} aria-haspopup="true" aria-expanded={open} aria-label={`${label} filter${value.length ? `, ${value.length} selected` : ''}`} onClick={() => setOpen(!open)}>
        {label}{value.length > 0 && <b>{value.length}</b>}<Caret />
      </button>
      {open && (
        <div className={styles.opts} role="group" aria-label={label}>
          {options.map((o) => (
            <label key={o.key}><input type="checkbox" checked={value.includes(o.key)} onChange={() => onChange(value.includes(o.key) ? value.filter((x) => x !== o.key) : [...value, o.key])} />{o.label}</label>
          ))}
        </div>
      )}
    </div>
  );
}
