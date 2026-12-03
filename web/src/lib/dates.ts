// Our own month names: browsers differ on en-GB's (Chromium writes "Sept", Node "Sep").
export const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** "5 Jan 2026" for a stored YYYY-MM-DD, read as it is written, whatever the reader's time zone. */
export const dayText = (iso: string): string => `${Number(iso.slice(8, 10))} ${MONTHS[Number(iso.slice(5, 7)) - 1]} ${iso.slice(0, 4)}`;
