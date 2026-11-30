import { Button, Content, Disclosure, DisclosurePanel, DisclosureTitle, Flex, Heading, IllustratedMessage, ProgressBar, ProgressCircle, StatusLight, ToastQueue } from '@adobe/react-spectrum';
import CheckmarkCircle from '@spectrum-icons/workflow/CheckmarkCircle';
import { issueOrder, typeInfo } from '../data';
import { useRoute } from '../router';
import { useIntake, type Task } from '../store';
import { FileBadge } from './DocumentsStep';

function TaskLine({ t }: { t: Task }) {
  return (
    <div className={`task ${t.status}`}>
      {t.status === 'done' ? <CheckmarkCircle size="S" color="positive" aria-label="done" />
        : t.status === 'running' ? <ProgressCircle size="S" isIndeterminate aria-label="running" />
        : <span aria-label="waiting" className="waitdot" />}
      <span>{t.label}</span>
      <span className="muted small" />
    </div>
  );
}

export function RunStep() {
  const { s } = useIntake();
  const { go } = useRoute();
  const run = s.run;
  if (!run) return null;
  const total = run.tasks.reduce((n, t) => n + t.total, 0);
  const done = run.tasks.reduce((n, t) => n + (t.total - t.left), 0);
  const pct = Math.round((done / total) * 100);
  const docs = issueOrder(s.docs.filter((d) => d.confirmed));
  const bidTasks = run.tasks.filter((t) => !t.docId);
  const facts = Object.values(run.facts).reduce((n, f) => n + f, 0);

  if (run.done) {
    return (
      <>
        <section className="card">
          <IllustratedMessage>
            <CheckmarkCircle size="XXL" color="positive" />
            <Heading>The fact list is ready</Heading>
            <Content>{docs.length} documents read. Check the conflicts first: they are where the documents disagree.</Content>
          </IllustratedMessage>
          <div className="stats stats3 mt24">
            <div className="stat"><div className="v">{facts}</div><div className="l">facts</div></div>
            <div className="stat"><div className="v">{docs.length}</div><div className="l">documents read</div></div>
          </div>
          <Flex gap="size-150" justifyContent="center" marginTop="size-300">
            <Button variant="secondary" style="outline" onPress={() => go('/')}>Back to bids</Button>
            <Button variant="secondary" onPress={() => { ToastQueue.neutral('The mock opens Durham, which has real results', { timeout: 3000 }); go('/bids/durham/conflicts'); }}>Review conflicts</Button>
            <Button variant="accent" onPress={() => { ToastQueue.neutral('The mock opens Durham, which has real results', { timeout: 3000 }); go('/bids/durham/facts'); }}>Open the fact list</Button>
          </Flex>
        </section>
        <section className="card">
          <h2>By document</h2>
          {docs.map((d) => (
            <Flex key={d.id} alignItems="center" gap="size-150" UNSAFE_className="docrow">
              <FileBadge format={d.format} />
              <div className="grow0"><strong>{d.name}</strong><div className="muted small">{typeInfo(d.type).label}</div></div>
              <span>{run.facts[d.id] ?? 0} facts</span>
            </Flex>
          ))}
        </section>
      </>
    );
  }

  const running = run.tasks.find((t) => t.status === 'running');
  return (
    <>
      <section className="card" aria-live="polite">
        <h2>Reading the bid</h2>
        <p className="lede">{running ? `${running.label}${running.docId ? ` · ${s.docs.find((d) => d.id === running.docId)?.name}` : ''}` : 'Starting'}</p>
        <ProgressBar label="Overall" value={pct} width="100%" />
        <p className="muted small mb0">You can leave this page. The bid shows its progress in the Bids list.</p>
      </section>
      <section className="card">
        {docs.map((d) => {
          const tasks = run.tasks.filter((t) => t.docId === d.id);
          const state = tasks.every((t) => t.status === 'done') ? 'done' : tasks.some((t) => t.status !== 'waiting') ? 'running' : 'waiting';
          return (
            <div className="docrun" key={d.id}>
              <Disclosure isExpanded={state === 'running' ? true : undefined} defaultExpanded={false} isQuiet>
                <DisclosureTitle>
                  <Flex alignItems="center" gap="size-150" width="100%">
                    <FileBadge format={d.format} />
                    <span className="bold">{d.name}</span>
                    <div className="grow" />
                    {state === 'done' ? <StatusLight variant="positive">{`${run.facts[d.id] ?? 0} facts`}</StatusLight>
                      : state === 'running' ? <StatusLight variant="info">Reading</StatusLight> : <StatusLight variant="neutral">Waiting</StatusLight>}
                  </Flex>
                </DisclosureTitle>
                <DisclosurePanel>
                  <div className="tasks">{tasks.map((t) => <TaskLine key={t.id} t={t} />)}</div>
                </DisclosurePanel>
              </Disclosure>
            </div>
          );
        })}
        <div className="docrun">
          <strong>The whole bid</strong>
          <div className="tasks">{bidTasks.map((t) => <TaskLine key={t.id} t={t} />)}</div>
        </div>
      </section>
    </>
  );
}
