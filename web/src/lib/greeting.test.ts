import { describe, expect, it } from 'vitest';
import { greetingFor } from './greeting';

describe('greetingFor', () => {
  it.each([
    [0, 'Hello.'],
    [4, 'Hello.'],
    [5, 'Good morning.'],
    [11, 'Good morning.'],
    [12, 'Good afternoon.'],
    [16, 'Good afternoon.'],
    [17, 'Good evening.'],
    [20, 'Good evening.'],
    [21, 'Hello.'],
    [23, 'Hello.'],
  ])('hour %i says %s', (hour, text) => {
    expect(greetingFor(hour)).toBe(text);
  });
});
