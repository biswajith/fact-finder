import { Button, Content, DropZone, FileTrigger, Flex, Heading, IllustratedMessage, Text } from '@adobe/react-spectrum';
import UploadToCloud from '@spectrum-icons/workflow/UploadToCloud';
import { ACCEPTED } from '../lib/intakeView';
import styles from './DocumentsStep.module.css';

async function filesOf(items: { kind: string; getFile?: () => Promise<File> }[]): Promise<File[]> {
  const got = await Promise.all(items.map((i) => (i.kind === 'file' && i.getFile ? i.getFile() : null)));
  return got.filter((f): f is File => f !== null);
}

/** Where files are dropped or picked. Large when the bid has no document yet, a thin strip after. */
export function DropArea({ filled, onFiles }: { filled: boolean; onFiles: (files: File[]) => void }) {
  const pick = (list: FileList | null) => onFiles(Array.from(list ?? []));
  return (
    <DropZone
      isFilled={filled}
      replaceMessage="Drop to add these documents"
      onDrop={(e) => { void filesOf(e.items).then(onFiles); }}
      UNSAFE_className={filled ? `${styles.drop} ${styles.dropFilled}` : styles.drop}
    >
      {filled ? (
        <Flex alignItems="center" gap="size-150" UNSAFE_className={styles.padded}>
          <UploadToCloud />
          <Text>Drop more files here, or</Text>
          <FileTrigger allowsMultiple acceptedFileTypes={ACCEPTED} onSelect={pick}>
            <Button variant="secondary" style="outline">Browse</Button>
          </FileTrigger>
        </Flex>
      ) : (
        <IllustratedMessage>
          <UploadToCloud size="XXL" />
          <Heading>Drop the bid documents here</Heading>
          <Content>
            <Flex direction="column" alignItems="center" gap="size-150">
              <span>RFP, addenda, forms, call transcripts and deal notes. PDF, Word, Excel, CSV, JSON or text.</span>
              <FileTrigger allowsMultiple acceptedFileTypes={ACCEPTED} onSelect={pick}>
                <Button variant="accent">Browse files</Button>
              </FileTrigger>
            </Flex>
          </Content>
        </IllustratedMessage>
      )}
    </DropZone>
  );
}
