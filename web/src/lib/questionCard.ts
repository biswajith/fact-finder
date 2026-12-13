/** One choice of a question card: `detail` is the line under the label; `off` switches this row off alone. */
export interface QuestionOption { id: string; label: string; detail?: string; off?: boolean }

/** A line that explains a question, under it. */
export interface QuestionLine { label: string; text: string }
