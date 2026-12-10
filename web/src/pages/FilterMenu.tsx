import { usePopover } from '../ui/usePopover';
import styles from './BidsPage.module.css';

const Caret = () => <svg width="9" height="9" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M3 6l5 5 5-5" /></svg>;

/** A filter button that opens a list of checkboxes: how many are ticked shows on the button. Closes on a click or focus outside, or Escape (focus returns to the button). */
export function FilterMenu<T extends string>({ label, options, value, onChange }: { label: string; options: { key: T; label: string }[]; value: T[]; onChange: (v: T[]) => void }) {
  const { open, setOpen, wrap, trigger, panelId, onKeyDown } = usePopover();
  return (
    <div className={styles.menu} ref={wrap} onKeyDown={onKeyDown}>
      <button type="button" className={styles.filter} data-on={value.length > 0} ref={trigger} aria-expanded={open} aria-controls={panelId} aria-label={`${label} filter${value.length ? `, ${value.length} selected` : ''}`} onClick={() => setOpen(!open)}>
        {label}{value.length > 0 && <b>{value.length}</b>}<Caret />
      </button>
      {open && (
        <div id={panelId} className={styles.opts} role="group" aria-label={label}>
          {options.map((o) => (
            <label key={o.key}><input type="checkbox" checked={value.includes(o.key)} onChange={() => onChange(value.includes(o.key) ? value.filter((x) => x !== o.key) : [...value, o.key])} />{o.label}</label>
          ))}
        </div>
      )}
    </div>
  );
}
