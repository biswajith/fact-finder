import { useEffect, useId, useRef, useState, type ReactNode } from 'react';
import { docName, fact } from '../durham';
import { Link } from '../router';
import styles from './ai.module.css';

/** The mark of everything the assistant made: a four-point sparkle in the violet to blue gradient. */
export function Spark({ size = 14, title, white }: { size?: number; title?: string; white?: boolean }) {
  const id = useId();
  return (
    <svg className={styles.spark} width={size} height={size} viewBox="0 0 24 24" role={title ? 'img' : undefined} aria-label={title} aria-hidden={title ? undefined : true}>
      <defs><linearGradient id={id} x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#8b5cf6" /><stop offset="1" stopColor="#3b82f6" /></linearGradient></defs>
      <path d="M12 1.5c.6 5.6 4.9 9.9 10.5 10.5-5.6.6-9.9 4.9-10.5 10.5C11.4 16.9 7.1 12.6 1.5 12 7.1 11.4 11.4 7.1 12 1.5z" fill={white ? '#fff' : `url(#${id})`} />
    </svg>
  );
}

/** A small popover: a trigger, a panel that closes on a click outside or Escape. */
export function Pop({ trigger, children, align = 'start', up = false, label }: {
  trigger: (s: { open: boolean; toggle: () => void }) => ReactNode;
  children: (close: () => void) => ReactNode;
  align?: 'start' | 'end'; up?: boolean; label: string;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (!open) return;
    const down = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false); };
    document.addEventListener('mousedown', down);
    document.addEventListener('keydown', key);
    return () => { document.removeEventListener('mousedown', down); document.removeEventListener('keydown', key); };
  }, [open]);
  return (
    <span className={styles.pop} ref={ref}>
      {trigger({ open, toggle: () => setOpen((o) => !o) })}
      {open && <div className={styles.panel} role="dialog" aria-label={label} data-align={align} data-up={up}>{children(() => setOpen(false))}</div>}
    </span>
  );
}

/** A citation chip. Hover or focus shows the source sentence, its document and page (real Durham text where there is a fact). */
export function Cite({ fact: id, label, bid, prefix }: { fact?: string; label?: string; bid?: string; prefix?: string }) {
  const [side, setSide] = useState({ up: false, right: false });
  const f = id ? fact(id) : undefined;
  const c = f?.citations?.[0];
  const place = (e: { currentTarget: HTMLElement }) => {
    const r = e.currentTarget.getBoundingClientRect();
    setSide({ up: window.innerHeight - r.bottom < 200, right: window.innerWidth - r.left < 340 });
  };
  const base = label ?? (c ? `p. ${c.page_label || c.page}` : 'fact');
  const text = prefix ? `${prefix} · ${base}` : base;
  return (
    <span className={styles.cite} onMouseEnter={place} onFocus={place}>
      {id
        ? <Link to={`/bids/durham/facts?fact=${id}`} className={styles.chip} aria-label={`Open the fact: ${text}`}>{text}</Link>
        : <span className={`${styles.chip} ${styles.mockChip}`} tabIndex={0}>{text}</span>}
      <span className={styles.hover} role="tooltip" data-up={side.up} data-right={side.right}>
        {f ? (
          <>
            <blockquote className={styles.quote}>{c?.text && c.text.length > 20 ? c.text : f.text}</blockquote>
            <span className={styles.src}>{c ? <><b>{docName(c.doc_no)}</b><span>page {c.page_label || c.page}</span></> : <b>Fact</b>}<span>{bid ? `${bid} · ` : ''}✓ Checked</span></span>
          </>
        ) : (
          <span className={styles.src}><b>{bid ?? 'Mock bid'}</b><span>A mock bid: it has no fact page to open.</span></span>
        )}
      </span>
    </span>
  );
}
