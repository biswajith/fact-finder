import { AlertDialog, Badge, Button, ContextualHelp, Content, DialogTrigger, Flex, Heading, InlineAlert, Item, LabeledValue, Picker, ProgressCircle } from '@adobe/react-spectrum';
import { usePlan } from '../api/queries';
import type { Bid } from '../api/types';
import {
  ACCURACY, ACCURACY_SHORT, dollars, inIssueOrder, isCall, isInternal, levelWords, playbookOf, showPrecedence, tokens, typeLabel,
} from '../lib/intakeView';
import { InlineError } from '../ui/InlineError';
import { FileBadge } from './FileBadge';
import { PrecedenceOrder } from './PrecedenceOrder';
import styles from './ReviewStep.module.css';
import step from './Step.module.css';

function Order({ bid, onChange }: { bid: Bid; onChange: () => void }) {
  return (
    <section className={step.card} aria-labelledby="order-h">
      <h2 id="order-h" className={step.h}>Reading order</h2>
      <p className={step.lede}>Issue order decides which document wins, not upload order. A later addendum can replace what the RFP said.</p>
      <ol className={styles.timeline}>
        {inIssueOrder(bid).map((d) => {
          const pb = playbookOf(bid, d.playbook);
          const kind = pb?.role === 'change' ? styles.change : pb?.role === 'context' ? styles.context : '';
          return (
            <li key={d.no}>
              <span className={styles.when}>{d.issue_date ?? 'No date'}</span>
              <span className={`${styles.pip} ${kind}`} aria-hidden />
              <div className={styles.min0}>
                <div className={styles.entry}>
                  <FileBadge name={d.file_name} />
                  <div className={styles.min0}>
                    <div className={styles.ellipsis}>{d.label}</div>
                    <div className={styles.small}>{typeLabel(bid, d.playbook)}{d.issue_number ? ` ${d.issue_number}` : ''} · {levelWords(pb)}</div>
                  </div>
                </div>
              </div>
              {isInternal(pb) ? <Badge variant="purple">Internal</Badge> : <Badge variant="neutral">Buyer</Badge>}
            </li>
          );
        })}
      </ol>
      <Button variant="secondary" style="outline" onPress={onChange}>Change documents</Button>
    </section>
  );
}

function Estimate({ bid, votes, onVotes }: { bid: Bid; votes: number; onVotes: (v: number) => void }) {
  const plan = usePlan(bid.bid_id, votes, true);
  const e = plan.data?.estimate;
  return (
    <section className={step.card} aria-labelledby="cost-h">
      <Flex alignItems="center" gap="size-50">
        <h2 id="cost-h" className={step.h}>Before you start</h2>
        <ContextualHelp variant="info">
          <Heading>How the estimate works</Heading>
          <Content>Each unit of text is labelled several times and the readings vote. More readings cost more and agree more often. The server estimates tokens and dollars from this bid's documents; the real figures are in Developer after the read.</Content>
        </ContextualHelp>
      </Flex>
      <p className={step.lede}>Nothing is spent until you start.</p>
      <Flex direction="column" gap="size-200">
        <Picker label="Accuracy" selectedKey={String(votes)} onSelectionChange={(k) => onVotes(Number(k))} width="100%">
          {Object.entries(ACCURACY).map(([n, label]) => <Item key={n}>{label}</Item>)}
        </Picker>
        {plan.isError && <InlineError title="The estimate could not be made" error={plan.error} />}
        {plan.isPending && <ProgressCircle isIndeterminate aria-label="Estimating" />}
        {plan.data && e && (
          <>
            <div className={styles.stats}>
              <div className={styles.stat}><div className={styles.value}>{plan.data.total_calls}</div><div className={styles.label}>model calls</div></div>
              <div className={styles.stat}><div className={styles.value}>{dollars(e.dollars)}</div><div className={styles.label}>estimated cost</div></div>
              <div className={styles.stat}><div className={styles.value}>{tokens(e.input_tokens)}</div><div className={styles.label}>input tokens ({tokens(e.cached_tokens)} cached)</div></div>
              <div className={styles.stat}><div className={styles.value}>{tokens(e.output_tokens)}</div><div className={styles.label}>output tokens</div></div>
            </div>
            <div className={styles.small}>Estimated for {e.model}, {ACCURACY_SHORT(votes).toLowerCase()}. Choose another accuracy and the server recalculates.</div>
          </>
        )}
      </Flex>
    </section>
  );
}

function Warnings({ bid }: { bid: Bid }) {
  const left = bid.documents.filter((d) => !d.confirmed);
  const unclear = inIssueOrder(bid).filter((d) => isCall(bid, d) && d.speakers.length === 0);
  if (!left.length && !unclear.length) return null;
  return (
    <InlineAlert variant="notice">
      <Heading>Check before you start</Heading>
      <Content>
        <ul className={styles.tight}>
          {left.length > 0 && <li>{left.length} unconfirmed {left.length === 1 ? 'document is' : 'documents are'} left out: {left.map((d) => d.label).join(', ')}.</li>}
          {unclear.map((d) => <li key={d.no}>{d.label} has no speakers, so all of it counts as unclear.</li>)}
        </ul>
      </Content>
    </InlineAlert>
  );
}

interface Props {
  bid: Bid;
  votes: number;
  onVotes: (v: number) => void;
  onBack: () => void;
  onStart: () => void;
  starting: boolean;
  error: unknown;
}

/** Step 4: the order the documents are read in, what it will cost, and the one button that spends it. */
export function ReviewStep({ bid, votes, onVotes, onBack, onStart, starting, error }: Props) {
  const plan = usePlan(bid.bid_id, votes, true);
  const docs = inIssueOrder(bid);
  return (
    <div className={styles.grid}>
      <div className={step.stack}>
        <Order bid={bid} onChange={onBack} />
        {showPrecedence(bid) && <PrecedenceOrder bid={bid} />}
      </div>
      <div className={step.stack}>
        <Estimate bid={bid} votes={votes} onVotes={onVotes} />
        <Warnings bid={bid} />
        {error ? <InlineError title="Reading could not start" error={error} /> : null}
        <section className={step.card}>
          <Flex alignItems="center" gap="size-200">
            <LabeledValue label="Documents" value={docs.length} />
            <LabeledValue label="Accuracy" value={ACCURACY_SHORT(votes)} />
            <div className={styles.grow} />
            <DialogTrigger>
              <Button variant="accent" isPending={starting} isDisabled={!plan.data}>Start reading</Button>
              <AlertDialog title="Start reading?" variant="confirmation" primaryActionLabel="Start" cancelLabel="Not yet" onPrimaryAction={onStart}>
                {docs.length} documents will be read with about {plan.data?.total_calls ?? 0} model calls, an estimated {dollars(plan.data?.estimate.dollars)}. You can leave this page while it runs.
              </AlertDialog>
            </DialogTrigger>
          </Flex>
        </section>
      </div>
    </div>
  );
}
