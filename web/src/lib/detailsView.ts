// The bid details form: what it holds, and the PATCH that carries only what changed.
import type { Bid, BidPatch, TeamMember } from '../api/types';

export interface Details { name: string; customer: string; due: string | null; team: TeamMember[] }

export const detailsOf = (bid: Bid): Details => ({
  name: bid.name, customer: bid.customer, due: bid.due ?? null, team: bid.team.map((t) => ({ name: t.name, role: t.role })),
});

const sameTeam = (a: TeamMember[], b: TeamMember[]): boolean => a.length === b.length && a.every((t, i) => t.name === b[i].name && t.role === b[i].role);

/** The fields of the form that differ from the bid; empty when nothing changed. */
export function detailsPatch(bid: Bid, now: Details): BidPatch {
  const was = detailsOf(bid);
  const patch: BidPatch = {};
  if (now.name.trim() !== was.name) patch.name = now.name.trim();
  if (now.customer.trim() !== was.customer) patch.customer = now.customer.trim();
  if (now.due !== was.due) patch.due = now.due;
  if (!sameTeam(now.team, was.team)) patch.team = now.team;
  return patch;
}

/** The team with one more person; a name already on it (in any case) or an empty one adds nothing. */
export function withMember(team: TeamMember[], name: string, role: string): TeamMember[] {
  const n = name.trim();
  if (!n || team.some((t) => t.name.toLowerCase() === n.toLowerCase())) return team;
  return [...team, { name: n, role: role.trim() }];
}
