import { useEffect, useState } from 'react';
import { ActionMenu, Item, ProgressCircle, Section } from '@adobe/react-spectrum';
import { conflicts, overviews } from '../durham';
import { Link, href } from '../router';
import { Chip } from '../ui/Chip';
import page from '../ui/Page.module.css';
import { REFRESH, pagesOf, select, sourcesOf, shapeLabel, type Body, type Checks, type WidgetDef, type Width } from './model';
import { useWidgets } from './store';
import styles from './Widget.module.css';

const FACTS = '/bids/durham/facts';
export const factHref = (id: string) => href(FACTS, { fact: id });

export function Cite({ ids }: { ids: string[] }) {
  if (!ids.length) return null;
  const p = pagesOf(ids);
  return (
    <span className={styles.cite}>
      {ids.slice(0, 3).map((id, i) => <Link key={id} to={factHref(id)} className={styles.citeLink} title="Open the fact">{i === 0 ? (p ? `p. ${p}` : 'fact') : '+'}</Link>)}
      {ids.length > 3 && <span className={styles.faint}> +{ids.length - 3}</span>}
    </span>
  );
}

const TAGS: Record<string, { tone: 'warn' | 'internal' | 'info'; label: string; title: string }> = {
  tentative: { tone: 'warn', label: 'Not final', title: 'The fact says this is not settled' },
  internal: { tone: 'internal', label: 'Our notes', title: 'Level 4: our own notes. Never beats the buyer' },
  call: { tone: 'info', label: 'Call', title: 'Level 2: what the buyer said on a call' },
  unclear: { tone: 'warn', label: 'Unclear', title: 'The fact is flagged unclear' },
};

function Tiles() {
  const o = overviews.All;
  const t = [
    { n: conflicts.filter((c) => c.status === 'open').length, l: 'Open conflicts', to: '/bids/durham/conflicts' },
    { n: o.counts.risk, l: 'Risks', to: href(FACTS, { flag: 'risk' }) },
    { n: o.counts.mandatory, l: 'Mandatory', to: href(FACTS, { flag: 'mandatory' }) },
    { n: o.counts.unclear, l: 'Unclear', to: href(FACTS, { flag: 'unclear' }) },
  ];
  return <div className={styles.tiles}>{t.map((x) => <Link key={x.l} to={x.to} className={styles.tile}><span className={styles.n}>{x.n}</span><span className={styles.tl}>{x.l}</span></Link>)}</div>;
}

const money = (v: number) => (v >= 1_000_000 ? `$${(v / 1_000_000).toLocaleString('en-US', { maximumFractionDigits: 1 })}M` : `$${v.toLocaleString('en-US')}`);

