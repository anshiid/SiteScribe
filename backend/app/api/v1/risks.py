from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy import case, select, update

from app.api.deps import CurrentUser, DbSession, require_roles
from app.core.rate_limit import limiter
from app.core.timeutil import utcnow
from app.db.models import (
    Document,
    DocumentChunk,
    ExtractionRun,
    Project,
    Risk,
    Role,
    User,
    Workspace,
)
from app.llm.router import external_available
from app.schemas.risk import (
    ReviewState,
    RiskCategory,
    RiskCreate,
    RiskExtractRequest,
    RiskOut,
    RiskSeverity,
    RiskStatus,
    RiskUpdate,
)
from app.schemas.task import ReviewRequest, RunOut
from app.services.access import get_accessible_project, is_project_member
from app.services.extraction.risks import run_risk_extraction_job

router = APIRouter(prefix="/projects/{project_id}", tags=["risks"])

Manager = Depends(require_roles(Role.ADMIN, Role.MANAGER))
STALE_RUN = timedelta(minutes=30)


def _base_query():
    return (
        select(Risk, Document.filename, DocumentChunk.page_number)
        .outerjoin(Document, Document.id == Risk.document_id)
        .outerjoin(DocumentChunk, DocumentChunk.id == Risk.chunk_id)
    )


def _to_out(risk: Risk, filename: str | None, page: int | None) -> RiskOut:
    out = RiskOut.model_validate(risk)
    if filename:
        out.citation = f"{filename}, p. {page}" if page else filename
    return out


def _load(db, project: Project, risk_id: int) -> RiskOut:
    row = db.execute(_base_query().where(Risk.id == risk_id, Risk.project_id == project.id)).first()
    if row is None:
        raise HTTPException(404, "Risk not found")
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


@router.post("/documents/{document_id}/extract-risks", response_model=RunOut, status_code=202)
@limiter.limit("10/minute")
def extract_risks(
    request: Request,
    project_id: int,
    document_id: int,
    body: RiskExtractRequest,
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
        kind="risks",
    )
    db.add(run)
    db.commit()
    background.add_task(run_risk_extraction_job, run.id, body.provider)
    return run


@router.get("/risks", response_model=list[RiskOut])
def list_risks(
    project_id: int,
    db: DbSession,
    user: CurrentUser,
    status: RiskStatus | None = None,
    severity: RiskSeverity | None = None,
    category: RiskCategory | None = None,
    review_state: ReviewState | None = None,
    document_id: int | None = None,
):
    project = get_accessible_project(db, user, project_id)
    query = _base_query().where(Risk.project_id == project.id)
    if user.role == Role.MEMBER.value:
        query = query.where(Risk.review_state == "confirmed")  # members never see unreviewed AI output
    elif review_state:
        query = query.where(Risk.review_state == review_state)
    if status:
        query = query.where(Risk.status == status)
    if severity:
        query = query.where(Risk.severity == severity)
    if category:
        query = query.where(Risk.category == category)
    if document_id is not None:
        query = query.where(Risk.document_id == document_id)
    rank = case((Risk.severity == "high", 0), (Risk.severity == "medium", 1), else_=2)
    query = query.order_by(rank, Risk.id.desc())
    return [_to_out(*row) for row in db.execute(query).all()]


@router.post("/risks", response_model=RiskOut, status_code=201)
def create_risk(project_id: int, body: RiskCreate, db: DbSession, user: User = Manager):
    project = get_accessible_project(db, user, project_id)
    owner = _resolve_owner(db, project, body.owner_user_id)
    risk = Risk(
        workspace_id=project.workspace_id,
        project_id=project.id,
        title=body.title,
        description=body.description,
        category=body.category,
        severity=body.severity,
        status=body.status,
        review_state="confirmed",
        source="manual",
        owner_user_id=owner.id if owner else None,
        owner_name=owner.full_name if owner else body.owner_name,
        mitigation=body.mitigation,
        created_by=user.id,
    )
    db.add(risk)
    db.commit()
    return _load(db, project, risk.id)


@router.post("/risks/review")
def review_risks(project_id: int, body: ReviewRequest, db: DbSession, user: User = Manager):
    project = get_accessible_project(db, user, project_id)
    result = db.execute(
        update(Risk)
        .where(Risk.id.in_(body.ids), Risk.project_id == project.id)
        .values(review_state=body.review_state, updated_at=utcnow())
    )
    db.commit()
    return {"updated": result.rowcount}


@router.get("/risks/{risk_id}", response_model=RiskOut)
def get_risk(project_id: int, risk_id: int, db: DbSession, user: CurrentUser):
    project = get_accessible_project(db, user, project_id)
    risk = _load(db, project, risk_id)
    if user.role == Role.MEMBER.value and risk.review_state != "confirmed":
        raise HTTPException(404, "Risk not found")
    return risk


@router.patch("/risks/{risk_id}", response_model=RiskOut)
def update_risk(
    project_id: int, risk_id: int, body: RiskUpdate, db: DbSession, user: User = Manager
):
    project = get_accessible_project(db, user, project_id)
    risk = db.get(Risk, risk_id)
    if risk is None or risk.project_id != project.id:
        raise HTTPException(404, "Risk not found")
    data = body.model_dump(exclude_unset=True)
    for field in ("title", "category", "severity", "status", "review_state"):
        if field in data and data[field] is None:
            raise HTTPException(422, f"{field} cannot be null")
    if "owner_user_id" in data:
        owner = _resolve_owner(db, project, data.pop("owner_user_id"))
        risk.owner_user_id = owner.id if owner else None
        if owner and "owner_name" not in data:
            risk.owner_name = owner.full_name
    for field, value in data.items():
        setattr(risk, field, value)
    db.commit()
    return _load(db, project, risk.id)


@router.delete("/risks/{risk_id}", status_code=204)
def delete_risk(project_id: int, risk_id: int, db: DbSession, user: User = Manager):
    project = get_accessible_project(db, user, project_id)
    risk = db.get(Risk, risk_id)
    if risk is None or risk.project_id != project.id:
        raise HTTPException(404, "Risk not found")
    db.delete(risk)
    db.commit()
