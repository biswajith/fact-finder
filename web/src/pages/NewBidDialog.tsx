import { useState } from 'react';
import { Button, ButtonGroup, Content, Dialog, DialogTrigger, Divider, Form, Heading, TextField } from '@adobe/react-spectrum';
import Add from '@spectrum-icons/workflow/Add';
import { useNavigate } from 'react-router';
import { useCreateBid } from '../api/queries';
import { InlineError } from '../ui/InlineError';

/** "New bid": a name is all the server needs; the rest is set in the first step of the intake. */
export function NewBidDialog() {
  const navigate = useNavigate();
  const create = useCreateBid();
  const [name, setName] = useState('');
  const go = (close: () => void) => {
    create.mutate({ name: name.trim() }, {
      onSuccess: (bid) => { close(); setName(''); navigate(`/bids/${bid.bid_id}/intake`); },
    });
  };
  return (
    <DialogTrigger>
      <Button variant="accent"><Add /><span>New bid</span></Button>
      {(close) => (
        <Dialog>
          <Heading>New bid</Heading>
          <Divider />
          <Content>
            <Form onSubmit={(e) => { e.preventDefault(); if (name.trim()) go(close); }} validationBehavior="aria">
              <TextField label="Bid name" isRequired autoFocus value={name} onChange={setName} description="How your team will find it, e.g. the RFP title." />
            </Form>
            {create.isError && <InlineError title="The bid could not be made" error={create.error} />}
          </Content>
          <ButtonGroup>
            <Button variant="secondary" onPress={close}>Cancel</Button>
            <Button variant="accent" isDisabled={!name.trim() || create.isPending} onPress={() => go(close)}>Create bid</Button>
          </ButtonGroup>
        </Dialog>
      )}
    </DialogTrigger>
  );
}
