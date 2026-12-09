/** A table as CSV, for a spreadsheet: every cell quoted. */
export const tableCsv = (columns: string[], rows: string[][]): string =>
  [columns, ...rows].map((r) => r.map((c) => `"${c.replaceAll('"', '""')}"`).join(',')).join('\n');
