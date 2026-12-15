import json
import re
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Project, User, Workspace
from app.llm.router import run_chat
from app.services.arabic import is_mostly_arabic, not_found_message
from app.services.ingestion.transcribe import format_timestamp
from app.services.qa.prompts import ANSWER_SCHEMA, build_messages
from app.services.retrieval.search import SearchHit, hybrid_search

NOT_FOUND_MESSAGE = "I couldn't find this in the project documents."
CITATION = re.compile(r"\[(\d{1,2})\]")


def refusal(question: str) -> str:
    """The not-found message, in Arabic when the question is in Arabic."""
    return not_found_message() if is_mostly_arabic(question) else NOT_FOUND_MESSAGE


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
    filename = hit.document.filename
    start = getattr(hit.chunk, "start_seconds", None)
    if hit.document.file_type == "audio" and start is not None:
        return f"{filename}, at {format_timestamp(start)}"
    page = hit.chunk.page_number
    return f"{filename}, p. {page}" if page else filename


def _parse_structured(text: str) -> dict | None:
    candidates = [text]
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        candidates.append(match.group(0))
    for candidate in candidates:
        try:
            data = json.loads(candidate)
        except ValueError:
            continue
        if isinstance(data, dict) and isinstance(data.get("found"), bool):
            return data
    return None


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
        return Answer(refusal(question), found=False, grounded=False)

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
        temperature=0.0,
        max_tokens=700,
        json_schema=ANSWER_SCHEMA,
    )
    meta = {
        "retrieved": len(used),
        "provider": result.provider,
        "model": result.model,
        "latency_ms": result.latency_ms,
        "fallback_used": result.fallback_used,
    }

    text = result.text.strip()
    data = _parse_structured(text)
    if data is not None:
        found = data["found"]
        answer_text = str(data.get("answer") or "").strip()
        ids = data.get("source_ids") or []
        declared = [i for i in ids if isinstance(i, int) and not isinstance(i, bool)]
    else:  # a plain-text reply from a model that ignored the JSON format
        found = not text.upper().startswith("NOT_FOUND")
        answer_text = text
        declared = []

    cited = declared + [int(n) for n in CITATION.findall(answer_text)]
    markers = sorted({m for m in cited if 1 <= m <= len(used)})
    if not (found and answer_text and markers):
        # An answer that cites no real source is never shown.
        return Answer(refusal(question), found=False, grounded=False, **meta)

    citations = [Citation(marker, used[marker - 1]) for marker in markers]
    return Answer(answer_text, found=True, grounded=True, citations=citations, **meta)