/** The components a widget is drawn with. The model fills them; it never writes one. */
export function BodyView({ body }: { body: Body }) {
  switch (body.shape) {
    case 'tiles': return <Tiles />;
    case 'rows':
      return (
        <dl className={styles.rows}>
          {body.rows.map((r) => (
            <div key={r.row} className={styles.rowItem}>
              <dt>{r.row}</dt>
              <dd>{r.text} <Cite ids={r.ids} />{r.unverified && <> <Chip tone="warn" title={r.unverified}>Not verified</Chip></>}</dd>
            </div>
          ))}
        </dl>
      );
    case 'dates': {
      const dated = body.rows.filter((r) => /^\d{4}-\d\d-\d\d/.test(r.row));
      return (
        <ol className={styles.timeline}>
          {dated.map((r, i) => (
            <li key={`${r.row}-${i}`} className={styles.stop}>
              <span className={styles.when}>{new Date(r.row).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })}{r.time && <span className={styles.faint}> {r.time}</span>}</span>
              <span className={styles.pip} aria-hidden />
              <span>{r.text} <Cite ids={r.fact_ids} /></span>
            </li>
          ))}
        </ol>
      );
    }
    case 'list':
      return (
        <ul className={styles.list}>
          {body.items.map((it, i) => (
            <li key={i}>{it.text} <Cite ids={it.ids} />{it.tag && <> <Chip tone={TAGS[it.tag].tone} title={TAGS[it.tag].title}>{TAGS[it.tag].label}</Chip></>}</li>
          ))}
        </ul>
      );
    case 'table':
      return (
        <>
          <div className={styles.tableWrap}>
            <table className={styles.table}>
              <thead><tr>{body.columns.map((c) => <th key={c} scope="col">{c}</th>)}<th scope="col"><span className={styles.sr}>Source</span></th></tr></thead>
              <tbody>
                {body.rows.map((r, i) => (
                  <tr key={i} className={r.tentative ? styles.tentative : undefined}>
                    {r.cells.map((c, j) => <td key={j}>{j === 0 && r.tentative ? <>{c} <Chip tone="warn" title="The fact says this is not settled">Not final</Chip></> : c}</td>)}
                    <td className={styles.srcCell}><Cite ids={r.ids} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {body.note && <p className={styles.note}>{body.note}</p>}
        </>
      );
    case 'writeup':
      return (
        <div className={styles.writeup}>
          {body.note && <p className={styles.internalNote}>{body.note}</p>}
          {body.sections.map((s) => (
            <section key={s.heading}>
              <h3 className={styles.h3}>{s.heading}</h3>
              {s.claims.map((c, i) => <p key={i} className={styles.claim}>{c.text} <Cite ids={c.ids} /></p>)}
            </section>
          ))}
        </div>
      );
    case 'chart': {
      const max = Math.max(1, ...body.bars.map((b) => b.value));
      return (
        <div className={styles.chart}>
          {body.bars.length === 0 && <p className={styles.note}>Nothing to draw: no fact in this widget holds a figure.</p>}
          {body.bars.map((b) => (
            <div key={b.label} className={styles.bar}>
              <span className={styles.barLabel}>{b.label}</span>
              <span className={styles.barTrack}><span className={`${styles.barFill} ${b.tentative ? styles.barTentative : ''}`} style={{ width: `${(b.value / max) * 100}%` }} /></span>
              <span className={styles.barValue}>{body.unit === '$' ? money(b.value) : b.value.toLocaleString()} <Cite ids={b.ids} /></span>
            </div>
          ))}
          {body.notDrawn.length > 0 && (
            <p className={styles.note}>Not drawn: {body.notDrawn.map((n) => `${n.label} (${n.why})`).join('; ')}.</p>
          )}
        </div>
      );
    }
  }
}

export function ChecksLine({ c }: { c: Checks }) {
  if (!c.claims) return null;
  return (
    <span className={styles.checks}>
      {c.facts} facts · {c.confirmed} of {c.claims} checked against them
      {c.left.length > 0 && <span title={c.left.map((l) => `${l.what}: ${l.why}`).join('\n')}> · {c.left.length} left out</span>}
    </span>
  );
}

const ORIGIN: Record<string, { tone: 'neutral' | 'info' | 'accent'; label: string }> = {
  builtin: { tone: 'neutral', label: 'Built in' }, library: { tone: 'info', label: 'Library' }, bid: { tone: 'accent', label: 'This bid' },
};

const ago = (t: number) => {
  const m = Math.round((Date.now() - t) / 60000);
  return m < 1 ? 'just now' : m < 60 ? `${m} min ago` : `${Math.round(m / 60)} h ago`;
};

interface CardProps {
  d: WidgetDef; width: Width; first: boolean; last: boolean; flash: boolean;
  onEdit: (id: string) => void; onSave: (id: string) => void;
}

export function WidgetCard({ d, width, first, last, flash, onEdit, onSave }: CardProps) {
  const w = useWidgets();
  const inst = w.s.insts[d.id];
  const [how, setHow] = useState(false);
  useEffect(() => { w.ensure(d.id); }, [d.id, d.version]); // eslint-disable-line react-hooks/exhaustive-deps
  const stale = w.isStale(d.id);
  const writing = inst?.status === 'writing';
  const facts = d.shape === 'tiles' ? [] : select(d.scope);
  const libraryChanged = stale && d.origin !== 'builtin';

  const act = (k: React.Key) => {
    switch (k) {
      case 'rewrite': return w.rewrite(d.id);
      case 'edit': return onEdit(d.id);
      case 'save': return onSave(d.id);
      case 'full': return w.setWidth(d.id, 'full');
      case 'half': return w.setWidth(d.id, 'half');
      case 'up': return w.move(d.id, -1);
      case 'down': return w.move(d.id, 1);
      case 'hide': return w.hide(d.id);
      case 'remove': return w.remove(d.id);
    }
  };

  return (
    <section id={`w-${d.id}`} className={`${page.card} ${styles.card} ${flash ? styles.flash : ''}`} aria-labelledby={`h-${d.id}`}>
      <header className={styles.head}>
        <h2 id={`h-${d.id}`} className={styles.h}>{d.title}</h2>
        {d.shape !== 'tiles' && <Chip tone={ORIGIN[d.origin].tone} title={d.made}>{ORIGIN[d.origin].label}</Chip>}
        {stale && !writing && <Chip tone="warn" title={libraryChanged ? 'Its definition changed after this was written' : 'A fact changed after this was written'}>Out of date</Chip>}
        {writing && <span className={styles.writing}><ProgressCircle size="S" isIndeterminate aria-label="Writing" /> Writing…</span>}
        <span className={styles.spacer} />
        <ActionMenu isQuiet aria-label={`Actions for ${d.title}`} onAction={act} align="end" disabledKeys={['noop-tiles', 'noop-up', 'noop-down', 'noop-remove']}>
          <Section title="Content">
            {d.shape !== 'tiles' ? [
              <Item key="rewrite">{stale ? 'Rewrite now' : 'Write again'}</Item>,
              <Item key="edit">{d.origin === 'builtin' ? 'See how it is made…' : 'Edit widget…'}</Item>,
              ...(d.origin === 'bid' ? [<Item key="save">Save to library…</Item>] : []),
            ] : [<Item key="noop-tiles">Counted by code, not written</Item>]}
          </Section>
          <Section title="Layout">
            <Item key={width === 'full' ? 'half' : 'full'}>{width === 'full' ? 'Half width' : 'Full width'}</Item>
            {!first ? <Item key="up">Move earlier</Item> : <Item key="noop-up">Move earlier</Item>}
            {!last ? <Item key="down">Move later</Item> : <Item key="noop-down">Move later</Item>}
            <Item key="hide">Hide</Item>
            {d.origin !== 'builtin' ? <Item key="remove">Remove from this bid</Item> : <Item key="noop-remove">Built-in widgets can only be hidden</Item>}
          </Section>
        </ActionMenu>
      </header>

      <div className={`${styles.body} ${writing ? styles.dim : ''}`}>
        {inst?.written ? <BodyView body={inst.written.body} /> : <div className={styles.placeholder}>{writing ? 'The model is writing this from the facts…' : 'Not written yet.'}</div>}
      </div>

      {d.shape !== 'tiles' && (
        <footer className={styles.foot}>
          {inst?.written && <ChecksLine c={inst.written.checks} />}
          {inst?.at && inst.written && <span className={styles.faint}> · written {ago(inst.at)}</span>}
          <span className={styles.spacer} />
          <button type="button" className={styles.linkBtn} aria-expanded={how} onClick={() => setHow(!how)}>How this is made</button>
          <Link className={styles.show} to={href(FACTS, { cats: d.scope.codes.join(',') || undefined, q: d.scope.words[0] || undefined })}>Show the facts ({facts.length})</Link>
        </footer>
      )}
      {how && (
        <dl className={styles.how}>
          <div><dt>Asks for</dt><dd>{d.about}</dd></div>
          <div><dt>Uses</dt><dd>{facts.length} facts now: {sourcesOf(facts)}</dd></div>
          <div><dt>Drawn as</dt><dd>{shapeLabel(d.shape)}{d.rows?.length ? `: ${d.rows.join(', ')}` : ''}</dd></div>
          <div><dt>Written</dt><dd>{REFRESH.find((r) => r.key === d.refresh)?.label}</dd></div>
          <div><dt>From</dt><dd>{d.made} · version {d.version}</dd></div>
          {inst?.written?.checks.left.map((l) => <div key={l.what}><dt>Left out</dt><dd>{l.what}: {l.why}</dd></div>)}
        </dl>
      )}
    </section>
  );
}
