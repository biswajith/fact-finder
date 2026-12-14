// The company's rules (one list for every bid): reading them, saving one, deleting one.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { getJson, writeJson } from './http';
import type { CompanyRule, CompanyRuleBody, CompanyRules } from './types';

export const companyKeys = { rules: ['company', 'rules'] as const };

export const useRules = () => useQuery({ queryKey: companyKeys.rules, queryFn: () => getJson<CompanyRules>('/company/rules') });

/** Adds a rule (no `id`) or replaces one (its `id`). Resolves with the stored rule. */
export function useSaveRule() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { id: string | null; body: CompanyRuleBody }) =>
      v.id === null ? writeJson<CompanyRule>('POST', '/company/rules', v.body) : writeJson<CompanyRule>('PUT', `/company/rules/${encodeURIComponent(v.id)}`, v.body),
    onSuccess: () => qc.invalidateQueries({ queryKey: companyKeys.rules }),
  });
}

export function useDeleteRule() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => writeJson<{ ok: boolean }>('DELETE', `/company/rules/${encodeURIComponent(id)}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: companyKeys.rules }),
  });
}
