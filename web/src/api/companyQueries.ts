// The company's rules (one list for every bid): reading them, saving one, deleting one; and the exceptions waiting for a role.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { getJson, writeJson } from './http';
import type { Approval, CompanyRule, CompanyRuleBody, CompanyRules } from './types';

export const companyKeys = { rules: ['company', 'rules'] as const, approvals: ['company', 'approvals'] as const, cards: ['company', 'cards'] as const };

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

/** The open company-rule conflicts, across every bid, that this role approves; not asked while no role is picked. */
export const useApprovals = (role: string | null) =>
  useQuery({
    queryKey: [...companyKeys.approvals, role] as const, enabled: role !== null,
    queryFn: () => getJson<Approval[]>(`/company/approvals?role=${encodeURIComponent(role ?? '')}`),
  });

/** Every conflict card of one company rule, across every bid, whatever its state. */
export const useRuleCards = (ruleId: string) =>
  useQuery({ queryKey: [...companyKeys.cards, ruleId] as const, queryFn: () => getJson<Approval[]>(`/company/rules/${encodeURIComponent(ruleId)}/cards`) });
