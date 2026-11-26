import { useState } from 'react';
import { ActionButton, ContextualHelp, Content, DatePicker, Flex, Form, Heading, Item, TagGroup, TextField } from '@adobe/react-spectrum';
import { parseDate } from '@internationalized/date';
import Add from '@spectrum-icons/workflow/Add';
import { withMember } from '../lib/detailsView';
import { InlineError } from '../ui/InlineError';
import type { DetailsForm } from './useDetailsForm';
import styles from './Step.module.css';

function Team({ form }: { form: DetailsForm }) {
  const [name, setName] = useState('');
  const [role, setRole] = useState('');
  const team = form.values.team;
  const add = () => {
    form.set({ team: withMember(team, name, role) });
    setName('');
    setRole('');
  };
  return (
    <section className={styles.card} aria-labelledby="team-h">
      <h2 id="team-h" className={styles.h}>Your team</h2>
      <p className={styles.lede}>People on your side. In a call, anyone on this list is proposed as speaking for your team.</p>
      <Flex gap="size-150" alignItems="end" marginBottom="size-200">
        <TextField label="Name" value={name} onChange={setName} width="size-3000" />
        <TextField label="Role" value={role} onChange={setRole} width="size-2400" />
        <ActionButton onPress={add} isDisabled={!name.trim()} aria-label="Add person"><Add /></ActionButton>
      </Flex>
      <TagGroup
        aria-label="Team"
        items={team.map((t) => ({ ...t, id: t.name }))}
        onRemove={(keys) => form.set({ team: team.filter((t) => !keys.has(t.name)) })}
        renderEmptyState={() => <span className={styles.muted}>No one yet.</span>}
      >
        {(t) => <Item key={t.id} textValue={t.name}>{t.role ? `${t.name} · ${t.role}` : t.name}</Item>}
      </TagGroup>
    </section>
  );
}

/** Step 1: what the bid is. Only the name and the customer are needed to go on; the page saves them on Next. */
export function DetailsStep({ form }: { form: DetailsForm }) {
  const d = form.values;
  return (
    <div className={styles.stack}>
      <section className={styles.card} aria-labelledby="details-h">
        <h2 id="details-h" className={styles.h}>Bid details</h2>
        <p className={styles.lede}>What this opportunity is. Only the name and the customer are needed to go on.</p>
        <Form maxWidth="size-6000" validationBehavior="aria" onSubmit={(e) => e.preventDefault()}>
          <TextField label="Bid name" isRequired autoFocus value={d.name} onChange={(v) => form.set({ name: v })}
            description="How your team will find it, e.g. the RFP title." />
          <TextField label="Customer" isRequired value={d.customer} onChange={(v) => form.set({ customer: v })} />
          <DatePicker label="Proposal due" value={d.due ? parseDate(d.due) : null} onChange={(v) => form.set({ due: v ? v.toString() : null })} width="size-2400"
            contextualHelp={(
              <ContextualHelp variant="info">
                <Heading>Due date</Heading>
                <Content>The date your team plans for. When an addendum moves the deadline, the fact list will say so; this field does not change by itself.</Content>
              </ContextualHelp>
            )} />
        </Form>
        {form.error && <InlineError title="The details could not be saved" error={form.error} />}
      </section>
      <Team form={form} />
    </div>
  );
}
