// The shapes of the old widget and summary routes, which the server no longer has (the Overview's cards are `CardView`). They stay
// only so the old widget cards and dialogs still compile; WP6b deletes them with those files.
export interface WidgetScope {
  codes: string[]; fact_ids: string[]; flags: string[]; playbooks: string[]; skip_levels: number[]; without: string[]; words: string[];
}
export interface WidgetSource { count: number; label: string; level: number }
export interface WidgetSample { fact_id: string; level: number; text: string }
export interface WidgetPreview { count: number; samples: WidgetSample[]; sources: WidgetSource[] }
export interface WidgetChanges { documents: number; kept: number; moved: number }
export interface WidgetChange { added: WidgetSample[]; added_count: number; dropped: WidgetSample[]; dropped_count: number }
export interface WidgetFields {
  about: string; columns: string[]; refresh: 'on_open' | 'by_hand'; scope: WidgetScope; shape: 'writeup' | 'table'; title: string; tried: string;
}
export interface Widget {
  about: string; changes?: WidgetChanges | null; chart_id: string; columns: string[]; created: string; error: string | null; fact_count: number;
  generated_at: string; id: string; made: string; origin: 'bid' | 'library'; pinned_from: string; planned: string;
  refresh: 'on_open' | 'by_hand'; scope: WidgetScope; shape: 'writeup' | 'table' | 'chart' | 'changes'; sources: WidgetSource[];
  stale: boolean; table_id: string; title: string; version: number; writeup_id: string; writing: boolean;
}
export interface WidgetProposal {
  about: string; columns: string[]; preview: WidgetPreview; scope: WidgetScope; shape: 'writeup' | 'table'; title: string;
}
export interface WidgetRefined {
  change: WidgetChange; columns: string[]; did: string; preview: WidgetPreview; scope: WidgetScope; shape: 'writeup' | 'table';
}
export interface WidgetTried { table_id: string; writeup_id: string }
export interface LibraryWidget {
  about: string; columns: string[]; id: string; made: string; preview: WidgetPreview; refresh: 'on_open' | 'by_hand';
  shape: 'writeup' | 'table' | 'chart'; shown: boolean; title: string; version: number;
}
export interface SummariesView { sections: Record<string, unknown>[]; updating: boolean }
