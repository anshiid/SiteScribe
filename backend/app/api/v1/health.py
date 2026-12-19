from datetime import date

from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.db.models import Project, Risk, Role, Task, TaskDependency
from app.schemas.health import (
    DeductionOut,
    HealthOut,
    SignalOut,
    TaskBrief,
    TimelineEdge,
    TimelineItem,
    TimelineOut,
    WorkloadOut,
)
from app.services.access import get_accessible_project
from app.services.analysis.health import RiskInfo, TaskInfo, analyze, compute_depths

router = APIRouter(prefix="/projects/{project_id}", tags=["health"])


def _load(db, project: Project, user=None):
    """Only confirmed data counts: unreviewed AI output never changes a score.

    A team member sees only the tasks assigned to them, so for a member the analysis covers just those.
    """
    query = select(Task).where(Task.project_id == project.id, Task.review_state == "confirmed")
    if user is not None and user.role == Role.MEMBER.value:
        query = query.where(Task.owner_user_id == user.id)
    tasks = db.scalars(query).all()
    task_ids = {task.id for task in tasks}
    links = [
        link
        for link in db.scalars(
            select(TaskDependency).where(
                TaskDependency.project_id == project.id, TaskDependency.review_state == "confirmed"
            )
        )
        if link.task_id in task_ids and link.depends_on_task_id in task_ids
    ]
    risks = db.scalars(
        select(Risk).where(Risk.project_id == project.id, Risk.review_state == "confirmed")
    ).all()
    infos = [
        TaskInfo(task.id, task.title, task.owner_name, task.due_date, task.status, task.priority)
        for task in tasks
    ]
    risk_infos = [RiskInfo(risk.id, risk.title, risk.severity, risk.status) for risk in risks]
    return tasks, infos, links, risk_infos


def _brief(task: TaskInfo, days_overdue: int | None = None) -> TaskBrief:
    return TaskBrief(
        id=task.id,
        title=task.title,
        owner=task.owner,
        due_date=task.due_date,
        status=task.status,
        priority=task.priority,
        days_overdue=days_overdue,
    )


@router.get("/health", response_model=HealthOut)
def project_health(
    project_id: int, db: DbSession, user: CurrentUser, as_of: date | None = None
):
    project = get_accessible_project(db, user, project_id)
    today = as_of or date.today()
    _, infos, links, risks = _load(db, project, user)
    result = analyze(infos, [(link.task_id, link.depends_on_task_id) for link in links], risks, today)
    return HealthOut(
        as_of=today,
        status=result.status,
        score=result.score,
        completion_pct=result.completion_pct,
        task_counts=result.task_counts,
        risk_counts=result.risk_counts,
        signals=[SignalOut(**vars(signal)) for signal in result.signals],
        deductions=[DeductionOut(**vars(d)) for d in result.deductions],
        overdue=[_brief(task, days) for task, days in result.overdue],
        upcoming=[_brief(task) for task in result.upcoming],
        workload=[WorkloadOut(owner=o, open_tasks=n, overdue_tasks=d) for o, n, d in result.workload],
    )


@router.get("/timeline", response_model=TimelineOut)
def project_timeline(
    project_id: int, db: DbSession, user: CurrentUser, as_of: date | None = None
):
    project = get_accessible_project(db, user, project_id)
    today = as_of or date.today()
    tasks, infos, links, risks = _load(db, project, user)
    pairs = [(link.task_id, link.depends_on_task_id) for link in links]
    result = analyze(infos, pairs, risks, today)
    layers = compute_depths({task.id for task in tasks}, pairs)
    overdue_ids = {task.id for task, _ in result.overdue}
    # The overdue list is capped for the dashboard, so recompute the full set here.
    overdue_ids |= {
        task.id for task in tasks if task.status != "done" and task.due_date and task.due_date < today
    }

    dated = sorted((t for t in tasks if t.due_date), key=lambda t: (t.due_date, t.id))
    items = [
        TimelineItem(
            id=task.id,
            title=task.title,
            owner_user_id=task.owner_user_id,
            owner_name=task.owner_name,
            due_date=task.due_date,
            status=task.status,
            priority=task.priority,
            overdue=task.id in overdue_ids,
            at_risk=task.id in result.at_risk,
            layer=layers.get(task.id, 0),
        )
        for task in dated
    ]
    return TimelineOut(
        as_of=today,
        start=dated[0].due_date if dated else None,
        end=dated[-1].due_date if dated else None,
        items=items,
        edges=[
            TimelineEdge(id=link.id, task_id=link.task_id, depends_on_task_id=link.depends_on_task_id)
            for link in links
        ],
        undated_task_ids=sorted(task.id for task in tasks if task.due_date is None),
    )
