import { useState } from 'react';
import { Button, ButtonGroup, Content, Dialog, DialogTrigger, Divider, Heading, TextField } from '@adobe/react-spectrum';
import { useSetValue } from '../api/valueQueries';
import type { Value } from '../api/types';
import { InlineError } from '../ui/InlineError';
import styles from './ValuesPage.module.css';

function Form({ v, bid, close }: { v: Value; bid: string; close: () => void }) {
  const [value, setValue] = useState(v.value);
  const [reason, setReason] = useState('');
  const set = useSetValue(bid);
  const save = () => set.mutate({ key: v.key, body: { value: value.trim(), reason: reason.trim(), kind: 'update', new: false } }, { onSuccess: close });
  return (
    <Dialog>
      <Heading>{v.thing}: {v.attribute.toLowerCase()}</Heading>
      <Divider />
      <Content>
        <div className={styles.form}>
          <p className={styles.dim}>Your value becomes the current one for this key. The documents stay as they are, and you can undo it in Changes.</p>
          {v.status === 'under_review' && <p className={styles.dim}>This value is under review. Setting it again as it is keeps it: its conflict closes as Keep ours, with your reason.</p>}
          <TextField label="Value" value={value} onChange={setValue} autoFocus width="100%" />
          <TextField label="Why (optional)" value={reason} onChange={setReason} width="100%" placeholder="For example: confirmed by the buyer on a call" />
          {set.isError && <InlineError title="The value was not set" error={set.error} />}
        </div>
      </Content>
      <ButtonGroup>
        <Button variant="secondary" onPress={close}>Cancel</Button>
        <Button variant="accent" isDisabled={!value.trim() || set.isPending} onPress={save}>Set value</Button>
      </ButtonGroup>
    </Dialog>
  );
}

/** Opens a dialog that sets this key's current value, with an optional reason (`PUT /values/{key}`). */
export function SetValueButton({ v, bid }: { v: Value; bid: string }) {
  return (
    <DialogTrigger>
      <Button variant="secondary" style="outline" aria-label={`Set value of ${v.thing}: ${v.attribute}`}>Set value</Button>
      {(close) => <Form v={v} bid={bid} close={close} />}
    </DialogTrigger>
  );
}
