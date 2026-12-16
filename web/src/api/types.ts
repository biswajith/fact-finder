// The shapes the API sends and takes: names for the generated schemas (api.gen.ts).
import type { components } from '../api.gen';

type S = components['schemas'];

export type BidSummary = S['BidSummary'];
export type BriefingRow = S['BriefingRow'];
export type OverviewArrangement = S['ArrangementView'];
export type ArrangementSuggestion = S['SuggestionView'];
export type ArrangementWhy = S['WhyLine'];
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
export type Labels = S['LabelsView'];
export type Conflict = S['ConflictView'];
/** An answer the assistant suggests for a conflict: what to say (`label`, sent as the message when picked) and why. */
export type ConflictSuggestion = S['ConflictSuggestionView'];

export type Fact = S['FactView'];
export type CheckedFact = S['CheckedFactView'];
export type RelationEndView = S['RelationEndView'];
export type Citation = S['CitationView'];
export type Picture = S['PictureView'];
export type Pictures = S['PicturesView'];
export type WholeTable = S['TableView'];
export type Writeup = S['WriteupView'];
export type Chart = S['ChartView'];
export type OutlineOut = S['OutlineOut'];
export type OutlinePage = S['OutlinePageOut'];
export type OutlinePlanningInput = S['OutlinePlanningIn'];
export type OutlinePagePart = S['OutlinePartPageView'];
export type OutlineGroup = S['OutlineGroupView'];
export type OutlineItem = S['OutlineItemView'];
export type OutlineRepairFinding = S['OutlineRepairFindingView'];
export type OutlineInstruction = S['OutlineInstructionView'];
export type OutlineDue = S['OutlineDueView'];
export type WrittenTable = S['WrittenTableView'];
export type ChartPoint = S['ChartPointView'];
export type ChartTask = S['ChartTaskView'];
export type FactItem = S['ItemView'];
export type FactList = S['FactList'];
export type FactDocument = S['FactDocument'];
export type FactPatch = S['FactPatch'];
export type NewFact = S['FactIn'];
export type AnswerBody = S['AnswerIn'];
export type Value = S['ValueView'];
export type EarlierValue = S['EarlierView'];
export type ValueBody = S['ValueIn'];
export type Change = S['ChangeView'];
export type Overview = S['OverviewView'];
export type Card = S['CardView'];
export type CardIn = S['CardIn'];
export type CardPatch = S['CardPatch'];
export type Ok = S['Ok'];
export type CardsView = S['CardsView'];
export type CardsQueued = S['CardsQueued'];
export type ChatTiming = S['ChatTiming'];
export type TimingGroup = S['TimingGroup'];
export type TurnTiming = S['TurnTiming'];
export type SessionDeleted = S['SessionsDeleted'];

export type MatrixView = S['MatrixView'];
export type MatrixRow = S['MatrixRowView'];
export type MatrixBlock = S['MatrixBlockView'];
export type MatrixPlace = S['MatrixPlaceView'];
export type MatrixDecision = S['MatrixDecisionIn'];

export type HomeMessage = S['HomeMessageView'];
export type Timeline = S['TimelineView'];
export type DevReport = S['DevReport'];
export type SessionDetail = S['SessionDetail'];
export type TimelineRow = S['TimelineRowView'];
export type SessionRow = S['SessionRowView'];
export type CardCost = S['DevCardRow'];

export type CompanyRule = S['RuleView'];
export type Approval = S['ApprovalView'];
export type CompanyRules = S['RulesView'];
export type CompanyRuleBody = S['RuleIn'];
