from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from sqlalchemy import delete, select

from app.api.deps import CurrentUser, DbSession, require_roles
from app.core.rate_limit import limiter
from app.db.models import Document, DocumentChunk, Project, Role, User
from app.schemas.document import ChunkOut, DocumentOut
from app.services.access import get_accessible_project
from app.services.ingestion.pipeline import run_ingestion_job
from app.services.ingestion.storage import (
    delete_file,
    detect_kind,
    safe_filename,
    save_upload,
)
from app.services.retrieval.indexing import purge_document_index

router = APIRouter(prefix="/projects/{project_id}/documents", tags=["documents"])

Manager = Depends(require_roles(Role.ADMIN, Role.MANAGER))
DocType = Literal["document", "meeting_notes"]


def _get_document(db, project: Project, document_id: int) -> Document:
    document = db.get(Document, document_id)
    if document is None or document.project_id != project.id:
        raise HTTPException(404, "Document not found")
    return document


@router.post("", response_model=DocumentOut, status_code=202)
@limiter.limit("20/minute")
def upload_document(
    request: Request,
    project_id: int,
    background: BackgroundTasks,
    db: DbSession,
    user: CurrentUser,
    file: UploadFile,
    doc_type: Annotated[DocType, Form()] = "document",
):
    project = get_accessible_project(db, user, project_id)
    display_name = safe_filename(file.filename or "upload")
    suffix, kind = detect_kind(display_name)
    saved = save_upload(file, project.workspace_id, project.id, suffix, kind)

    duplicate = db.scalar(
        select(Document.id).where(
            Document.project_id == project.id, Document.sha256 == saved.sha256
        )
    )
    if duplicate is not None:
        delete_file(saved.relative_path)
        raise HTTPException(409, "This file was already uploaded to the project")

    document = Document(
        workspace_id=project.workspace_id,
        project_id=project.id,
        uploaded_by=user.id,
        filename=display_name,
        stored_path=saved.relative_path,
        file_type=kind,
        doc_type=doc_type,
        size_bytes=saved.size,
        sha256=saved.sha256,
    )
    db.add(document)
    db.commit()
    background.add_task(run_ingestion_job, document.id)
    return document


@router.get("", response_model=list[DocumentOut])
def list_documents(project_id: int, db: DbSession, user: CurrentUser):
    project = get_accessible_project(db, user, project_id)
    query = (
        select(Document)
        .where(Document.project_id == project.id)
        .order_by(Document.created_at.desc(), Document.id.desc())
    )
    return db.scalars(query).all()


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(project_id: int, document_id: int, db: DbSession, user: CurrentUser):
    project = get_accessible_project(db, user, project_id)
    return _get_document(db, project, document_id)


@router.get("/{document_id}/chunks", response_model=list[ChunkOut])
def list_chunks(
    project_id: int,
    document_id: int,
    db: DbSession,
    user: CurrentUser,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    project = get_accessible_project(db, user, project_id)
    document = _get_document(db, project, document_id)
    query = (
        select(DocumentChunk)
        .where(DocumentChunk.document_id == document.id)
        .order_by(DocumentChunk.chunk_index)
        .limit(limit)
        .offset(offset)
    )
    return db.scalars(query).all()


@router.post("/{document_id}/reprocess", response_model=DocumentOut, status_code=202)
def reprocess_document(
    project_id: int,
    document_id: int,
    background: BackgroundTasks,
    db: DbSession,
    user: User = Manager,
):
    project = get_accessible_project(db, user, project_id)
    document = _get_document(db, project, document_id)
    document.status = "pending"
    document.error = None
    db.commit()
    background.add_task(run_ingestion_job, document.id)
    return document


@router.delete("/{document_id}", status_code=204)
def delete_document(project_id: int, document_id: int, db: DbSession, user: User = Manager):
    project = get_accessible_project(db, user, project_id)
    document = _get_document(db, project, document_id)
    stored_path = document.stored_path
    purge_document_index(db, document.id)
    db.delete(document)
    db.commit()
    delete_file(stored_path)
