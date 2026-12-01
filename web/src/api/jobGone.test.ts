import { describe, expect, it } from 'vitest';
import { ApiError } from './http';
import { isGone } from './queries';

describe('a job the server no longer knows', () => {
  it('is a 404, and only a 404', () => {
    expect(isGone(new ApiError('no such job', 404))).toBe(true);
    expect([isGone(new ApiError('boom', 500)), isGone(new ApiError('Cannot reach the server. Is it running?', 0)), isGone(null)]).toEqual([false, false, false]);
  });
});
