import { useMemo, useState } from 'react';
import { Button, ButtonGroup, Content, Dialog, DialogTrigger, Divider, Heading, Item, Picker, SearchField, TextField } from '@adobe/react-spectrum';
import { docName, values, type Value } from '../durham';
import { Chip, LevelChip, StatusChip } from '../ui/Chip';
import { PageHead } from '../ui/PageHead';
import page from '../ui/Page.module.css';
import { Link, href, useRoute } from '../router';
import styles from './ValuesPage.module.css';

type Show = 'all' | 'other' | 'conflict' | 'review';

const WHY: Record<string, string> = { open: 'disagrees', placeholder: 'placeholder', superseded: 'replaced' };

function SetValue({ v, onSet }: { v: Value; onSet: (value: string, reason: string) => void }) {
  const [value, setValue] = useState(v.value);
  const [reason, setReason] = useState('');
  return (
    <DialogTrigger>
      <Button variant="secondary" style="outline">Set value</Button>
      {(close) => (
        <Dialog>
          <Heading>{v.thing}: {v.attribute.toLowerCase()}</Heading>
          <Divider />
          <Content>
            <div className={styles.form}>
              <p className={styles.dim}>Your value becomes the current one for this key. The documents stay as they are, and you can undo it in Changes.</p>
              <TextField label="Value" value={value} onChange={setValue} autoFocus width="100%" />
              <TextField label="Why" value={reason} onChange={setReason} width="100%" placeholder="For example: confirmed by the buyer on a call" />
            </div>
          </Content>
          <ButtonGroup>
            <Button variant="secondary" onPress={close}>Cancel</Button>
            <Button variant="accent" isDisabled={!value.trim()} onPress={() => { onSet(value.trim(), reason.trim()); close(); }}>Set value</Button>
          </ButtonGroup>
        </Dialog>
      )}
    </DialogTrigger>
  );
}

function ValueRow({ v, mine, onSet }: { v: Value; mine?: { value: string; reason: string }; onSet: (value: string, reason: string) => void }) {
  const top = v.sources[0];
  return (
    <div className={styles.row} role="row">
      <div className={styles.attr}>
        <span className={styles.attrName}>{v.attribute}</span>
        <code className={styles.key}>{v.key}</code>
      </div>
      <div className={styles.current}>
        <span className={styles.value}>{mine ? mine.value : v.value}</span>
        <span className={styles.flags}>
          {mine ? <Chip tone="info">Set by you</Chip> : <StatusChip status={v.status} />}
          {v.conflict && v.conflict.status === 'open' && !mine && <Link to={href('/bids/durham/conflicts', { id: v.conflict.id })} className={styles.badge}><Chip tone="bad">Conflict</Chip></Link>}
        </span>
        {(mine?.reason || v.reason) && <span className={styles.reason}>{mine ? mine.reason : v.reason}</span>}
      </div>
      <div className={styles.source}>
        {top ? (
          <>
            <span className={styles.docLine}><LevelChip level={top.level} /> <span className={styles.docName}>{docName(top.doc_no)}</span></span>
            <Link to={href('/bids/durham/facts', { fact: top.fact_id })} className={styles.quote}>{top.text}</Link>
            {v.sources.length > 1 && <span className={styles.dim}>and {v.sources.length - 1} more {v.sources.length === 2 ? 'source' : 'sources'}</span>}
          </>
        ) : <span className={styles.dim}>No source</span>}
      </div>
      <div className={styles.others}>
        {v.other.length === 0 ? <span className={styles.dim}>None</span> : v.other.map((o, i) => (
          <span key={i} className={styles.other}>
            <span>{String(o.value)}</span> <Chip tone={o.why === 'open' ? 'warn' : 'neutral'}>{WHY[String(o.why)] ?? String(o.why)}</Chip>
          </span>
        ))}
      </div>
      <div className={styles.act}><SetValue v={v} onSet={onSet} /></div>
    </div>
  );
}

export function ValuesPage() {
  const [q, setQ] = useState('');
  const { query } = useRoute();
  const [show, setShow] = useState<Show>((['other', 'conflict', 'review'] as const).find((k) => k === query.get('show')) ?? 'all');
  const [mine, setMine] = useState<Record<string, { value: string; reason: string }>>({});
  const groups = useMemo(() => {
    const rows = values.filter((v) =>
      `${v.thing} ${v.attribute} ${v.value}`.toLowerCase().includes(q.toLowerCase())
      && (show === 'all' || (show === 'other' && v.other.length > 0) || (show === 'conflict' && v.conflict?.status === 'open') || (show === 'review' && v.status === 'needs_review')));
    const by = new Map<string, Value[]>();
    for (const v of rows) by.set(v.thing, [...(by.get(v.thing) ?? []), v]);
    return [...by.entries()];
  }, [q, show]);
  return (
    <div className={page.page}>
      <PageHead title="Values" sub={`${values.length} values, one current value for each. Where documents disagree, the higher level wins until you decide.`} />
      <div className={styles.tools}>
        <SearchField aria-label="Search the values" value={q} onChange={setQ} width="size-3400" placeholder="Search the values" />
        <Picker aria-label="Show" selectedKey={show} onSelectionChange={(k) => setShow(k as Show)} width="size-3000">
          <Item key="all">All values</Item>
          <Item key="other">With other stated values</Item>
          <Item key="conflict">With an open conflict</Item>
          <Item key="review">Needing review</Item>
        </Picker>
      </div>
      <div className={styles.table} role="table" aria-label="Values">
        <div className={`${styles.row} ${styles.headRow}`} role="row">
          <div role="columnheader">Value of</div><div role="columnheader">Current value</div><div role="columnheader">Where it comes from</div><div role="columnheader">Other stated values</div><div role="columnheader" />
        </div>
        {groups.map(([thing, rows]) => (
          <section key={thing} aria-label={thing}>
            <h2 className={styles.group}>{thing} <span className={styles.dim}>{rows.length}</span></h2>
            {rows.map((v) => <ValueRow key={v.key} v={v} mine={mine[v.key]} onSet={(value, reason) => setMine({ ...mine, [v.key]: { value, reason } })} />)}
          </section>
        ))}
        {groups.length === 0 && <div className={page.empty}>No value matches.</div>}
      </div>
    </div>
  );
}
