import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import { Button, TextField } from '@adobe/react-spectrum';
import type { QuestionLine, QuestionOption } from '../lib/questionCard';
import { Chip } from './Chip';
import styles from './QuestionCard.module.css';

export type { QuestionLine, QuestionOption };

/** The id `picked` has when the customer wrote their own answer ("Something else"). */
export const OTHER = '__other';

interface Props {
  question: string;
  /** False: the question is not drawn (a heading above already says it); it still names the card. */
  questionShown?: boolean;
  /** A short word on the card's top ("Question", "Conflict"), 12 characters or fewer. */
  tag?: string;
  /** Lines that explain the question, under it. */
  about?: QuestionLine[];
  options: QuestionOption[];
  /** False: the question cannot be answered now, and the rows are off. */
  live?: boolean;
  /** The option that was picked (`OTHER` for an answer written in words): its row says "Picked", the others are dimmed. */
  picked?: string | null;
  onPick: (option: QuestionOption) => void;
  /** The customer's own words. Without it there is no "Something else" row. */
  onOther?: (text: string) => void;
  /** Choosing an option named here shows its panel under the rows, in place of calling `onPick` (e.g. a choice of section). */
  panels?: Record<string, ReactNode>;
}

const rowButtons = (root: HTMLElement): HTMLButtonElement[] => Array.from(root.querySelectorAll<HTMLButtonElement>('button[data-row]'));

const pressRow = (root: HTMLElement, n: number, e: KeyboardEvent): void => {
  const b = rowButtons(root)[n - 1];
  if (b && !b.disabled) { e.preventDefault(); b.click(); }
};

function moveFocus(root: HTMLElement, e: KeyboardEvent): void {
  const list = rowButtons(root).filter((b) => !b.disabled);
  if (!list.length) return;
  e.preventDefault();
  const at = list.indexOf(document.activeElement as HTMLButtonElement);
  const down = e.key === 'ArrowDown';
  list[down ? (at + 1) % list.length : (at <= 0 ? list.length - 1 : at - 1)].focus();
}

/** The keys of a card: 1 to 9 press that row, Up and Down move the focus between the rows that are on. Keys typed in a field are left alone. */
function keyMove(root: HTMLElement, e: KeyboardEvent): void {
  if (e.ctrlKey || e.metaKey || e.altKey || (e.target as HTMLElement).closest('input, textarea, select')) return;
  if (/^[1-9]$/.test(e.key)) pressRow(root, Number(e.key), e);
  else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') moveFocus(root, e);
}

interface RowProps { id: string; n: number; label: string; detail?: string; onPress: () => void; picked: boolean; dim: boolean; off: boolean; pressed: boolean | undefined }

/** One row: its number, its label, and under it what it does. */
function Row({ id, n, label, detail, onPress, picked, dim, off, pressed }: RowProps) {
  return (
    <button type="button" data-row className={styles.row} data-picked={picked || undefined} data-dim={dim || undefined} disabled={off} aria-pressed={pressed}
      aria-describedby={detail ? id : undefined} onClick={onPress}>
      <span className={styles.num} aria-hidden="true">{n}</span>
      <span className={styles.body}>
        <span className={styles.label}>{label}</span>
        {detail && <span id={id} className={styles.detail} aria-hidden="true">{detail}</span>}
      </span>
      {picked && <span className={styles.picked} aria-hidden="true">✓ Picked</span>}
    </button>
  );
}

/** A question with its options as a list of numbered rows (a label, and under it what it does), and "Something else" to write an answer. The keys 1 to 9
 *  pick a row, Up and Down move between rows. */
export function QuestionCard({ question, questionShown = true, tag, about, options, live = true, picked = null, onPick, onOther, panels = {} }: Props) {
  const id = useId();
  const root = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState<string | null>(null); // the row whose panel shows: an option id, or OTHER
  const [text, setText] = useState('');
  const answered = picked !== null;
  const off = !live || answered;
  const choose = (o: QuestionOption) => {
    if (panels[o.id] !== undefined) setOpen(open === o.id ? null : o.id);
    else onPick(o);
  };
  const send = () => { const t = text.trim(); if (t && onOther) { onOther(t); setText(''); setOpen(null); } };
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => { if (root.current) keyMove(root.current, e); };
  const row = (key: string, n: number, label: string, detail: string | undefined, onPress: () => void, isPicked: boolean, rowOff = false) => (
    <Row id={`${id}-${key}`} n={n} label={label} detail={detail} onPress={onPress} picked={isPicked} dim={answered && !isPicked} off={off || rowOff} pressed={off ? isPicked : undefined} />
  );
  return (
    <div role="group" aria-label={question} className={styles.card} ref={root} tabIndex={-1} onKeyDown={onKeyDown}>
      <Head tag={tag} question={questionShown ? question : ''} about={about} />
      <div className={styles.rows}>
        {options.map((o, i) => (
          <div key={o.id}>
            {row(String(i), i + 1, o.label, o.detail, () => choose(o), picked === o.id, o.off)}
            {open === o.id && !off && <div className={styles.panel}>{panels[o.id]}</div>}
          </div>
        ))}
        {onOther && (
          <div>
            {row('other', options.length + 1, 'Something else', undefined, () => setOpen(open === OTHER ? null : OTHER), picked === OTHER)}
            {open === OTHER && !off && <OwnAnswer text={text} onText={setText} onSend={send} />}
          </div>
        )}
      </div>
    </div>
  );
}

/** The field and the Send button that "Something else" shows. */
function OwnAnswer({ text, onText, onSend }: { text: string; onText: (t: string) => void; onSend: () => void }) {
  // Brought into view when it opens: at the foot of a chat log it would otherwise open below the fold.
  const at = useRef<HTMLDivElement>(null);
  useEffect(() => { at.current?.scrollIntoView({ block: 'nearest' }); }, []);
  return (
    <div className={styles.panel} ref={at}>
      <div className={styles.own}>
        <TextField aria-label="Your own answer" autoFocus value={text} onChange={onText} width="100%"
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.nativeEvent.isComposing) { e.preventDefault(); onSend(); } }} />
        <Button variant="accent" isDisabled={!text.trim()} onPress={onSend}>Send</Button>
      </div>
    </div>
  );
}

/** The top of a card: its tag, the question, and the lines that explain it. */
function Head({ tag, question, about }: { tag?: string; question: string; about?: QuestionLine[] }) {
  return (
    <>
      {tag && <div className={styles.tag}><Chip tone="info">{tag}</Chip></div>}
      {question && <div className={styles.question}>{question}</div>}
      {about && about.length > 0 && (
        <dl className={styles.about}>
          {about.map((a) => <div key={a.label} className={styles.line}><dt>{a.label}</dt><dd>{a.text}</dd></div>)}
        </dl>
      )}
    </>
  );
}
