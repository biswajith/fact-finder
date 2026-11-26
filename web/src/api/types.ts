// The shapes the API sends and takes: names for the generated schemas (api.gen.ts), nothing written by hand.
import type { components } from '../api.gen';

type S = components['schemas'];

export type BidSummary = S['BidSummary'];
export type Bid = S['BidView'];
export type BidDocument = S['DocumentView'];
export type Speaker = S['SpeakerView'];
export type Playbook = S['PlaybookView'];
export type Plan = S['PlanView'];
export type Job = S['JobView'];
export type JobStep = S['StepView'];
export type Lines = S['LinesView'];
export type DocumentPatch = S['DocPatch'];
export type BidPatch = S['BidPatch'];
export type SpeakerPatch = S['SpeakerIn'];
export type TeamMember = S['TeamMember'];
export type Status = S['StatusView'];
export type Conflict = S['ConflictView'];
