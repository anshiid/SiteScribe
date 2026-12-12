import json
import logging
import re
from dataclasses import dataclass
from datetime import date
from difflib import SequenceMatcher

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.timeutil import utcnow
from app.db.models import (
    Document,
    DocumentChunk,
    ExtractionRun,
    ProjectMember,
    Task,
    User,
    Workspace,
)
from app.db.session import SessionLocal
from app.llm.router import AllProvidersFailed, ExternalAIDisabled, run_chat
from app.services.extraction.dates import resolve_due
from app.services.extraction.owners import match_owner, normalize_name, owner_from_text
from app.services.extraction.prompts import TASK_SCHEMA, build_messages
from app.services.extraction.verify import (
    is_hedged,
    name_supported,
    phrase_supported,
    quote_supported,
)

logger = logging.getLogger(__name__)

PRIORITIES = {"high", "medium", "low"}
SIMILAR_TITLE = 0.85


@dataclass
class Candidate:
    title: str
    owner: str
    due_text: str
    priority: str | None
    quote: str
    chunk_id: int


def _load_json(text: str):
    attempts = [text, *re.findall(r"\{.*\}", text, re.DOTALL)[:1]]
    for attempt in attempts:
        try:
            return json.loads(attempt)
        except ValueError:
            continue
    return None


def parse_tasks(text: str) -> list[dict] | None:
    """The raw task dicts from a model reply, or None when the reply is unusable."""
    data = _load_json(text)
    if not isinstance(data, dict) or not isinstance(data.get("tasks"), list):
        return None
    return [item for item in data["tasks"] if isinstance(item, dict)]


def _clean_item(item: dict, chunk: DocumentChunk) -> Candidate | None:
    """Validate one task against its source text. None means it was dropped."""
    title = str(item.get("title") or "").strip()[:300]
    quote = str(item.get("quote") or "").strip()
    if not title or not quote_supported(quote, chunk.text):
        return None
    owner = str(item.get("owner") or "").strip()[:120]
    if owner and not name_supported(owner, chunk.text):
        owner = ""
    due_text = str(item.get("due_text") or "").strip()[:160]
    if due_text and not phrase_supported(due_text, chunk.text):
        due_text = ""
    priority = str(item.get("priority") or "").strip().lower()
    return Candidate(
        title=title,
        owner=owner,
        due_text=due_text,
        priority=priority if priority in PRIORITIES else None,
        quote=quote,
        chunk_id=chunk.id,
    )


def _similar(title_a: str, owner_a: str | None, title_b: str, owner_b: str | None) -> bool:
    a, b = normalize_name(owner_a or ""), normalize_name(owner_b or "")
    if a and b and a != b:
        return False
    return SequenceMatcher(None, title_a.lower(), title_b.lower()).ratio() >= SIMILAR_TITLE


def _fail(db: Session, run_id: int, message: str) -> None:
    db.rollback()
    run = db.get(ExtractionRun, run_id)
    if run is None:
        return
    run.status = "failed"
    run.error = message[:300]
    run.finished_at = utcnow()
    db.commit()


def _extract(db: Session, run: ExtractionRun, prefer: str, reference: date) -> None:
    document = db.get(Document, run.document_id)
    workspace = db.get(Workspace, run.workspace_id)
    chunks = list(
        db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document.id)
            .order_by(DocumentChunk.chunk_index)
        )
    )
    members = list(
        db.scalars(
            select(User)
            .join(ProjectMember, ProjectMember.user_id == User.id)
            .where(ProjectMember.project_id == run.project_id, User.is_active.is_(True))
        )
    )

    candidates: list[Candidate] = []
    dropped = 0
    for chunk in chunks:
        result = run_chat(
            db,
            workspace=workspace,
            user_id=run.requested_by,
            task="extract_tasks",
            task_weight="light",
            messages=build_messages(chunk.text),
            prefer=prefer,
            temperature=0.0,
            max_tokens=900,
            json_schema=TASK_SCHEMA,
        )
        run.provider, run.model = result.provider, result.model
        items = parse_tasks(result.text)
        if items is None:
            run.chunks_failed += 1
        else:
            for item in items:
                candidate = _clean_item(item, chunk)
                if candidate is None:
                    dropped += 1
                elif not any(
                    _similar(candidate.title, candidate.owner, other.title, other.owner)
                    for other in candidates
                ):
                    candidates.append(candidate)
        run.chunks_processed += 1
        run.dropped = dropped
        db.commit()

    # Unreviewed suggestions are replaced; confirmed and rejected tasks are kept.
    db.execute(
        delete(Task).where(
            Task.document_id == document.id, Task.source == "ai", Task.review_state == "suggested"
        )
    )
    kept = list(db.scalars(select(Task).where(Task.document_id == document.id)))
    created = 0
    for candidate in candidates:
        if any(_similar(candidate.title, candidate.owner, t.title, t.owner_name) for t in kept):
            continue
        owner = match_owner(candidate.owner, members)
        if owner is None and not candidate.owner:
            owner = owner_from_text(candidate.quote, members)
        if owner is None and not candidate.owner and not candidate.due_text and is_hedged(candidate.quote):
            dropped += 1
            continue
        db.add(
            Task(
                workspace_id=run.workspace_id,
                project_id=run.project_id,
                title=candidate.title,
                owner_name=candidate.owner or (owner.full_name if owner else None),
                owner_user_id=owner.id if owner else None,
                due_date=resolve_due(candidate.due_text, reference),
                due_text=candidate.due_text or None,
                priority=candidate.priority,
                status="open",
                review_state="suggested",
                source="ai",
                document_id=document.id,
                chunk_id=candidate.chunk_id,
                source_quote=candidate.quote,
                created_by=run.requested_by,
            )
        )
        created += 1
    run.dropped = dropped
    run.tasks_found = created
    run.status = "done"
    run.finished_at = utcnow()
    db.commit()


def run_extraction(db: Session, run_id: int, prefer: str, reference: date) -> None:
    run = db.get(ExtractionRun, run_id)
    if run is None:
        return
    try:
        _extract(db, run, prefer, reference)
    except ExternalAIDisabled:
        _fail(db, run_id, "External AI is not enabled for this workspace.")
    except AllProvidersFailed as exc:
        _fail(db, run_id, f"The AI model is unavailable ({'; '.join(exc.attempts)})")
    except Exception:
        logger.exception("Task extraction failed for run %s", run_id)
        _fail(db, run_id, "Unexpected error while extracting tasks.")


def run_extraction_job(run_id: int, prefer: str, reference: date) -> None:
    """Entry point for background tasks: uses its own database session."""
    with SessionLocal() as db:
        run_extraction(db, run_id, prefer, reference)

