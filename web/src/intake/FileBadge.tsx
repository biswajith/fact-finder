import Document from '@spectrum-icons/workflow/Document';
import FileCSV from '@spectrum-icons/workflow/FileCSV';
import FileJson from '@spectrum-icons/workflow/FileJson';
import FilePDF from '@spectrum-icons/workflow/FilePDF';
import FileTxt from '@spectrum-icons/workflow/FileTxt';
import FileWord from '@spectrum-icons/workflow/FileWord';
import { formatOf, type Format } from '../lib/intakeView';
import styles from './FileBadge.module.css';

const ICON: Record<Format, typeof Document> = { pdf: FilePDF, word: FileWord, sheet: FileCSV, json: FileJson, text: FileTxt };

/** The icon of a file, by its kind. */
export function FileBadge({ name }: { name: string }) {
  const format = formatOf(name);
  const Icon = ICON[format];
  return <span className={`${styles.ftype} ${styles[format]}`} aria-hidden><Icon size="S" /></span>;
}
