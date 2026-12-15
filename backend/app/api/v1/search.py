from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.deps import CurrentUser, DbSession, require_roles
from app.core.rate_limit import limiter
from app.db.models import Role, User
from app.schemas.search import SearchHitOut, SearchRequest
from app.services.access import get_accessible_project
from app.services.qa.answering import citation_label
from app.services.retrieval.embeddings import EmbeddingUnavailable
from app.services.retrieval.indexing import reindex_project
from app.services.retrieval.search import SearchHit, hybrid_search

router = APIRouter(prefix="/projects/{project_id}", tags=["search"])

Manager = Depends(require_roles(Role.ADMIN, Role.MANAGER))


def _to_out(hit: SearchHit) -> SearchHitOut:
    page = hit.chunk.page_number
    filename = hit.document.filename
    return SearchHitOut(
        chunk_id=hit.chunk.id,
        document_id=hit.document.id,
        filename=filename,
        doc_type=hit.document.doc_type,
        page_number=page,
        citation=citation_label(hit),
        text=hit.chunk.text,
        score=round(hit.score, 5),
        vector_rank=hit.vector_rank,
        keyword_rank=hit.keyword_rank,
        vector_score=round(hit.vector_score, 4) if hit.vector_score is not None else None,
    )


@router.post("/search", response_model=list[SearchHitOut])
@limiter.limit("60/minute")
def search_project(
    request: Request, project_id: int, body: SearchRequest, db: DbSession, user: CurrentUser
):
    project = get_accessible_project(db, user, project_id)
    try:
        hits = hybrid_search(db, project, body.query, body.top_k, body.doc_type)
    except EmbeddingUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    return [_to_out(hit) for hit in hits]


@router.post("/reindex")
def reindex(project_id: int, db: DbSession, user: User = Manager):
    project = get_accessible_project(db, user, project_id)
    try:
        count = reindex_project(db, project.id, project.workspace_id)
    except EmbeddingUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    return {"chunks_indexed": count}
