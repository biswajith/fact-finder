import { Content, Dialog, DialogTrigger, Divider, Heading, Button } from '@adobe/react-spectrum';
import { useNavigate } from 'react-router';
import { useAddFact } from '../api/factQueries';
import { InlineError } from '../ui/InlineError';
import type { FactFormValues } from '../lib/factPatch';
import { FactForm } from './FactForm';

/** The dialog that adds a fact the documents did not state; the new fact opens when it is saved. */
export function AddFactButton({ bid, to }: { bid: string; to: (factId: string) => string }) {
  const add = useAddFact(bid);
  const navigate = useNavigate();
  const submit = (v: FactFormValues, close: () => void) => {
    const ids = v.citationIds.split(',').map((s) => s.trim()).filter(Boolean);
    add.mutate({ category: v.category, text: v.text, flags: v.flags, note: v.note || undefined, citation_ids: ids.length ? ids : undefined }, {
      onSuccess: (f) => { close(); void navigate(to(f.fact_id)); },
    });
  };
  return (
    <DialogTrigger>
      <Button variant="secondary">Add a fact</Button>
      {(close) => (
        <Dialog size="M" aria-label="Add a fact">
          <Heading>Add a fact</Heading>
          <Divider />
          <Content>
            {add.isError && <InlineError title="The fact was not added" error={add.error} />}
            <FactForm busy={add.isPending} onSubmit={(v) => submit(v, close)} onCancel={close} />
          </Content>
        </Dialog>
      )}
    </DialogTrigger>
  );
}
