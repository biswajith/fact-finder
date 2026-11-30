import { useState } from 'react';
import { Button, Content, Flex, Heading, IllustratedMessage, Item, TabList, TabPanels, Tabs, Text } from '@adobe/react-spectrum';
import CheckmarkCircle from '@spectrum-icons/workflow/CheckmarkCircle';
import MagicWand from '@spectrum-icons/workflow/MagicWand';
import UserGroup from '@spectrum-icons/workflow/UserGroup';
import { useLines, usePatchDocument, useSuggestSpeakers } from '../api/queries';
import type { Bid, BidDocument, DocumentPatch, Speaker } from '../api/types';
import { confirmedDocs, isCall } from '../lib/intakeView';
import { acceptAll, changedCount, colourIndex, lineCounts, openCount } from '../lib/speakersView';
import { InlineError } from '../ui/InlineError';
import { PeopleList } from './PeopleList';
import styles from './SpeakersStep.module.css';
import step from './Step.module.css';
import { Transcript } from './Transcript';

function FindSpeakers({ bid, doc }: { bid: Bid; doc: BidDocument }) {
  const suggest = useSuggestSpeakers(bid.bid_id);
  return (
    <div className={step.stack}>
      <p className={step.lede}>No one has been found on this call yet. The model reads the transcript, finds who speaks each line and proposes a side for each person.</p>
      <Button variant="accent" isPending={suggest.isPending} onPress={() => suggest.mutate(doc.no)}><MagicWand /><Text>Find speakers</Text></Button>
      {suggest.isError && <InlineError title="The speakers could not be found" error={suggest.error} />}
    </div>
  );
}

function Footer({ doc, speakers, onConfirm }: { doc: BidDocument; speakers: Speaker[]; onConfirm: () => void }) {
  const open = openCount(speakers);
  const differs = changedCount(speakers);
  const note = open ? `${open} ${open === 1 ? 'person has' : 'people have'} no side yet.` : differs ? `You changed ${differs} suggested ${differs === 1 ? 'side' : 'sides'}.` : 'All sides are set.';
  return (
    <div className={styles.actions}>
      {doc.speakers_confirmed
        ? <Flex alignItems="center" gap="size-100"><CheckmarkCircle color="positive" /><span>Speakers confirmed</span></Flex>
        : <span className={styles.small}>{note}</span>}
      <div className={styles.grow} />
      {!doc.speakers_confirmed && <Button variant="accent" isDisabled={open > 0} onPress={onConfirm}>Confirm speakers</Button>}
    </div>
  );
}

function Call({ bid, doc }: { bid: Bid; doc: BidDocument }) {
  const patch = usePatchDocument(bid.bid_id);
  const lines = useLines(bid.bid_id, doc.no, doc.speakers.length > 0);
  const [hover, setHover] = useState<string | null>(null);
  if (!doc.speakers.length) return <FindSpeakers bid={bid} doc={doc} />;
  const send = (p: DocumentPatch) => patch.mutate({ no: doc.no, patch: p });
  const team = new Set(bid.team.map((t) => t.name));
  const counts = lineCounts(lines.data?.lines ?? []);
  return (
    <>
      <div className={styles.call}>
        <Transcript lines={lines.data?.lines ?? []} colours={colourIndex(doc.speakers)} hover={hover} loading={lines.isPending} error={lines.error} />
        <div>
          <div className={styles.head}>
            <strong>People on the call</strong><span className={styles.small}>{doc.speakers.length}</span>
            <div className={styles.grow} />
            <Button variant="secondary" isQuiet isDisabled={acceptAll(doc.speakers).length === 0} onPress={() => send({ speakers: acceptAll(doc.speakers) })}>
              <MagicWand /><Text>Use all suggestions</Text>
            </Button>
          </div>
          <PeopleList speakers={doc.speakers} team={team} counts={counts} onHover={setHover} onSide={(id, side, actsFor) => send({ speakers: [{ id, side, acts_for: actsFor }] })} />
        </div>
      </div>
      {patch.isError && <InlineError title="That change was not saved" error={patch.error} />}
      <Footer doc={doc} speakers={doc.speakers} onConfirm={() => send({ speakers_confirmed: true })} />
    </>
  );
}

/** Step 3: who speaks in each call, and on which side. */
export function SpeakersStep({ bid }: { bid: Bid }) {
  const calls = confirmedDocs(bid).filter((d) => isCall(bid, d));
  if (!calls.length) {
    return (
      <section className={step.card}>
        <IllustratedMessage>
          <UserGroup size="XXL" />
          <Heading>No calls in this bid</Heading>
          <Content>Speakers only matter for call transcripts. Go on to review.</Content>
        </IllustratedMessage>
      </section>
    );
  }
  return (
    <section className={step.card} aria-labelledby="sp-h">
      <h2 id="sp-h" className={step.h}>Call speakers</h2>
      <p className={step.lede}>
        The model read each call and found who speaks every line. Place each person on a side: what the buyer says counts above what your team says,
        and what an outside adviser says depends on whom they act for.
      </p>
      {calls.length === 1 ? <Call bid={bid} doc={calls[0]} /> : (
        <Tabs aria-label="Calls">
          <TabList>{calls.map((c) => <Item key={c.no}>{`${c.label}${c.speakers_confirmed ? ' ✓' : ''}`}</Item>)}</TabList>
          <TabPanels>{calls.map((c) => <Item key={c.no}><div className={styles.tab}><Call bid={bid} doc={c} /></div></Item>)}</TabPanels>
        </Tabs>
      )}
    </section>
  );
}

