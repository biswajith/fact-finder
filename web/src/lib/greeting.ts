/** The greeting for an hour of the day (0-23): morning 05:00-11:59, afternoon 12:00-16:59, evening 17:00-20:59, else "Hello." */
export function greetingFor(hour: number): string {
  if (hour >= 5 && hour < 12) return 'Good morning.';
  if (hour >= 12 && hour < 17) return 'Good afternoon.';
  if (hour >= 17 && hour < 21) return 'Good evening.';
  return 'Hello.';
}
