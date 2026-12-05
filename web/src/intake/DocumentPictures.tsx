// A read document's pictures beside what the model read off each (DECISIONS 1.16): a misread is easy to spot here, and a
// picture set aside (a logo) or not read (a format no model takes) is listed small, so nothing disappears silently.
import { Disclosure, DisclosurePanel, DisclosureTitle } from '@adobe/react-spectrum';
import { usePictures } from '../api/exhibitQueries';
import type { Picture } from '../api/types';
import { kindWords, placeWords } from '../lib/exhibitsView';
import { Chip } from '../ui/Chip';
import { PictureImage } from '../ui/Exhibits';
import styles from './Inspector.module.css';

const STATE: Record<Picture['state'], { words: string; tone: 'info' | 'neutral' | 'warn' }> = {
  read: { words: 'read', tone: 'info' },
  set_aside: { words: 'set aside', tone: 'neutral' },
  not_read: { words: 'not read', tone: 'warn' },
};

function OnePicture({ bid, no, p }: { bid: string; no: number; p: Picture }) {
  const what = p.kind ? kindWords(p.kind) : 'picture';
  const head = `${placeWords(p.page_label || String(p.page))} · ${what}`;
  return (
    <li className={styles.picture}>
      <PictureImage bid={bid} docNo={no} picture={p.id} alt={`${head}${p.title ? `: ${p.title}` : ''}`} small />
      <div className={styles.grow}>
        <div className={styles.pictureHead}><strong>{head}</strong><Chip tone={STATE[p.state].tone}>{STATE[p.state].words}</Chip></div>
        {p.title && <div className={styles.small}>{p.title}</div>}
        {p.state === 'set_aside' && <div className={styles.small}>No lines: it carries no information.</div>}
        {p.state === 'not_read' && <div className={styles.small}>Kept as &ldquo;(picture)&rdquo;: the model could not read it.</div>}
        {p.lines.length > 0 && (
          <Disclosure isQuiet>
            <DisclosureTitle>What the model read ({p.lines.length} lines)</DisclosureTitle>
            <DisclosurePanel><ol className={styles.lines} aria-label="What the model read">{p.lines.map((l) => <li key={l.id}>{l.text}</li>)}</ol></DisclosurePanel>
          </Disclosure>
        )}
      </div>
    </li>
  );
}

/** Nothing until the document is read; then its pictures, when it has any. */
export function DocumentPictures({ bid, no, read }: { bid: string; no: number; read: boolean }) {
  const pictures = usePictures(bid, no, read).data?.pictures ?? [];
  if (pictures.length === 0) return null;
  return (
    <section aria-label="Pictures">
      <div className={styles.small}>Pictures ({pictures.length}). Each line the model read can become a fact.</div>
      <ul className={styles.pictures}>{pictures.map((p) => <OnePicture key={p.id} bid={bid} no={no} p={p} />)}</ul>
    </section>
  );
}
