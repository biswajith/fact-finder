import { useState } from 'react';
import { Link } from 'react-router';
import { ActionButton, AlertDialog, Button, Checkbox, ComboBox, DialogContainer, Item, Switch, TextArea, TextField } from '@adobe/react-spectrum';
import type { CompanyRule } from '../api/types';
import { useDeleteRule, useRuleCards, useRules, useSaveRule } from '../api/companyQueries';
import { approverOption, bodyOf, cardLine } from '../lib/companyView';
import { conflictLink } from '../lib/outlineView';
import { InlineError } from '../ui/InlineError';
import styles from './CompanyRules.module.css';

interface Draft { name: string; words: string; approver: string; noExceptions: boolean; on: boolean }

const BLANK = { name: '', words: '', approver: '', no_exceptions: false, on: true };

const draftOf = (r: CompanyRule | null): Draft => {
  const from = r ?? BLANK;
  return { name: from.name, words: from.words, approver: from.approver, noExceptions: from.no_exceptions, on: from.on };
};

function ConfirmDelete({ rule, onClose, onDelete }: { rule: CompanyRule | null; onClose: () => void; onDelete: (id: string) => void }) {
  return (
    <DialogContainer onDismiss={onClose}>
      {rule && (
        <AlertDialog title="Delete this rule?" variant="destructive" primaryActionLabel="Delete" cancelLabel="Keep" onPrimaryAction={() => onDelete(rule.id)}>
          {rule.name} will be deleted and no bid will be checked against it. This cannot be undone.
        </AlertDialog>
      )}
    </DialogContainer>
  );
}

/** Who approves an exception: a role already used (offered with its rule count) or a new one typed in, or nobody. */
function ApproverField({ d, set }: { d: Draft; set: (patch: Partial<Draft>) => void }) {
  const approvers = useRules().data?.approvers ?? [];
  return (
    <>
      <ComboBox
        label="Who approves an exception"
        allowsCustomValue
        isDisabled={d.noExceptions}
        inputValue={d.noExceptions ? '' : d.approver}
        onInputChange={(approver) => set({ approver })}
        defaultItems={approvers.map((a) => ({ id: a.role, label: approverOption(a.role, a.rules) }))}
        placeholder={d.noExceptions ? 'Nobody: this rule has no exceptions' : 'Pick a role, or type a new one'}
        menuTrigger="focus"
        width="100%"
      >
        {(a) => <Item key={a.id} textValue={a.id}>{a.label}</Item>}
      </ComboBox>
      <Checkbox isSelected={d.noExceptions} onChange={(noExceptions) => set({ noExceptions })}>No exceptions: nobody can approve breaking this rule</Checkbox>
      <p className={styles.hint}>A role, not a person, so the rule survives people changing jobs. Roles already used are offered first, so &quot;VP of Sales&quot; and &quot;VP Sales&quot; do not become two approvers. A new role is added when you save.</p>
    </>
  );
}

/** The bids where this rule has a conflict card, each with the card's state, linking to that card on the bid's Conflicts page. */
function CardsOnBids({ ruleId }: { ruleId: string }) {
  const found = useRuleCards(ruleId);
  const cards = found.data ?? [];
  return (
    <section className={styles.cards} aria-label="Cards on bids">
      <h2>Cards on bids</h2>
      {found.isError ? <InlineError title="The cards could not be loaded" error={found.error} />
        : found.isPending ? <p className={styles.hint}>Looking for the cards.</p>
        : cards.length === 0 ? <p className={styles.hint}>None yet.</p>
        : <ul>{cards.map((a) => <li key={`${a.bid_id}/${a.conflict.id}`}><Link to={conflictLink(a.bid_id, a.conflict.id)}>{cardLine(a)}</Link></li>)}</ul>}
    </section>
  );
}

const editedOn = (iso: string) => `Edited ${new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })}`;

/** One rule's fields: name, words, who approves an exception (or nobody), whether it is checked. Saved with Save; the server's refusals show here.
 *  `rule` is null for a new one; `onDone` gets the saved rule's ID, or null after a delete. The parent gives each rule its own `key`. */
export function RuleEditor({ rule, onDone }: { rule: CompanyRule | null; onDone: (id: string | null) => void }) {
  const save = useSaveRule();
  const remove = useDeleteRule();
  const [d, setD] = useState(draftOf(rule));
  const [confirming, setConfirming] = useState(false);
  const set = (patch: Partial<Draft>) => setD((old) => ({ ...old, ...patch }));
  const onSave = () => save.mutate(
    { id: rule?.id ?? null, body: bodyOf({ name: d.name, words: d.words, approver: d.approver, no_exceptions: d.noExceptions, on: d.on }) },
    { onSuccess: (saved) => onDone(saved.id) },
  );
  return (
    <div className={styles.editor}>
      <div className={styles.top}>
        <span className={styles.chip}>Company rule</span>
        <Switch UNSAFE_className={styles.switch} isSelected={d.on} onChange={(on) => set({ on })}>Checked on every bid</Switch>
      </div>
      <TextField label="Name" value={d.name} onChange={(name) => set({ name })} width="100%" />
      <TextArea label="The rule, in plain words" value={d.words} onChange={(words) => set({ words })} width="100%" height="size-1600" />
      <p className={styles.hint}>Write it the way you would tell a new bid manager. The check reads these words; there are no numbers to fill in.</p>
      <ApproverField d={d} set={set} />
      {save.error && <InlineError title="The rule could not be saved" error={save.error} />}
      {remove.error && <InlineError title="The rule could not be deleted" error={remove.error} />}
      <div className={styles.actions}>
        <Button variant="accent" onPress={onSave} isPending={save.isPending}>Save</Button>
        {rule && <ActionButton onPress={() => setConfirming(true)}>Delete</ActionButton>}
        {rule?.edited_at && <span className={styles.edited}>{editedOn(rule.edited_at)}</span>}
      </div>
      {rule && <CardsOnBids ruleId={rule.id} />}
      <ConfirmDelete rule={confirming ? rule : null} onClose={() => setConfirming(false)} onDelete={(id) => remove.mutate(id, { onSuccess: () => onDone(null) })} />
    </div>
  );
}
