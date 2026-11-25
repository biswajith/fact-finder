import { AlertDialog, Badge, Button, ContextualHelp, Content, DialogTrigger, Flex, Heading, InlineAlert, Item, LabeledValue, Picker } from '@adobe/react-spectrum';
import { intakePlan } from '../durham';
import { issueOrder, typeInfo } from '../data';
import { useIntake } from '../store';
import { FileBadge } from './DocumentsStep';

const ACCURACY: Record<number, string> = { 1: 'Draft: one reading', 3: 'Standard: three readings vote', 5: 'High: five readings vote' };
const tokens = (n: number) => (n >= 1_000_000 ? `${(n / 1_000_000).toFixed(2)}M` : `${Math.round(n / 1000)}k`);

export function ReviewStep() {
  const { s, go, setVotes, start } = useIntake();
  const docs = issueOrder(s.docs.filter((d) => d.confirmed));
  const left = s.docs.filter((d) => !d.confirmed);
  const unclearCalls = docs.filter((d) => typeInfo(d.type).spoken && !d.speakers.length);
  // The numbers come from POST /plan, captured for the same documents with three readings. The mock does not recompute them
  // for another accuracy: the server would.
  const e = intakePlan.estimate;

  return (
    <div className="grid2">
      <section className="card" aria-labelledby="order-h">
        <h2 id="order-h">Reading order</h2>
        <p className="lede">Issue order decides which document wins, not upload order. A later addendum can replace what the RFP said.</p>
        <ol className="timeline">
          {docs.map((d) => {
            const t = typeInfo(d.type);
            return (
              <li key={d.id}>
                <span className="when">{d.date ?? 'No date'}</span>
                <span className={`pip${t.role === 'change' ? ' chg' : t.role === 'context' ? ' ctx' : ''}`} aria-hidden />
                <div className="min0">
                  <Flex alignItems="center" gap="size-100">
                    <FileBadge format={d.format} />
                    <div className="min0">
                      <div className="ellipsis">{d.name}</div>
                      <div className="muted small">{t.label}{d.number ? ` ${d.number}` : ''} · {t.level}</div>
                    </div>
                  </Flex>
                </div>
                {t.internal ? <Badge variant="purple">Internal</Badge> : <Badge variant="neutral">Buyer</Badge>}
              </li>
            );
          })}
        </ol>
        <Flex gap="size-100" marginTop="size-100">
          <Button variant="secondary" style="outline" onPress={() => go('documents')}>Change documents</Button>
        </Flex>
      </section>

      <div>
        <section className="card" aria-labelledby="cost-h">
          <Flex alignItems="center" gap="size-50">
            <h2 id="cost-h">Before you start</h2>
            <ContextualHelp variant="info">
              <Heading>How the estimate works</Heading>
              <Content>Each unit of text is labelled several times and the readings vote. More readings cost more and agree more often. The server estimates tokens and dollars from this bid's documents; the real figures are in Developer after the read.</Content>
            </ContextualHelp>
          </Flex>
          <p className="lede">Nothing is spent until you start.</p>
          <Flex direction="column" gap="size-200">
            <Picker label="Accuracy" selectedKey={String(s.votes)} onSelectionChange={(k) => setVotes(Number(k))} width="100%">
              <Item key="1">{ACCURACY[1]}</Item>
              <Item key="3">{ACCURACY[3]}</Item>
              <Item key="5">{ACCURACY[5]}</Item>
            </Picker>
            <div className="stats stats2">
              <div className="stat"><div className="v">{intakePlan.total_calls}</div><div className="l">model calls</div></div>
              <div className="stat"><div className="v">${(e.dollars ?? 0).toFixed(2)}</div><div className="l">estimated cost</div></div>
              <div className="stat"><div className="v">{tokens(e.input_tokens)}</div><div className="l">input tokens ({tokens(e.cached_tokens)} cached)</div></div>
              <div className="stat"><div className="v">{tokens(e.output_tokens)}</div><div className="l">output tokens</div></div>
            </div>
            <div className="muted small">Estimated for {e.model}, three readings. Choose another accuracy and the server recalculates.</div>
          </Flex>
        </section>

        {(left.length > 0 || unclearCalls.length > 0) && (
          <InlineAlert variant="notice" marginTop="size-200">
            <Heading>Check before you start</Heading>
            <Content>
              <ul className="tightlist">
                {left.length > 0 && <li>{left.length} unconfirmed {left.length === 1 ? 'document is' : 'documents are'} left out: {left.map((d) => d.name).join(', ')}.</li>}
                {unclearCalls.map((d) => <li key={d.id}>{d.name} has no speakers, so all of it counts as unclear.</li>)}
              </ul>
            </Content>
          </InlineAlert>
        )}

        <section className="card mt16">
          <Flex alignItems="center" gap="size-200">
            <LabeledValue label="Documents" value={docs.length} />
            <LabeledValue label="Accuracy" value={ACCURACY[s.votes].split(':')[0]} />
            <div className="grow" />
            <DialogTrigger>
              <Button variant="accent">Start reading</Button>
              <AlertDialog title="Start reading?" variant="confirmation" primaryActionLabel="Start" cancelLabel="Not yet" onPrimaryAction={start}>
                {docs.length} documents will be read with about {intakePlan.total_calls} model calls, an estimated ${(e.dollars ?? 0).toFixed(2)}. You can leave this page while it runs.
              </AlertDialog>
            </DialogTrigger>
          </Flex>
        </section>
      </div>
    </div>
  );
}
