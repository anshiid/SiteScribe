from datetime import date

from pydantic import BaseModel


class SignalOut(BaseModel):
    kind: str
    severity: str
    message: str
    task_ids: list[int]


class DeductionOut(BaseModel):
    reason: str
    count: int
    points: int


class TaskBrief(BaseModel):
    id: int
    title: str
    owner: str | None
    due_date: date | None
    status: str
    priority: str | None
    days_overdue: int | None = None


class WorkloadOut(BaseModel):
    owner: str
    open_tasks: int
    overdue_tasks: int


class HealthOut(BaseModel):
    as_of: date
    status: str
    score: int | None
    completion_pct: float
    task_counts: dict[str, int]
    risk_counts: dict[str, int]
    signals: list[SignalOut]
    deductions: list[DeductionOut]
    overdue: list[TaskBrief]
    upcoming: list[TaskBrief]
    workload: list[WorkloadOut]


class TimelineItem(BaseModel):
    id: int
    title: str
    owner_user_id: int | None
    owner_name: str | None
    due_date: date | None
    status: str
    priority: str | None
    overdue: bool
    at_risk: bool
    layer: int


class TimelineEdge(BaseModel):
    id: int
    task_id: int
    depends_on_task_id: int


class TimelineOut(BaseModel):
    as_of: date
    start: date | None
    end: date | None
    items: list[TimelineItem]
    edges: list[TimelineEdge]
    undated_task_ids: list[int]
