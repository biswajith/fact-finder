import { useEffect, useId, useRef } from 'react';
import { Button, Content, Disclosure, DisclosurePanel, DisclosureTitle, Flex, Heading, IllustratedMessage, ProgressBar, ProgressCircle, StatusLight, ToastQueue } from '@adobe/react-spectrum';
import CheckmarkCircle from '@spectrum-icons/workflow/CheckmarkCircle';
import { useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router';
import { keys } from '../api/queries';
import type { Bid, Job } from '../api/types';
import { typeLabel } from '../lib/intakeView';
import { docState, factsOf, runViewOf, type Task } from '../lib/runView';
import { InlineError } from '../ui/InlineError';
import { FileBadge } from './FileBadge';
import styles from './RunStep.module.css';
import step from './Step.module.css';

function TaskLine({ t }: { t: Task }) {
  const mark = t.status === 'done' ? <CheckmarkCircle size="S" color="positive" aria-label="done" />
    : t.status === 'running' ? <ProgressCircle size="S" isIndeterminate aria-label="running" />
    : <span aria-label={t.status === 'failed' ? 'failed' : 'waiting'} className={styles.waitdot} />;
  return (
    <div className={`${styles.task} ${t.status === 'waiting' ? styles.waiting : ''}`}>
      {mark}
      <span>{t.label}</span>
      <span className={styles.small}>{t.detail}</span>
    </div>
  );
}

const docOf = (bid: Bid, no: number) => bid.documents.find((d) => d.no === no);

function Progress({ bid, job }: { bid: Bid; job: Job }) {
  const view = runViewOf(job);
  return (
    <>
      <section className={step.card} aria-live="polite">
        <h2 className={step.h}>Reading the bid</h2>
        <p className={step.lede}>{view.current ? view.current.label : 'Starting'}</p>
        <ProgressBar label="Overall" value={view.percent} width="100%" />
        <p className={`${styles.small} ${styles.noMargin}`}>You can leave this page. Come back to the bid to see where it stands.</p>
      </section>
      <section className={step.card}>
        {view.docs.map(({ no, tasks }) => {
          const state = docState(tasks);
          const d = docOf(bid, no);
          return (
            <div className={styles.doc} key={no}>
              <Disclosure isQuiet defaultExpanded={state === 'running'}>
                <DisclosureTitle>
                  <Flex alignItems="center" gap="size-150" width="100%">
                    <FileBadge name={d?.file_name ?? ''} />
                    <span className={styles.bold}>{d?.label ?? `Document ${no}`}</span>
                    <div className={styles.grow} />
                    {state === 'done' ? <StatusLight variant="positive">{`${factsOf(job, no) ?? 0} facts`}</StatusLight>
                      : state === 'running' ? <StatusLight variant="info">Reading</StatusLight>
                      : state === 'failed' ? <StatusLight variant="negative">Failed</StatusLight> : <StatusLight variant="neutral">Waiting</StatusLight>}
                  </Flex>
                </DisclosureTitle>
                <DisclosurePanel><div className={styles.tasks}>{tasks.map((t) => <TaskLine key={t.key} t={t} />)}</div></DisclosurePanel>
              </Disclosure>
            </div>
          );
        })}
        <div className={styles.doc}>
          <strong>The whole bid</strong>
          <div className={styles.tasks}>{view.bid.map((t) => <TaskLine key={t.key} t={t} />)}</div>
        </div>
      </section>
    </>
  );
}

function Finished({ bid, job }: { bid: Bid; job: Job }) {
  const navigate = useNavigate();
  const view = runViewOf(job);
  const total = view.docs.reduce((n, d) => n + (factsOf(job, d.no) ?? 0), 0);
  const base = `/bids/${bid.bid_id}`;
  const doneId = useId();
  return (
    <>
      <section className={step.card} aria-labelledby={doneId}>
        <IllustratedMessage>
          <CheckmarkCircle size="XXL" color="positive" />
          <Heading id={doneId}>The fact list is ready</Heading>
          <Content>{job.result ?? `${view.docs.length} documents read.`} Check the conflicts first: they are where the documents disagree.</Content>
        </IllustratedMessage>
        <div className={styles.stats}>
          <div className={styles.stat}><div className={styles.value}>{total}</div><div className={styles.label}>facts</div></div>
          <div className={styles.stat}><div className={styles.value}>{view.docs.length}</div><div className={styles.label}>documents read</div></div>
        </div>
        <div className={styles.actions}>
          <Button variant="secondary" style="outline" onPress={() => navigate('/bids')}>Back to bids</Button>
          <Button variant="secondary" onPress={() => navigate(`${base}/conflicts`)}>Review conflicts</Button>
          <Button variant="accent" onPress={() => navigate(`${base}/facts`)}>Open the fact list</Button>
        </div>
      </section>
      <section className={step.card}>
        <h2 className={step.h}>By document</h2>
        {view.docs.map(({ no }) => {
          const d = docOf(bid, no);
          return (
            <div key={no} className={styles.row}>
              <FileBadge name={d?.file_name ?? ''} />
              <div className={styles.grow}><strong>{d?.label ?? `Document ${no}`}</strong><div className={styles.small}>{d ? typeLabel(bid, d.playbook) : ''}</div></div>
              <span>{factsOf(job, no) ?? 0} facts</span>
            </div>
          );
        })}
      </section>
    </>
  );
}

/** What the job reports, until it ends: then its result, or why it failed. A finished job is announced once, as a toast. */
function useAnnounce(bidId: string, job: Job | undefined): void {
  const qc = useQueryClient();
  const told = useRef(false);
  useEffect(() => {
    if (!job || told.current || job.status === 'running') return;
    told.current = true;
    void qc.invalidateQueries({ queryKey: keys.bid(bidId) });
    void qc.invalidateQueries({ queryKey: keys.bids });
    if (job.status === 'done') ToastQueue.positive('Extraction finished: the fact list is ready', { timeout: 6000 });
  }, [job, bidId, qc]);
}

/** Step 5: the reading, as the server reports it. */
export function RunStep({ bid, job, error, onBack }: { bid: Bid; job: Job | undefined; error: unknown; onBack: () => void }) {
  useAnnounce(bid.bid_id, job);
  if (error) return <InlineError title="The reading cannot be followed" error={error} />;
  if (!job) return <div className={step.card}><ProgressCircle isIndeterminate aria-label="Starting" /></div>;
  if (job.status === 'failed') {
    return (
      <div className={step.stack}>
        <InlineError title="The reading failed" error={new Error(job.error ?? 'No reason was given.')} />
        <Button variant="secondary" onPress={onBack}>Back to review</Button>
      </div>
    );
  }
  return <div className={step.stack}>{job.status === 'done' ? <Finished bid={bid} job={job} /> : <Progress bid={bid} job={job} />}</div>;
}
