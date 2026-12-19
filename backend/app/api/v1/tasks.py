from datetime import date, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy import case, select, update

from app.api.deps import CurrentUser, DbSession, require_roles
from app.core.rate_limit import limiter
from app.core.timeutil import as_utc, utcnow
from app.db.models import (
    Document,
    DocumentChunk,
    ExtractionRun,
    Project,
    Role,
    Task,
    User,
    Workspace,
)
from app.llm.router import external_available
from app.schemas.task import (
    ExtractRequest,
    ReviewRequest,
    ReviewState,
    RunOut,
    TaskCreate,
    TaskOut,
    TaskStatus,
    TaskUpdate,
)
from app.services.access import get_accessible_project, is_project_member
from app.services.extraction.tasks import run_extraction_job

router = APIRouter(prefix="/projects/{project_id}", tags=["tasks"])

Manager = Depends(require_roles(Role.ADMIN, Role.MANAGER))
STALE_RUN = timedelta(minutes=30)


def _base_query():
    return (
        select(Task, Document.filename, DocumentChunk.page_number)
        .outerjoin(Document, Document.id == Task.document_id)
        .outerjoin(DocumentChunk, DocumentChunk.id == Task.chunk_id)
    )


def _to_out(task: Task, filename: str | None, page: int | None) -> TaskOut:
    out = TaskOut.model_validate(task)
    if filename:
        out.citation = f"{filename}, p. {page}" if page else filename
    return out


def _load(db, project: Project, task_id: int) -> TaskOut:
    row = db.execute(_base_query().where(Task.id == task_id, Task.project_id == project.id)).first()
    if row is None:
        raise HTTPException(404, "Task not found")
    return _to_out(*row)


def _resolve_owner(db, project: Project, user_id: int | None) -> User | None:
    if user_id is None:
        return None
    owner = db.get(User, user_id)
    if (
        owner is None
        or owner.workspace_id != project.workspace_id
        or not is_project_member(db, project.id, owner.id)
    ):
        raise HTTPException(400, "The owner must be a member of this project")
    return owner


@router.post("/documents/{document_id}/extract-tasks", response_model=RunOut, status_code=202)
@limiter.limit("10/minute")
def extract_tasks(
    request: Request,
    project_id: int,
    document_id: int,
    body: ExtractRequest,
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
    )
    db.add(run)
    db.commit()
    reference = body.reference_date or as_utc(document.created_at).date()
    background.add_task(run_extraction_job, run.id, body.provider, reference)
    return run


@router.get("/extraction-runs", response_model=list[RunOut])
def list_runs(project_id: int, db: DbSession, user: User = Manager, document_id: int | None = None):
    project = get_accessible_project(db, user, project_id)
    query = select(ExtractionRun).where(ExtractionRun.project_id == project.id)
    if document_id is not None:
        query = query.where(ExtractionRun.document_id == document_id)
    return db.scalars(query.order_by(ExtractionRun.id.desc()).limit(50)).all()


@router.get("/tasks", response_model=list[TaskOut])
def list_tasks(
    project_id: int,
    db: DbSession,
    user: CurrentUser,
    status: TaskStatus | None = None,
    review_state: ReviewState | None = None,
    owner_id: int | None = None,
    mine: bool = False,
    document_id: int | None = None,
    due_before: date | None = None,
    overdue: bool = False,
):
    project = get_accessible_project(db, user, project_id)
    query = _base_query().where(Task.project_id == project.id)
    if user.role == Role.MEMBER.value:
        # members never see unreviewed AI output, and only the tasks assigned to them
        query = query.where(Task.review_state == "confirmed", Task.owner_user_id == user.id)
    elif review_state:
        query = query.where(Task.review_state == review_state)
    if status:
        query = query.where(Task.status == status)
    if mine:
        query = query.where(Task.owner_user_id == user.id)
    elif owner_id is not None:
        query = query.where(Task.owner_user_id == owner_id)
    if document_id is not None:
        query = query.where(Task.document_id == document_id)
    if due_before:
        query = query.where(Task.due_date <= due_before)
    if overdue:
        query = query.where(Task.due_date < date.today(), Task.status != "done")
    query = query.order_by(case((Task.due_date.is_(None), 1), else_=0), Task.due_date, Task.id)
    return [_to_out(*row) for row in db.execute(query).all()]


@router.post("/tasks", response_model=TaskOut, status_code=201)
def create_task(project_id: int, body: TaskCreate, db: DbSession, user: User = Manager):
    project = get_accessible_project(db, user, project_id)
    owner = _resolve_owner(db, project, body.owner_user_id)
    task = Task(
        workspace_id=project.workspace_id,
        project_id=project.id,
        title=body.title,
        description=body.description,
        owner_user_id=owner.id if owner else None,
        owner_name=owner.full_name if owner else body.owner_name,
        due_date=body.due_date,
        priority=body.priority,
        status=body.status,
        review_state="confirmed",
        source="manual",
        created_by=user.id,
    )
    db.add(task)
    db.commit()
    return _load(db, project, task.id)


@router.post("/tasks/review")
def review_tasks(project_id: int, body: ReviewRequest, db: DbSession, user: User = Manager):
    project = get_accessible_project(db, user, project_id)
    result = db.execute(
        update(Task)
        .where(Task.id.in_(body.ids), Task.project_id == project.id)
        .values(review_state=body.review_state, updated_at=utcnow())
    )
    db.commit()
    return {"updated": result.rowcount}


@router.get("/tasks/{task_id}", response_model=TaskOut)
def get_task(project_id: int, task_id: int, db: DbSession, user: CurrentUser):
    project = get_accessible_project(db, user, project_id)
    task = _load(db, project, task_id)
    if user.role == Role.MEMBER.value and (task.review_state != "confirmed" or task.owner_user_id != user.id):
        raise HTTPException(404, "Task not found")
    return task


@router.patch("/tasks/{task_id}", response_model=TaskOut)
def update_task(
    project_id: int, task_id: int, body: TaskUpdate, db: DbSession, user: CurrentUser
):
    project = get_accessible_project(db, user, project_id)
    task = db.get(Task, task_id)
    if task is None or task.project_id != project.id:
        raise HTTPException(404, "Task not found")
    data = body.model_dump(exclude_unset=True)

    if user.role == Role.MEMBER.value and (set(data) - {"status"} or task.owner_user_id != user.id or task.review_state != "confirmed"):
        raise HTTPException(403, "Team members can only update the status of their own tasks")

    for field in ("title", "status", "review_state"):
        if field in data and data[field] is None:
            raise HTTPException(422, f"{field} cannot be null")

    if "owner_user_id" in data:
        owner = _resolve_owner(db, project, data.pop("owner_user_id"))
        task.owner_user_id = owner.id if owner else None
        if owner and "owner_name" not in data:
            task.owner_name = owner.full_name
    for field, value in data.items():
        setattr(task, field, value)
    db.commit()
    return _load(db, project, task.id)


@router.delete("/tasks/{task_id}", status_code=204)
def delete_task(project_id: int, task_id: int, db: DbSession, user: User = Manager):
    project = get_accessible_project(db, user, project_id)
    task = db.get(Task, task_id)
    if task is None or task.project_id != project.id:
        raise HTTPException(404, "Task not found")
    db.delete(task)
    db.commit()
