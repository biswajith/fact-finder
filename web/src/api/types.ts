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

export type Fact = S['FactView'];
export type CheckedFact = S['CheckedFactView'];
export type Citation = S['CitationView'];
export type Picture = S['PictureView'];
export type Pictures = S['PicturesView'];
export type WholeTable = S['TableView'];
export type Writeup = S['WriteupView'];
export type Chart = S['ChartView'];
export type WrittenTable = S['WrittenTableView'];
export type ChartPoint = S['ChartPointView'];
export type ChartTask = S['ChartTaskView'];
export type FactItem = S['ItemView'];
export type FactList = S['FactList'];
export type FactDocument = S['FactDocument'];
export type FactPatch = S['FactPatch'];
export type NewFact = S['FactIn'];
export type ResolveBody = S['ResolveIn'];
export type Value = S['ValueView'];
export type ValueBody = S['ValueIn'];
export type Change = S['ChangeView'];
export type Overview = S['OverviewView'];
export type Widget = S['WidgetView'];
export type WidgetScope = S['WidgetScope'];
export type WidgetPreview = S['WidgetPreview'];
export type WidgetProposal = S['WidgetProposal'];
export type WidgetRefined = S['WidgetRefined'];
export type WidgetChange = S['WidgetChange'];
export type WidgetFields = S['WidgetFields'];
export type WidgetTried = S['WidgetTried'];
export type LibraryWidget = S['LibraryWidgetView'];
export type SessionDeleted = S['SessionsDeleted'];

export type MatrixView = S['MatrixView'];
export type MatrixRow = S['MatrixRowView'];
export type MatrixBlock = S['MatrixBlockView'];
export type MatrixPlace = S['MatrixPlaceView'];
export type MatrixDecision = S['MatrixDecisionIn'];
