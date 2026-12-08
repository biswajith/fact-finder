// The lines the outline tool says while it works, drawn as its numbered steps. A step's head ("Step 2 of 6: Finding the parts of the
// response") opens a step; every other line is a plain line of the step it arrives in. The parts and items themselves come as build
// events (outlineBuild.ts), not as lines.

/** Lines that arrived together: before any head, or under one step. */
export interface LineGroup { lines: string[] }

export interface OutlineStep extends LineGroup { k: number; n: number; name: string; state: 'done' | 'current' }

export interface OutlineProgress {
  /** Lines before the first head: all of them when the run says no heads (a change or an answer). */
  before: LineGroup;
  steps: OutlineStep[];
  /** The steps not reached yet, as their numbers, while the tool runs and a head said how many there are. */
  ahead: { k: number; n: number }[];
}

const STEP = /^Step (\d+) of (\d+): (.+)$/;

/** The steps of a run from its lines. `running` is whether the tool still works: then the last step is the current one. */
export function outlineProgress(texts: string[], running: boolean): OutlineProgress {
  const before: LineGroup = { lines: [] };
  const steps: OutlineStep[] = [];
  for (const raw of texts) {
    const text = raw.trim();
    const step = STEP.exec(text);
    if (step) steps.push({ lines: [], k: Number(step[1]), n: Number(step[2]), name: step[3].trim(), state: 'done' });
    else if (text) (steps[steps.length - 1] ?? before).lines.push(text);
  }
  const last = steps[steps.length - 1];
  if (last && running) last.state = 'current';
  const ahead = last && running ? Array.from({ length: Math.max(0, last.n - last.k) }, (_, i) => ({ k: last.k + i + 1, n: last.n })) : [];
  return { before, steps, ahead };
}
