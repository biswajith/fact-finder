// The dialog that adds a card or edits one: a title and a prompt. A system card's title is read-only and its prompt is the bid's own
// wording (with a way back to the app's); an added card's title and prompt are the reader's, and it can be deleted. Saving asks the
// server to write the card again; the page shows it being written.
import { Button, ButtonGroup, Content, Dialog, Divider, Heading, TextArea, TextField } from '@adobe/react-spectrum';
import { useState } from 'react';
import { useAddCard, useDeleteCard, useEditCard, useResetCard } from '../api/cardQueries';
import type { Card } from '../api/types';
import { dialogShape, formProblem, newBody, patchBody, startForm } from '../lib/cardsView';
import { InlineError } from '../ui/InlineError';
import styles from './CardDialog.module.css';

interface Props { bid: string; card: Card | null; close: () => void; onAdded: (id: string) => void }

/** The dialog's four requests, each closing the dialog when it succeeds, and whether one is going and what failed. */
function useDialogRequests(bid: string, close: () => void, onAdded: (id: string) => void) {
  const add = useAddCard(bid);
  const edit = useEditCard(bid);
  const reset = useResetCard(bid);
  const remove = useDeleteCard(bid);
  const done = { onSuccess: close };
  return {
    add: (body: Parameters<typeof add.mutate>[0]) => add.mutate(body, { onSuccess: (c) => { onAdded(c.id); close(); } }),
    edit: (id: string, body: Parameters<typeof edit.mutate>[0]['body']) => edit.mutate({ id, body }, done),
    reset: (id: string) => reset.mutate(id, done),
    remove: (id: string) => remove.mutate(id, done),
    busy: add.isPending || edit.isPending || reset.isPending || remove.isPending,
    error: add.error ?? edit.error ?? reset.error ?? remove.error,
  };
}

/** Reset, with an inline step first: the bid's own wording is lost, so it asks "Reset to the shipped question?" before it goes. */
function ResetButton({ busy, onReset }: { busy: boolean; onReset: () => void }) {
  const [asking, setAsking] = useState(false);
  if (!asking) return <Button variant="secondary" isDisabled={busy} onPress={() => setAsking(true)}>Reset to the app's wording</Button>;
  return (
    <div className={styles.confirm} role="group" aria-label="Confirm reset">
      <span>Reset to the shipped question?</span>
      <Button variant="negative" isDisabled={busy} onPress={onReset}>Yes</Button>
      <Button variant="secondary" isDisabled={busy} onPress={() => setAsking(false)}>Cancel</Button>
    </div>
  );
}

export function CardDialog({ bid, card, close, onAdded }: Props) {
  const shape = dialogShape(card);
  const [form, setForm] = useState(startForm(card));
  const req = useDialogRequests(bid, close, onAdded);
  const patch = card ? patchBody(card, form) : null;
  const problem = formProblem(shape, form, card ? patch !== null : true);
  const save = () => {
    if (!card) req.add(newBody(form));
    else if (patch) req.edit(card.id, patch);
  };
  return (
    <Dialog aria-label={shape.heading} size="L">
      <Heading>{shape.heading}</Heading>
      <Divider />
      <Content>
        <div className={styles.form}>
          {req.error && <InlineError title="The card was not saved" error={req.error} />}
          <TextField label="Title" value={form.title} onChange={(title) => setForm({ ...form, title })} isReadOnly={!shape.titleEditable} width="100%" />
          <TextArea label="Prompt" value={form.prompt} onChange={(prompt) => setForm({ ...form, prompt })} width="100%" height="size-3000"
            description="What the card should write, in your own words. The card is written again when you save." />
          {problem && <p className={styles.hint}>{problem}</p>}
        </div>
      </Content>
      <ButtonGroup>
        {card && shape.canDelete && <Button variant="negative" isDisabled={req.busy} onPress={() => req.remove(card.id)}>Delete card</Button>}
        {card && shape.canReset && <ResetButton busy={req.busy} onReset={() => req.reset(card.id)} />}
        <Button variant="secondary" onPress={close}>Cancel</Button>
        <Button variant="accent" isDisabled={req.busy || problem !== ''} onPress={save}>{shape.saveLabel}</Button>
      </ButtonGroup>
    </Dialog>
  );
}
