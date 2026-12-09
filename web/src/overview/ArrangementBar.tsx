// The bar above the Overview's cards on a bid the assistant laid out: who it is laid out for, the role it is read as, why
// these cards, the standard Overview, what the reader arranged, and what the assistant suggests (never does) from there.
import { ActionButton, Button, Content, Dialog, DialogTrigger, Radio, RadioGroup } from '@adobe/react-spectrum';
import { useAnswerSuggestion, useSetRole, useSetStandard } from '../api/arrangementQueries';
import type { ArrangementSuggestion, OverviewArrangement } from '../api/types';
import { WHY_KIND, barOf, roleName, suggestionAddLabel, suggestionDeclineLabel, whyOf, whyText, type WhyList } from '../lib/arrangementView';
import { Spark } from '../home/Spark';
import { InlineError } from '../ui/InlineError';
import styles from './ArrangementBar.module.css';

/** One line per card: kept, added, from the library or left off, with the card's name first. */
function WhyPopover({ why }: { why: WhyList }) {
  return (
    <Dialog>
      <Content>
        <div className={styles.why}>
          <h3 className={styles.whyTitle}><Spark size={13} />One reason per card</h3>
          <ul className={styles.whyList} aria-label="Why these cards">
            {why.rows.map((r) => {
              const t = whyText(r);
              return <li key={r.key} className={r.kind === 'left_off' ? styles.off : undefined}><span className={styles.kind}>{WHY_KIND[r.kind] ?? r.kind}</span><span><b>{t.lead}</b>{t.rest}</span></li>;
            })}
            {why.byYou.map((c) => <li key={c.key}><span className={styles.kind}>Added by you</span><span><b>{c.title}</b>: you added this card after it was laid out.</span></li>)}
            {why.order && <li className={styles.off}><span className={styles.kind}>Order</span><span>{why.order}</span></li>}
          </ul>
        </div>
      </Content>
    </Dialog>
  );
}

/** A suggestion as a slim banner: what the assistant would add or show, and the reader's answer. */
function Suggestion({ s, busy, onAnswer }: { s: ArrangementSuggestion; busy: boolean; onAnswer: (accept: boolean) => void }) {
  return (
    <div className={styles.banner} role="group" aria-label={`Suggestion: ${s.title}`}>
      <Spark size={14} />
      <span className={styles.grow}>{s.text}</span>
      <Button variant="accent" isDisabled={busy} aria-label={suggestionAddLabel(s)} onPress={() => onAnswer(true)}>{s.kind === 'show' ? 'Show' : 'Add'}</Button>
      <Button variant="secondary" isDisabled={busy} aria-label={suggestionDeclineLabel(s)} onPress={() => onAnswer(false)}>No thanks</Button>
    </div>
  );
}

interface Props { bid: string; arrangement: OverviewArrangement; shown: Parameters<typeof whyOf>[1] }

/** Nothing for a bid the assistant did not lay out. */
export function ArrangementBar({ bid, arrangement, shown }: Props) {
  const role = useSetRole(bid);
  const standard = useSetStandard(bid);
  const answer = useAnswerSuggestion(bid);
  const bar = barOf(arrangement);
  if (!bar.visible) return null;
  const failed = role.error ?? standard.error ?? answer.error;
  return (
    <div className={styles.wrap}>
      <section className={styles.bar} aria-label="How this Overview is laid out">
        <div className={styles.top}>
          <p className={styles.byline}><Spark size={15} />{bar.byline}</p>
          <div className={styles.tools}>
            <RadioGroup label="Read as" orientation="horizontal" value={arrangement.role} isDisabled={bar.roleLocked !== '' || role.isPending}
              onChange={(r) => role.mutate(r)}>
              {arrangement.roles.map((r) => <Radio key={r} value={r}>{roleName(r)}</Radio>)}
            </RadioGroup>
            <DialogTrigger type="popover">
              <ActionButton>Why these cards</ActionButton>
              <WhyPopover why={whyOf(arrangement, shown)} />
            </DialogTrigger>
            <ActionButton isDisabled={standard.isPending} onPress={() => standard.mutate(!arrangement.standard)}>{bar.standardLabel}</ActionButton>
          </div>
        </div>
        {bar.roleLocked && <p className={styles.lock}>{bar.roleLocked}</p>}
      </section>
      {bar.banner && (
        <div className={styles.banner} role="status">
          <Spark size={14} /><span className={styles.grow}>{bar.banner}</span>
          <Button variant="secondary" isDisabled={standard.isPending} onPress={() => standard.mutate(false)}>{bar.wayBack}</Button>
        </div>
      )}
      {!arrangement.standard && arrangement.suggestions.map((s) => (
        <Suggestion key={s.id} s={s} busy={answer.isPending} onAnswer={(accept) => answer.mutate({ id: s.id, accept })} />
      ))}
      {failed && <InlineError title="That did not work" error={failed} />}
    </div>
  );
}
