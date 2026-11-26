import { Breadcrumbs, Item } from '@adobe/react-spectrum';
import { useNavigate } from 'react-router';
import { railOf } from '../lib/intakeView';
import { useCurrentBid } from '../shell/useCurrentBid';
import { DetailsStep } from './DetailsStep';
import { DocumentsStep } from './DocumentsStep';
import { IntakeFooter } from './IntakeFooter';
import styles from './IntakePage.module.css';
import { Rail } from './Rail';
import { ReviewStep } from './ReviewStep';
import { RunStep } from './RunStep';
import { SpeakersStep } from './SpeakersStep';
import { useIntakeFlow, type IntakeFlow } from './useIntakeFlow';

function StepBody({ flow }: { flow: IntakeFlow }) {
  const { w, input } = flow;
  switch (w.step) {
    case 'details': return <DetailsStep form={flow.form} />;
    case 'documents': return <DocumentsStep bid={input.bid} uploads={flow.uploads} />;
    case 'speakers': return <SpeakersStep bid={input.bid} />;
    case 'review':
      return <ReviewStep bid={input.bid} votes={w.votes} onVotes={flow.setVotes} onBack={() => flow.go('documents')} onStart={flow.begin} starting={flow.start.isPending} error={flow.start.error} />;
    case 'run': return <RunStep bid={input.bid} job={flow.job.data} error={flow.job.error} onBack={() => flow.go('review')} />;
  }
}

/** The intake: the five steps that take a bid from its details to a fact list. */
export function IntakePage() {
  const bid = useCurrentBid();
  const navigate = useNavigate();
  const flow = useIntakeFlow(bid);
  const { values } = flow.form;
  const title = values.name.trim() || bid.name;
  const sub = [values.customer, values.due && `Due ${values.due}`].filter(Boolean).join(' · ');
  return (
    <div className={styles.page}>
      <Breadcrumbs onAction={(k) => k === 'bids' && navigate('/')}>
        <Item key="bids">Bids</Item>
        <Item key="bid">{title}</Item>
      </Breadcrumbs>
      <div className={styles.head}>
        <div>
          <h1 className={styles.title}>{title}</h1>
          <div className={styles.sub}>{sub || 'Set up a bid: its details, its documents, then read them into one fact list.'}</div>
        </div>
      </div>
      <div className={styles.wizard}>
        <Rail steps={railOf(flow.input)} onGo={flow.go} />
        <div><StepBody flow={flow} /></div>
      </div>
      {flow.w.step !== 'run' && flow.w.step !== 'review' && <IntakeFooter flow={flow} />}
    </div>
  );
}
