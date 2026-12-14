// What the Company rules page says about the rules it lists. Pure: no React, no fetching.
import type { CompanyRule, CompanyRuleBody } from '../api/types';

/** "9 rules · 8 on". */
export function countLine(rules: CompanyRule[]): string {
  return `${rules.length} ${rules.length === 1 ? 'rule' : 'rules'} · ${rules.filter((r) => r.on).length} on`;
}

/** The second line of a row: who approves an exception, or that nobody can. */
export function approverLine(r: Pick<CompanyRule, 'approver' | 'no_exceptions'>): { text: string; unset: boolean } {
  if (r.no_exceptions) return { text: 'No exceptions', unset: false };
  if (r.approver) return { text: `Approver: ${r.approver}`, unset: false };
  return { text: 'Approver not set', unset: true };
}

/** The role in the picker, with how many rules use it: "VP of Sales · 2 rules". */
export function approverOption(role: string, rules: number): string {
  return `${role} · ${rules} ${rules === 1 ? 'rule' : 'rules'}`;
}

/** What is sent for a draft: a rule with no exceptions has no approver (the server refuses both). */
export function bodyOf(d: { name: string; words: string; approver: string; no_exceptions: boolean; on: boolean }): CompanyRuleBody {
  return { name: d.name, words: d.words, approver: d.no_exceptions ? '' : d.approver, no_exceptions: d.no_exceptions, on: d.on };
}

/** The rule the URL names (`?rule=`), else the first; `null` for a new one (`?rule=new`, or no rules at all). */
export function pickRule(rules: CompanyRule[], param: string): CompanyRule | null {
  if (param === 'new') return null;
  return rules.find((r) => r.id === param) ?? rules[0] ?? null;
}
