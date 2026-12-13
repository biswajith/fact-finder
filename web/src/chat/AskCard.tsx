import { QuestionCard } from '../ui/QuestionCard';

/** What the card draws of a question: the words, the lines that explain it (`about`, optional, each a label and its text), and
 * the options (`detail` is optional). */
export interface Asked { question: string; about?: { label: string; text: string }[]; options: { id: string; label: string; detail?: string }[] }

/** What the chat does with a card: whether it can still be answered, the option the next message picked, and the two ways to answer. */
export interface AskActions {
  live: boolean;
  /** The id of the option the customer picked, or null when they typed an answer or none yet. */
  picked: string | null;
  onPick: (option: Asked['options'][number]) => void;
  /** "Something else": the customer's own answer, sent as their message. */
  onOther: (text: string) => void;
}

/** The question a reply ends with, as the shared question card: its options, and "Something else". */
export function AskCard({ ask, actions }: { ask: Asked; actions: AskActions }) {
  return <QuestionCard tag="Question" question={ask.question} about={ask.about} options={ask.options} live={actions.live} picked={actions.picked} onPick={actions.onPick} onOther={actions.onOther} />;
}
