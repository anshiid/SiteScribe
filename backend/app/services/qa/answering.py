import re
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Project, User, Workspace
from app.llm.router import run_chat
from app.services.qa.prompts import build_messages
from app.services.retrieval.search import SearchHit, hybrid_search

NOT_FOUND_MESSAGE = "I couldn't find this in the project documents."
CITATION = re.compile(r"\[(\d{1,2})\]")


@dataclass
class Citation:
    marker: int
    hit: SearchHit


@dataclass
class Answer:
    answer: str
    found: bool
    grounded: bool
    citations: list[Citation] = field(default_factory=list)
    retrieved: int = 0
    provider: str | None = None
    model: str | None = None
    latency_ms: int | None = None
    fallback_used: bool = False


def citation_label(hit: SearchHit) -> str:
    page = hit.chunk.page_number
    filename = hit.document.filename
    return f"{filename}, p. {page}" if page else filename


def answer_question(
    db: Session,
    project: Project,
    user: User,
    question: str,
    top_k: int,
    doc_type: str | None,
    prefer: str,
) -> Answer:
    hits = hybrid_search(db, project, question, top_k, doc_type)
    if settings.min_vector_score > 0:
        hits = [
            hit
            for hit in hits
            if hit.keyword_rank is not None or (hit.vector_score or 0.0) >= settings.min_vector_score
        ]
    if not hits:
        return Answer(NOT_FOUND_MESSAGE, found=False, grounded=False)

    messages, used = build_messages(question, hits)
    workspace = db.get(Workspace, user.workspace_id)
    result = run_chat(
        db,
        workspace=workspace,
        user_id=user.id,
        task="ask",
        task_weight="heavy",
        messages=messages,
        prefer=prefer,
        temperature=0.1,
        max_tokens=600,
    )
    meta = {
        "retrieved": len(used),
        "provider": result.provider,
        "model": result.model,
        "latency_ms": result.latency_ms,
        "fallback_used": result.fallback_used,
    }

    text = result.text.strip()
    if not text or text.upper().startswith("NOT_FOUND"):
        return Answer(NOT_FOUND_MESSAGE, found=False, grounded=False, **meta)

    markers = sorted({int(n) for n in CITATION.findall(text) if 1 <= int(n) <= len(used)})
    citations = [Citation(marker, used[marker - 1]) for marker in markers]
    return Answer(text, found=True, grounded=bool(citations), citations=citations, **meta)
