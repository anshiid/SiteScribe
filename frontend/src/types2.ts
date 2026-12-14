export interface DocumentItem {
  id: number; project_id: number; filename: string; file_type: string; doc_type: string;
  size_bytes: number; status: "pending" | "processing" | "ready" | "failed";
  error: string | null; page_count: number | null; chunk_count: number; created_at: string;
}

export interface Run {
  id: number; document_id: number; kind: string; status: "running" | "done" | "failed";
  items_found: number; dropped: number; error: string | null;
}

export interface TimelineItem {
  id: number; title: string; owner_name: string | null; due_date: string | null;
  status: string; priority: string | null; overdue: boolean; at_risk: boolean; layer: number;
}

export interface TimelineData {
  as_of: string; start: string | null; end: string | null; items: TimelineItem[];
  edges: { id: number; task_id: number; depends_on_task_id: number }[]; undated_task_ids: number[];
}

export interface ActionItem { id: number; tool: string; description: string; status: string; result: string | null }
export interface ChatReply {
  session_id: number; answer: string; steps: { tool: string; summary: string }[];
  pending_actions: ActionItem[]; provider: string | null;
}
