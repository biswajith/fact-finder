import { useState } from 'react';
import { Button, Disclosure, DisclosurePanel, DisclosureTitle, Flex } from '@adobe/react-spectrum';
import { usePatchBid } from '../api/queries';
import type { Bid } from '../api/types';
import { buyerDocs, moved, precedenceStart } from '../lib/intakeView';
import { InlineError } from '../ui/InlineError';
import styles from './PrecedenceOrder.module.css';
import step from './Step.module.css';

function Editor({ bid }: { bid: Bid }) {
  const [order, setOrder] = useState(() => precedenceStart(bid));
  const patch = usePatchBid(bid.bid_id);
  const label = (id: string) => buyerDocs(bid).find((d) => d.doc_id === id)?.label ?? id;
  const save = (precedence: string[] | null) => patch.mutate({ precedence });
  return (
    <div>
      <p className={step.lede}>Set this only when the buyer states which document governs. Otherwise the later issue wins.</p>
      <ol className={styles.order} aria-label="Documents, highest precedence first">
        {order.map((id, i) => (
          <li key={id}>
            <span className={styles.name}>{label(id)}</span>
            <Button variant="secondary" aria-label={`Move ${label(id)} up`} isDisabled={i === 0 || patch.isPending} onPress={() => setOrder(moved(order, i, -1))}>Up</Button>
            <Button variant="secondary" aria-label={`Move ${label(id)} down`} isDisabled={i === order.length - 1 || patch.isPending} onPress={() => setOrder(moved(order, i, 1))}>Down</Button>
          </li>
        ))}
      </ol>
      {patch.isError && <InlineError title="The order could not be saved" error={patch.error} />}
      <Flex gap="size-150" wrap>
        <Button variant="accent" isPending={patch.isPending} onPress={() => save(order)}>Confirm order</Button>
        <Button variant="secondary" isDisabled={patch.isPending || !bid.precedence} onPress={() => save(null)}>Clear (later issue wins)</Button>
      </Flex>
    </div>
  );
}

/** Which buyer document wins when they disagree: the order the buyer states, else the later issue wins. */
export function PrecedenceOrder({ bid }: { bid: Bid }) {
  const docs = buyerDocs(bid).map((d) => d.doc_id).join();
  return (
    <section className={step.card}>
      <Disclosure isQuiet defaultExpanded={!!bid.precedence}>
        <DisclosureTitle>Which document wins{bid.precedence ? ': set' : ''}</DisclosureTitle>
        <DisclosurePanel>
          <Editor key={`${docs}|${(bid.precedence ?? []).join()}`} bid={bid} />
        </DisclosurePanel>
      </Disclosure>
    </section>
  );
}
