import { Button } from '@adobe/react-spectrum';
import type { CompanyRule } from '../api/types';
import { useRules } from '../api/companyQueries';
import { approverLine, countLine, pickRule } from '../lib/companyView';
import { InlineError } from '../ui/InlineError';
import { useParam } from '../ui/useParam';
import { RuleEditor } from './RuleEditor';
import styles from './CompanyRules.module.css';

function Rows({ rules, shown, choose }: { rules: CompanyRule[]; shown: CompanyRule | null; choose: (id: string) => void }) {
  return (
    <nav className={styles.rows} aria-label="Rules">
      <ul>
        {rules.map((r) => {
          const line = approverLine(r);
          return (
            <li key={r.id}>
              <button type="button" className={`${styles.row} ${r.on ? '' : styles.off}`} aria-current={r.id === shown?.id ? 'true' : undefined} onClick={() => choose(r.id)}>
                <span className={styles.name}>{r.name}</span>
                <span className={`${styles.meta} ${line.unset ? styles.unset : ''}`}>{line.text}{r.on ? '' : ' · off'}</span>
              </button>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

/** A new key remounts the editor when another rule is chosen, and when a save changed the rule (the server may have respelled it). */
const editorKey = (adding: boolean, shown: CompanyRule | null) => (adding || !shown ? 'new' : `${shown.id}:${shown.edited_at}`);

/** A new rule is being written: asked for in the URL, or there is none yet. */
const isNew = (param: string, rules: CompanyRule[] | undefined) => param === 'new' || rules?.length === 0;

/** The company's rules, shared by every bid: a list on the left, the chosen rule's editor on the right (`?rule=r3`, or `?rule=new`). */
export function CompanyRulesPage() {
  const found = useRules();
  const [param, setParam] = useParam('rule');
  const rules = found.data?.rules ?? [];
  const shown = pickRule(rules, param);
  const adding = isNew(param, found.data?.rules);
  return (
    <div className={styles.page}>
      <div className={styles.head}>
        <h1>Company rules</h1>
        <p>The rules every bid must follow. After a bid&apos;s documents are read, the buyer&apos;s terms and our own notes are checked against these, and each rule broken shows on that bid&apos;s Conflicts page with who must approve.</p>
      </div>
      <div className={styles.split}>
        <section className={styles.list} aria-label="Company rules">
          <div className={styles.listHead}>
            <span className={styles.count}>{countLine(rules)}</span>
            <Button UNSAFE_className={styles.add} variant="secondary" onPress={() => setParam('new')}>+ Add rule</Button>
          </div>
          {found.isError && <div className={styles.error}><InlineError title="The rules could not be loaded" error={found.error} /></div>}
          <Rows rules={rules} shown={adding ? null : shown} choose={setParam} />
        </section>
        <section className={styles.pane} aria-label="Rule">
          {found.data && <RuleEditor key={editorKey(adding, shown)} rule={adding ? null : shown} onDone={(id) => setParam(id ?? '')} />}
        </section>
      </div>
    </div>
  );
}
