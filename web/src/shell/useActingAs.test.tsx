// @vitest-environment happy-dom
import { act } from 'react';
import { beforeEach, describe, expect, it } from 'vitest';
import { companyKeys } from '../api/companyQueries';
import type { CompanyRules } from '../api/types';
import { renderHook, testClient } from '../test/render';
import { useActingAs } from './useActingAs';

const rules = (...roles: string[]): CompanyRules => ({ rules: [], approvers: roles.map((role) => ({ role, rules: 1 })), changed_at: '' });

beforeEach(() => window.localStorage.clear());

describe('useActingAs', () => {
  it('keeps the chosen role in localStorage and clears it for no role', async () => {
    const qc = testClient();
    qc.setQueryData(companyKeys.rules, rules('CFO', 'Board'));
    const { result } = await renderHook(() => useActingAs(), null, qc);
    expect(result.current?.[0]).toBeNull();
    await act(async () => result.current?.[1]('CFO'));
    expect(result.current?.[0]).toBe('CFO');
    expect(window.localStorage.getItem('actingAs')).toBe('CFO');
    await act(async () => result.current?.[1](null));
    expect(result.current?.[0]).toBeNull();
    expect(window.localStorage.getItem('actingAs')).toBeNull();
  });

  it('reads a stored role back, unless no rule uses it any more', async () => {
    window.localStorage.setItem('actingAs', 'CFO');
    const qc = testClient();
    qc.setQueryData(companyKeys.rules, rules('CFO'));
    const kept = await renderHook(() => useActingAs(), null, qc);
    expect(kept.result.current?.[0]).toBe('CFO');
    const other = testClient();
    other.setQueryData(companyKeys.rules, rules('Board'));
    const gone = await renderHook(() => useActingAs(), null, other);
    expect(gone.result.current?.[0]).toBeNull();
  });
});
