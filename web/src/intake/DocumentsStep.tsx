import { Button, Flex, Text } from '@adobe/react-spectrum';
import MagicWand from '@spectrum-icons/workflow/MagicWand';
import { useLabels } from '../api/queries';
import type { Bid } from '../api/types';
import { readyToConfirm, suggestedByModel } from '../lib/intakeView';
import { InlineError } from '../ui/InlineError';
import { DocumentsCard } from './DocumentsCard';
import { DropArea } from './DropArea';
import styles from './DocumentsStep.module.css';
import step from './Step.module.css';
import { useDocumentActions } from './useDocumentActions';
import type { Uploads } from './useUploads';

const NOT_SUPPORTED = 'this file type is not supported. Use PDF, Word, Excel, CSV, JSON or text.';

/** Step 2: add the files, check what each one is, confirm it. */
export function DocumentsStep({ bid, uploads }: { bid: Bid; uploads: Uploads }) {
  const accepted = useLabels().data?.accepted ?? [];
  const actions = useDocumentActions(bid.bid_id);
  const ready = readyToConfirm(bid.documents);
  const any = bid.documents.length + uploads.items.length > 0;
  return (
    <div className={step.stack}>
      <section className={step.card} aria-labelledby="docs-h">
        <Flex alignItems="start" gap="size-200">
          <div className={step.grow}>
            <h2 id="docs-h" className={step.h}>Documents</h2>
            <p className={step.lede}>Add everything that belongs to this bid. Each file is read and the model proposes what it is; you confirm or correct it.</p>
          </div>
          {ready.length > 1 && ready.some(suggestedByModel) && (
            <Button variant="primary" style="outline" onPress={() => void actions.confirm(ready.map((d) => d.no))}>
              <MagicWand /><Text>{`Accept ${ready.length} suggestions`}</Text>
            </Button>
          )}
        </Flex>
        <DropArea filled={any} accepted={accepted} onFiles={uploads.add} />
        {uploads.refused.length > 0 && (
          <div className={styles.refused}><InlineError title="Not added" error={new Error(`${uploads.refused.join(', ')}: ${NOT_SUPPORTED}`)} /></div>
        )}
      </section>
      {any && <DocumentsCard bid={bid} uploads={uploads} actions={actions} />}
    </div>
  );
}
