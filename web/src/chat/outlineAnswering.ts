import { createContext, useContext } from 'react';
import type { OutlineChoice } from '../lib/chatEvents';

/** What the chat lets an outline card do with its open questions: whether a click can be sent now, and the two ways to answer. */
export interface OutlineAnswering {
  /** False while a turn runs or the chat has no key. */
  live: boolean;
  /** Sends the option's label as the message, with the choice. */
  onPick: (label: string, choice: OutlineChoice) => void;
  /** "Something else": the customer's own words, sent as their message. */
  onOther: (text: string) => void;
}

/** Given by the chat panel; an outline drawn anywhere else has no way to answer and shows its questions as text. */
export const OutlineAnsweringContext = createContext<OutlineAnswering | null>(null);
export const useOutlineAnswering = (): OutlineAnswering | null => useContext(OutlineAnsweringContext);
