export interface Project { id: number; name: string; description: string | null; status: string; created_by: number; created_at: string }
export interface Member { id: number; email: string; full_name: string; role: string; workspace_id: number }
export type TaskStatus = "open" | "in_progress" | "blocked" | "done";

export interface Task {
  id: number; project_id: number; title: string; description: string | null;
  owner_name: string | null; owner_user_id: number | null;
  due_date: string | null; due_text: string | null; priority: string | null;
  status: TaskStatus; review_state: string; source: string;
  document_id: number | null; source_quote: string | null; citation: string | null; created_at: string;
}

export interface Risk {
  id: number; project_id: number; title: string; description: string | null;
  category: string; severity: "low" | "medium" | "high"; status: string;
  review_state: string; source: string; owner_name: string | null; owner_user_id: number | null;
  mitigation: string | null; document_id: number | null; source_quote: string | null;
  citation: string | null; created_at: string;
}

export interface Dependency {
  id: number; project_id: number; task_id: number; task_title: string;
  depends_on_task_id: number; depends_on_title: string; review_state: string;
  source: string; source_quote: string | null; citation: string | null;
}

export interface Signal { kind: string; severity: string; message: string; task_ids: number[] }
export interface Deduction { reason: string; count: number; points: number }
export interface Health {
  as_of: string; status: "green" | "amber" | "red" | "no_data"; score: number | null;
  completion_pct: number; task_counts: Record<string, number>; risk_counts: Record<string, number>;
  signals: Signal[]; deductions: Deduction[];
}
