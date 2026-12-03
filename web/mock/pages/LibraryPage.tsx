import { useState } from 'react';
import { Button, DialogContainer } from '@adobe/react-spectrum';
import { Link } from '../router';
import { Chip } from '../ui/Chip';
import page from '../ui/Page.module.css';
import { PageHead } from '../ui/PageHead';
import { EditDialog } from '../widgets/DefineDialog';
import { BUILTINS, REFRESH, scopeText, select, shapeLabel, type WidgetDef } from '../widgets/model';
import { useWidgets } from '../widgets/store';
import styles from './LibraryPage.module.css';

function Row({ d, onEdit }: { d: WidgetDef; onEdit: (id: string) => void }) {
  const w = useWidgets();
  const on = w.shown(d.id);
  return (
    <tr>
      <td><div className={styles.title}>{d.title}</div><div className={styles.about}>{d.about}</div></td>
      <td><Chip tone="neutral">{shapeLabel(d.shape)}</Chip></td>
      <td className={styles.small}>{d.shape === 'tiles' ? 'Counted by code' : scopeText(d.scope)}</td>
      <td className={styles.small}>{REFRESH.find((r) => r.key === d.refresh)?.label}</td>
      <td className={styles.small}>{d.shape === 'tiles' ? '—' : `${select(d.scope).length} facts`}{on ? ' · shown' : ''}</td>
      <td className={styles.small}>{d.made}{d.version > 1 ? ` · version ${d.version}` : ''}</td>
      <td className={styles.btns}>
        {d.origin !== 'builtin' && !on && <Button variant="secondary" onPress={() => w.add(d.id)}>Add to Durham</Button>}
        <Button variant="secondary" style="outline" onPress={() => onEdit(d.id)}>{d.origin === 'builtin' ? 'View' : 'Edit'}</Button>
        {d.origin === 'library' && <Button variant="negative" style="outline" onPress={() => w.deleteDef(d.id)}>Delete</Button>}
      </td>
    </tr>
  );
}

function Table({ defs, onEdit }: { defs: WidgetDef[]; onEdit: (id: string) => void }) {
  return (
    <div className={page.card}>
      <table className={styles.table}>
        <thead><tr><th>Widget</th><th>Drawn as</th><th>Facts</th><th>Written</th><th>On Durham</th><th>From</th><th><span className={styles.sr}>Actions</span></th></tr></thead>
        <tbody>{defs.map((d) => <Row key={d.id} d={d} onEdit={onEdit} />)}</tbody>
      </table>
    </div>
  );
}

/** The widgets every bid can use: the built-ins, and those the team saved. */
export function LibraryPage() {
  const w = useWidgets();
  const [edit, setEdit] = useState('');
  return (
    <div className={page.page}>
      <PageHead title="Widget library" sub={<>Widgets any bid can add to its Overview. Each is written again from that bid’s own facts. <Link to="/bids/durham/board" className={styles.inline}>Back to Durham’s Overview</Link></>} />
      <h2 className={styles.h2}>Saved by the team ({w.s.library.length})</h2>
      {w.s.library.length ? <Table defs={w.s.library} onEdit={setEdit} /> : <div className={page.empty}>Nothing saved yet. Save a widget from a bid’s Overview or from the chat.</div>}
      <h2 className={styles.h2}>Built in ({BUILTINS.length})</h2>
      <p className={styles.note}>The same on every bid and never edited, so every bid has the same Overview to start from. Copy one from a bid to change it.</p>
      <Table defs={BUILTINS} onEdit={setEdit} />
      {w.s.bidDefs.length > 0 && (
        <>
          <h2 className={styles.h2}>Only on Durham ({w.s.bidDefs.length})</h2>
          <Table defs={w.s.bidDefs} onEdit={setEdit} />
        </>
      )}
      <DialogContainer onDismiss={() => setEdit('')}>
        {edit && <EditDialog id={edit} close={() => setEdit('')} onCopied={() => setEdit('')} />}
      </DialogContainer>
    </div>
  );
}
