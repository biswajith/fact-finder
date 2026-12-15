// A reading job as the run screen shows it: the steps of each document and of the whole bid, which are done, and how far
// along it is. The server reports events; the screen needs the latest state of each step, in the order they happen.
import type { Job, JobStep } from '../api/types';

type TaskStatus = 'waiting' | 'running' | 'done' | 'failed';
export interface Task { key: string; docNo: number; step: string; label: string; status: TaskStatus; detail: string }

const DOC_STEPS: [string, string][] = [
  ['cut', 'Read'], ['extract', 'Label units and build facts'], ['relate', 'Link to earlier documents'], ['save', 'Save'],
];
const BID_STEPS: [string, string][] = [
  ['group', 'Group repeated points'], ['pairs', 'Check facts that disagree'], ['rules', 'Check our plans against the buyer\'s rules'], ['policy', 'Company rules'], ['build', 'Build the fact list'], ['suggest', 'Suggest answers to conflicts'], ['summaries', 'Lay out the Overview'],
];

const STATUS: Record<string, TaskStatus> = { running: 'running', done: 'done', reused: 'done', failed: 'failed' };
const statusOf = (s: string | undefined): TaskStatus => (s ? STATUS[s] ?? 'waiting' : 'waiting');

/** The latest event for each (document, step). */
function latest(steps: JobStep[]): Map<string, JobStep> {
  const out = new Map<string, JobStep>();
  for (const s of steps) out.set(`${s.doc_no}:${s.step}`, s);
  return out;
}

/** The documents the job reports on, in the order they first appear. */
function docNosOf(steps: JobStep[]): number[] {
  return [...new Set(steps.filter((s) => s.doc_no > 0).map((s) => s.doc_no))];
}

function tasksFor(docNo: number, list: [string, string][], seen: Map<string, JobStep>): Task[] {
  return list.flatMap(([step, label]) => {
    const got = seen.get(`${docNo}:${step}`);
    // "Link to earlier documents" is only part of the work for a document the server relates; show it only once reported
    if (step === 'relate' && !got) return [];
    return [{ key: `${docNo}:${step}`, docNo, step, label, status: statusOf(got?.status), detail: got?.detail ?? '' }];
  });
}

interface RunView { docs: { no: number; tasks: Task[] }[]; bid: Task[]; done: number; total: number; percent: number; current: Task | null }

export function runViewOf(job: Pick<Job, 'steps'>): RunView {
  const seen = latest(job.steps);
  const docs = docNosOf(job.steps).map((no) => ({ no, tasks: tasksFor(no, DOC_STEPS, seen) }));
  const bid = tasksFor(0, BID_STEPS, seen);
  const all = [...docs.flatMap((d) => d.tasks), ...bid];
  const done = all.filter((t) => t.status === 'done').length;
  return { docs, bid, done, total: all.length, percent: all.length ? Math.round((done / all.length) * 100) : 0, current: all.find((t) => t.status === 'running') ?? null };
}

/** How many facts a document produced, from its "extract" step ("12 facts"); null until it is done. */
export function factsOf(job: Pick<Job, 'steps'>, docNo: number): number | null {
  const got = latest(job.steps).get(`${docNo}:extract`);
  const n = got && got.status === 'done' ? Number.parseInt(got.detail, 10) : Number.NaN;
  return Number.isNaN(n) ? null : n;
}

type DocState = 'waiting' | 'running' | 'done' | 'failed';
export function docState(tasks: Task[]): DocState {
  if (tasks.some((t) => t.status === 'failed')) return 'failed';
  if (tasks.length > 0 && tasks.every((t) => t.status === 'done')) return 'done';
  return tasks.some((t) => t.status === 'running' || t.status === 'done') ? 'running' : 'waiting';
}
