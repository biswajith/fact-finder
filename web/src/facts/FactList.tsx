import { Button } from '@adobe/react-spectrum';
import { Link } from 'react-router';
import { useCategoryNames } from '../api/queries';
import { useUngroup } from '../api/factQueries';
import type { Fact, FactItem } from '../api/types';
import { categoryName, isReplaced, labelOf, pageText } from '../lib/factsView';
import { Chip, FlagChips, LevelChip, StatusChip } from '../ui/Chip';
import { InlineError } from '../ui/InlineError';
import styles from './FactList.module.css';

interface RowProps { f: Fact; to: string; open: boolean; labels: Map<number, string>; names: Record<string, string>; nested?: boolean }

/** The key's current value, when it is no longer the one this fact states (DECISIONS 8.3). */
function NowChips({ f }: { f: Fact }) {
  if (!f.value_now) return null;
  return (
    <span className={styles.now} title={`The current value of ${f.value_now.key}; this fact states ${f.value ?? 'another value'}`}>
      <Chip tone="info">Now {f.value_now.value}</Chip><StatusChip status={f.value_now.status} />
    </span>
  );
}

function FactRow({ f, to, open, labels, names, nested }: RowProps) {
  const first = f.citations[0];
  const where = [first && labelOf(labels, first.doc_no), pageText(first)].filter(Boolean).join(', ');
  const classes = [styles.row, open && styles.open, nested && styles.nested, isReplaced(f) && styles.replaced].filter(Boolean).join(' ');
  return (
    <Link to={to} className={classes} aria-current={open ? 'true' : undefined}>
      <LevelChip level={f.level} />
      <span className={styles.body}>
        <span className={styles.text}>{f.text}</span>
        <NowChips f={f} />
        <span className={styles.meta}>
          {categoryName(names, f.category)}{where && ` · ${where}`}
          {f.citations.some((c) => c.visibility === 'internal') && <Chip tone="internal">Internal</Chip>}
        </span>
      </span>
      <span className={styles.tags}>
        <StatusChip status={f.status} />
        <FlagChips flags={f.flags} skip={['post-award']} />
        {f.post_award && <Chip tone="info">After award</Chip>}
        {f.deleted && <Chip tone="bad">Deleted</Chip>}
      </span>
    </Link>
  );
}

interface ItemProps { bid: string; item: FactItem; hrefFor: (id: string) => string; openId: string; labels: Map<number, string>; names: Record<string, string> }

/** A point stated in several places, or a list of points, with its statements under one heading; a single fact is a row. */
function ItemBlock({ bid, item, hrefFor, openId, labels, names }: ItemProps) {
  const ungroup = useUngroup(bid);
  const [only] = item.facts;
  if (item.facts.length === 1) return <FactRow f={only} to={hrefFor(only.fact_id)} open={openId === only.fact_id} labels={labels} names={names} />;
  const head = item.kind === 'same' ? `Stated in ${item.facts.length} places` : `A list of ${item.facts.length}`;
  return (
    <div className={styles.group}>
      <div className={styles.groupHead}>
        <span>{head}: {item.title}</span>
        {item.kind === 'same' && only.group_id && (
          <Button variant="secondary" isQuiet isDisabled={ungroup.isPending} onPress={() => ungroup.mutate(only.group_id)} aria-label={`Ungroup: ${item.title}`}>Ungroup</Button>
        )}
      </div>
      {ungroup.isError && <InlineError title="Could not ungroup" error={ungroup.error} />}
      {item.facts.map((f) => <FactRow key={f.fact_id} f={f} to={hrefFor(f.fact_id)} open={openId === f.fact_id} labels={labels} names={names} nested />)}
    </div>
  );
}

interface ListProps { bid: string; items: FactItem[]; more: boolean; onMore: () => void; hrefFor: (id: string) => string; openId: string; labels: Map<number, string> }

export function FactList({ bid, items, more, onMore, hrefFor, openId, labels }: ListProps) {
  const names = useCategoryNames();
  return (
    <div className={styles.list}>
      {items.map((it) => <ItemBlock key={it.facts[0].fact_id} bid={bid} item={it} hrefFor={hrefFor} openId={openId} labels={labels} names={names} />)}
      {items.length === 0 && <div className={styles.none}>No fact matches these filters.</div>}
      {more && <div className={styles.more}><Button variant="secondary" onPress={onMore}>Show 60 more</Button></div>}
    </div>
  );
}
