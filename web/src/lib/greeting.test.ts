import { describe, expect, it } from 'vitest';
import { NIGHT_LINES, greetingFor } from './greeting';

describe('greetingFor', () => {
  it.each([
    [5, 'Good morning.'],
    [11, 'Good morning.'],
    [12, 'Good afternoon.'],
    [16, 'Good afternoon.'],
    [17, 'Good evening.'],
    [20, 'Good evening.'],
  ])('hour %i says %s', (hour, text) => {
    expect(greetingFor(hour)).toBe(text);
  });

  it.each([0, 4, 21, 23])('hour %i gives a night line', (hour) => {
    expect(NIGHT_LINES).toContain(greetingFor(hour, 9));
  });

  it('picks the night line by day, the same all day', () => {
    expect(greetingFor(22, 3)).toBe(NIGHT_LINES[3]);
    expect(greetingFor(2, 3)).toBe(NIGHT_LINES[3]);
    expect(greetingFor(22, 3 + NIGHT_LINES.length)).toBe(NIGHT_LINES[3]);
  });
});
