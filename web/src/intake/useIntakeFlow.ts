import { useEffect, useReducer } from 'react';
import { isGone, useJob, useLabels, useStart } from '../api/queries';
import type { Bid } from '../api/types';
import { firstStep, nextStep, type StepKey, type WizardInput } from '../lib/intakeView';
import { rememberJob, rememberedJob, startWizard, wizardReducer } from '../lib/wizard';
import { useDetailsForm } from './useDetailsForm';
import { useUploads } from './useUploads';

/** Everything the intake page keeps: the open step, the details being typed, the files going up and the job once reading starts. */
export function useIntakeFlow(bid: Bid) {
  const [w, dispatch] = useReducer(wizardReducer, bid.bid_id, (id) => startWizard(firstStep(bid, rememberedJob(id)), rememberedJob(id)));
  const form = useDetailsForm(bid);
  const uploads = useUploads(bid.bid_id, useLabels().data?.accepted ?? []);
  const job = useJob(w.jobId);
  const start = useStart(bid.bid_id);
  useEffect(() => rememberJob(bid.bid_id, w.jobId), [bid.bid_id, w.jobId]);
  const gone = isGone(job.error);
  useEffect(() => {
    if (gone) dispatch({ type: 'lost', step: firstStep(bid, null) }); // the server no longer knows the job: forget it
  }, [gone, bid]);

  const input: WizardInput = {
    step: w.step, bid, name: form.values.name, customer: form.values.customer, uploads: uploads.items,
    started: w.jobId !== null, finished: job.data?.status === 'done',
  };
  const go = (to: StepKey) => {
    dispatch({ type: 'go', step: to });
    document.getElementById('main')?.scrollTo({ top: 0 });
  };
  const next = () => {
    const open = (): void => go(nextStep(bid, w.step));
    if (w.step === 'details') void form.save().then(open, () => undefined);
    else open();
  };
  const begin = () => start.mutate(w.votes, { onSuccess: (r) => dispatch({ type: 'started', jobId: r.job_id }) });
  return { w, input, form, uploads, job, start, go, next, begin, setVotes: (votes: number) => dispatch({ type: 'votes', votes }) };
}

export type IntakeFlow = ReturnType<typeof useIntakeFlow>;
