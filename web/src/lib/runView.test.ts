import { describe, expect, it } from 'vitest';
import type { JobStep } from '../api/types';
import { docState, factsOf, runViewOf } from './runView';

const ev = (doc_no: number, step: string, status: string, detail = ''): JobStep => ({ doc_no, step, status, detail });

describe('a reading job as the run screen shows it', () => {
  it('keeps the latest state of each step, in the order the steps happen', () => {
    const steps = [ev(0, 'plan', 'done', 'reading d1'), ev(1, 'cut', 'running'), ev(1, 'cut', 'done', '12 units'), ev(1, 'extract', 'running')];
    const v = runViewOf({ steps });
    expect(v.docs).toHaveLength(1);
    expect(v.docs[0].tasks.map((t) => [t.step, t.status])).toEqual([['cut', 'done'], ['extract', 'running'], ['save', 'waiting']]);
    expect(v.current?.label).toBe('Label units and build facts');
    expect(v.bid.map((t) => t.status)).toEqual(['waiting', 'waiting', 'waiting', 'waiting', 'waiting', 'waiting']);
  });

  it('shows "link to earlier documents" only for a document the server relates', () => {
    const steps = [ev(1, 'cut', 'done'), ev(2, 'cut', 'done'), ev(2, 'relate', 'running')];
    const v = runViewOf({ steps });
    expect(v.docs.map((d) => d.tasks.length)).toEqual([3, 4]);
  });

  it('counts a reused result as done and works out the progress', () => {
    const steps = [ev(1, 'extract', 'reused', 'stored result'), ev(1, 'cut', 'done'), ev(1, 'save', 'done')];
    const v = runViewOf({ steps });
    expect(v.done).toBe(3);
    expect(v.total).toBe(3 + 6);
    expect(v.percent).toBe(33);
    expect(runViewOf({ steps: [] }).percent).toBe(0);
  });

  it('says how many facts a document gave, once it is done', () => {
    const steps = [ev(1, 'extract', 'done', '12 facts'), ev(2, 'extract', 'running')];
    expect(factsOf({ steps }, 1)).toBe(12);
    expect(factsOf({ steps }, 2)).toBeNull();
    expect(factsOf({ steps }, 3)).toBeNull();
  });

  it('is waiting, running, done or failed for a document', () => {
    const t = (status: string) => ({ key: 'k', docNo: 1, step: 's', label: 'l', status: status as 'done', detail: '' });
    expect(docState([t('waiting')])).toBe('waiting');
    expect(docState([t('done'), t('waiting')])).toBe('running');
    expect(docState([t('done'), t('done')])).toBe('done');
    expect(docState([t('done'), t('failed')])).toBe('failed');
    expect(docState([])).toBe('waiting');
  });
});
