from fastapi import APIRouter, HTTPException, Request

from app.api.deps import CurrentUser, DbSession
from app.core.rate_limit import limiter
from app.llm.router import AllProvidersFailed, ExternalAIDisabled
from app.schemas.ask import AskRequest, AskResponse, CitationOut
from app.services.access import get_accessible_project
from app.services.qa.answering import answer_question, citation_label
from app.services.retrieval.embeddings import EmbeddingUnavailable

router = APIRouter(prefix="/projects/{project_id}", tags=["ask"])


@router.post("/ask", response_model=AskResponse)
@limiter.limit("20/minute")
def ask_project(
    request: Request, project_id: int, body: AskRequest, db: DbSession, user: CurrentUser
):
    project = get_accessible_project(db, user, project_id)
    try:
        result = answer_question(
            db, project, user, body.question, body.top_k, body.doc_type, body.provider
        )
    except ExternalAIDisabled:
        raise HTTPException(403, "External AI is not enabled for this workspace") from None
    except AllProvidersFailed as exc:
        detail = "; ".join(exc.attempts)
        raise HTTPException(503, f"The AI model is unavailable ({detail}). Is Ollama running?") from exc
    except EmbeddingUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc

    return AskResponse(
        answer=result.answer,
        found=result.found,
        grounded=result.grounded,
        citations=[
            CitationOut(
                marker=citation.marker,
                document_id=citation.hit.document.id,
                filename=citation.hit.document.filename,
                page_number=citation.hit.chunk.page_number,
                citation=citation_label(citation.hit),
                text=citation.hit.chunk.text,
            )
            for citation in result.citations
        ],
        retrieved=result.retrieved,
        provider=result.provider,
        model=result.model,
        latency_ms=result.latency_ms,
        fallback_used=result.fallback_used,
    )
