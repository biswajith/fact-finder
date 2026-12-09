/** Lines for the small hours (21:00-04:59), one a day so the page does not change while it is open. */
export const NIGHT_LINES = [
  'Working late? Hope you are caffeinated.',
  'Burning the midnight oil?',
  'Still here? The RFP will keep till morning.',
  'Night shift again? Coffee first.',
  'The buyer is asleep. You could be too.',
];

/** The home page's greeting for an hour of the day (0-23); `day` (the day of the month) picks the night line. */
export function greetingFor(hour: number, day = 0): string {
  if (hour >= 5 && hour < 12) return 'Good morning.';
  if (hour >= 12 && hour < 17) return 'Good afternoon.';
  if (hour >= 17 && hour < 21) return 'Good evening.';
  return NIGHT_LINES[day % NIGHT_LINES.length];
}
