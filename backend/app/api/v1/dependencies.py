from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import aliased

from app.api.deps import CurrentUser, DbSession, require_roles
from app.core.rate_limit import limiter
from app.core.timeutil import utcnow
from app.db.models import (
    Document,
    ExtractionRun,
    Project,
    Role,
    Task,
    TaskDependency,
    User,
    Workspace,
)
from app.llm.router import external_available
from app.schemas.dependency import (
    DependencyCreate,
    DependencyExtractRequest,
    DependencyOut,
)
from app.schemas.task import ReviewRequest, ReviewState, RunOut
from app.services.access import get_accessible_project
from app.services.analysis.graph import active_edges, would_create_cycle
from app.services.extraction.dependencies import run_dependency_extraction_job

router = APIRouter(prefix="/projects/{project_id}", tags=["dependencies"])

Manager = Depends(require_roles(Role.ADMIN, Role.MANAGER))
STALE_RUN = timedelta(minutes=30)

Dependent = aliased(Task)
Predecessor = aliased(Task)


def _base_query():
    return (
        select(
            TaskDependency,
            Dependent.title,
            Predecessor.title,
            Document.filename,
            Dependent.review_state,
            Predecessor.review_state,
        )
        .join(Dependent, Dependent.id == TaskDependency.task_id)
        .join(Predecessor, Predecessor.id == TaskDependency.depends_on_task_id)
        .outerjoin(Document, Document.id == TaskDependency.document_id)
    )


def _to_out(row) -> DependencyOut:
    link, task_title, predecessor_title, filename, _task_state, _predecessor_state = row
    return DependencyOut(
        id=link.id,
        project_id=link.project_id,
        task_id=link.task_id,
        task_title=task_title,
        depends_on_task_id=link.depends_on_task_id,
        depends_on_title=predecessor_title,
        review_state=link.review_state,
        source=link.source,
        document_id=link.document_id,
        source_quote=link.source_quote,
        citation=filename,
        created_at=link.created_at,
    )


def _load(db, project: Project, link_id: int) -> DependencyOut:
    row = db.execute(
        _base_query().where(TaskDependency.id == link_id, TaskDependency.project_id == project.id)
    ).first()
    if row is None:
        raise HTTPException(404, "Dependency not found")
    return _to_out(row)


def _get_task(db, project: Project, task_id: int) -> Task:
    task = db.get(Task, task_id)
    if task is None or task.project_id != project.id:
        raise HTTPException(404, "Task not found")
    return task


@router.post("/documents/{document_id}/extract-dependencies", response_model=RunOut, status_code=202)
@limiter.limit("10/minute")
def extract_dependencies(
    request: Request,
    project_id: int,
    document_id: int,
    body: DependencyExtractRequest,
    background: BackgroundTasks,
    db: DbSession,
    user: User = Manager,
):
    project = get_accessible_project(db, user, project_id)
    document = db.get(Document, document_id)
    if document is None or document.project_id != project.id:
        raise HTTPException(404, "Document not found")
    if document.status != "ready":
        raise HTTPException(409, "The document is not ready yet")
    workspace = db.get(Workspace, project.workspace_id)
    if body.provider == "external" and not external_available(workspace):
        raise HTTPException(403, "External AI is not enabled for this workspace")
    running = db.scalar(
        select(ExtractionRun.id).where(
            ExtractionRun.document_id == document.id,
            ExtractionRun.status == "running",
            ExtractionRun.started_at > utcnow() - STALE_RUN,
        )
    )
    if running is not None:
        raise HTTPException(409, "An extraction is already running for this document")

    run = ExtractionRun(
        workspace_id=project.workspace_id,
        project_id=project.id,
        document_id=document.id,
        requested_by=user.id,
        kind="dependencies",
    )
    db.add(run)
    db.commit()
    background.add_task(run_dependency_extraction_job, run.id, body.provider)
    return run


@router.get("/dependencies", response_model=list[DependencyOut])
def list_dependencies(
    project_id: int,
    db: DbSession,
    user: CurrentUser,
    review_state: ReviewState | None = None,
    task_id: int | None = None,
):
    project = get_accessible_project(db, user, project_id)
    query = _base_query().where(TaskDependency.project_id == project.id)
    if user.role == Role.MEMBER.value:
        # Members never see unreviewed AI output, or links to tasks they cannot see:
        # they see only links between tasks assigned to them.
        query = query.where(
            TaskDependency.review_state == "confirmed",
            Dependent.review_state == "confirmed",
            Predecessor.review_state == "confirmed",
            Dependent.owner_user_id == user.id,
            Predecessor.owner_user_id == user.id,
        )
    elif review_state:
        query = query.where(TaskDependency.review_state == review_state)
    if task_id is not None:
        query = query.where(
            (TaskDependency.task_id == task_id) | (TaskDependency.depends_on_task_id == task_id)
        )
    return [_to_out(row) for row in db.execute(query.order_by(TaskDependency.id)).all()]


@router.post("/dependencies", response_model=DependencyOut, status_code=201)
def create_dependency(project_id: int, body: DependencyCreate, db: DbSession, user: User = Manager):
    project = get_accessible_project(db, user, project_id)
    _get_task(db, project, body.task_id)
    _get_task(db, project, body.depends_on_task_id)
    if body.task_id == body.depends_on_task_id:
        raise HTTPException(400, "A task cannot depend on itself")

    existing = db.scalar(
        select(TaskDependency).where(
            TaskDependency.task_id == body.task_id,
            TaskDependency.depends_on_task_id == body.depends_on_task_id,
        )
    )
    if existing is not None and existing.review_state != "rejected":
        raise HTTPException(409, "This dependency already exists")
    if would_create_cycle(active_edges(db, project.id), body.task_id, body.depends_on_task_id):
        raise HTTPException(409, "This dependency would create a loop")

    if existing is not None:  # bring a rejected link back
        existing.review_state = "confirmed"
        existing.source = "manual"
        existing.created_by = user.id
        link = existing
    else:
        link = TaskDependency(
            workspace_id=project.workspace_id,
            project_id=project.id,
            task_id=body.task_id,
            depends_on_task_id=body.depends_on_task_id,
            review_state="confirmed",
            source="manual",
            created_by=user.id,
        )
        db.add(link)
    db.commit()
    return _load(db, project, link.id)


@router.post("/dependencies/review")
def review_dependencies(project_id: int, body: ReviewRequest, db: DbSession, user: User = Manager):
    project = get_accessible_project(db, user, project_id)
    links = db.scalars(
        select(TaskDependency).where(
            TaskDependency.id.in_(body.ids), TaskDependency.project_id == project.id
        )
    ).all()
    edges = active_edges(db, project.id)
    updated = skipped = 0
    for link in links:
        if body.review_state == "confirmed" and link.review_state == "rejected":
            # Bringing a rejected link back must not close a loop.
            if would_create_cycle(edges, link.task_id, link.depends_on_task_id):
                skipped += 1
                continue
            edges.append((link.task_id, link.depends_on_task_id))
        link.review_state = body.review_state
        updated += 1
    db.commit()
    return {"updated": updated, "skipped": skipped}


@router.delete("/dependencies/{dependency_id}", status_code=204)
def delete_dependency(project_id: int, dependency_id: int, db: DbSession, user: User = Manager):
    project = get_accessible_project(db, user, project_id)
    link = db.get(TaskDependency, dependency_id)
    if link is None or link.project_id != project.id:
        raise HTTPException(404, "Dependency not found")
    db.delete(link)
    db.commit()
