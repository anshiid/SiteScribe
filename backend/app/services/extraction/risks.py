import logging
from dataclasses import dataclass

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.timeutil import utcnow
from app.db.models import (
    Document,
    DocumentChunk,
    ExtractionRun,
    ProjectMember,
    Risk,
    User,
    Workspace,
)
from app.db.session import SessionLocal
from app.llm.router import AllProvidersFailed, ExternalAIDisabled, run_chat
from app.services.extraction.owners import match_owner
from app.services.extraction.risk_prompts import RISK_SCHEMA, build_messages
from app.services.extraction.tasks import _fail, _load_json, _similar
from app.services.extraction.verify import (
    has_risk_language,
    name_supported,
    quote_supported,
)

logger = logging.getLogger(__name__)

CATEGORIES = {"schedule", "cost", "safety", "quality", "resource", "other"}
SEVERITIES = {"low", "medium", "high"}


@dataclass
class RiskCandidate:
    title: str
    description: str
    category: str
    severity: str
    owner: str
    quote: str
    chunk_id: int


def parse_risks(text: str) -> list[dict] | None:
    """The raw risk dicts from a model reply, or None when the reply is unusable."""
    data = _load_json(text)
    if not isinstance(data, dict) or not isinstance(data.get("risks"), list):
        return None
    return [item for item in data["risks"] if isinstance(item, dict)]


def _clean_item(item: dict, chunk: DocumentChunk) -> RiskCandidate | None:
    """Validate one risk against its source text. None means it was dropped."""
    title = str(item.get("title") or "").strip()[:300]
    quote = str(item.get("quote") or "").strip()
    if not title or not quote_supported(quote, chunk.text) or not has_risk_language(quote):
        return None
    owner = str(item.get("owner") or "").strip()[:120]
    if owner and not name_supported(owner, chunk.text):
        owner = ""
    category = str(item.get("category") or "").strip().lower()
    severity = str(item.get("severity") or "").strip().lower()
    return RiskCandidate(
        title=title,
        description=str(item.get("description") or "").strip()[:1000],
        category=category if category in CATEGORIES else "other",
        severity=severity if severity in SEVERITIES else "medium",
        owner=owner,
        quote=quote,
        chunk_id=chunk.id,
    )


def _extract_risks(db: Session, run: ExtractionRun, prefer: str) -> None:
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

    candidates: list[RiskCandidate] = []
    dropped = 0
    for chunk in chunks:
        result = run_chat(
            db,
            workspace=workspace,
            user_id=run.requested_by,
            task="extract_risks",
            task_weight="light",
            messages=build_messages(chunk.text),
            prefer=prefer,
            temperature=0.0,
            max_tokens=1000,
            json_schema=RISK_SCHEMA,
        )
        run.provider, run.model = result.provider, result.model
        items = parse_risks(result.text)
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

    # Unreviewed suggestions are replaced; confirmed and rejected risks are kept.
    db.execute(
        delete(Risk).where(
            Risk.document_id == document.id, Risk.source == "ai", Risk.review_state == "suggested"
        )
    )
    kept = list(db.scalars(select(Risk).where(Risk.document_id == document.id)))
    created = 0
    for candidate in candidates:
        if any(_similar(candidate.title, candidate.owner, r.title, r.owner_name) for r in kept):
            continue
        owner = match_owner(candidate.owner, members)
        db.add(
            Risk(
                workspace_id=run.workspace_id,
                project_id=run.project_id,
                title=candidate.title,
                description=candidate.description or None,
                category=candidate.category,
                severity=candidate.severity,
                status="open",
                review_state="suggested",
                source="ai",
                owner_name=candidate.owner or None,
                owner_user_id=owner.id if owner else None,
                document_id=document.id,
                chunk_id=candidate.chunk_id,
                source_quote=candidate.quote,
                created_by=run.requested_by,
            )
        )
        created += 1
    run.tasks_found = created  # for risk runs this counts risks
    run.status = "done"
    run.finished_at = utcnow()
    db.commit()


def run_risk_extraction(db: Session, run_id: int, prefer: str) -> None:
    run = db.get(ExtractionRun, run_id)
    if run is None:
        return
    try:
        _extract_risks(db, run, prefer)
    except ExternalAIDisabled:
        _fail(db, run_id, "External AI is not enabled for this workspace.")
    except AllProvidersFailed as exc:
        _fail(db, run_id, f"The AI model is unavailable ({'; '.join(exc.attempts)})")
    except Exception:
        logger.exception("Risk extraction failed for run %s", run_id)
        _fail(db, run_id, "Unexpected error while extracting risks.")


def run_risk_extraction_job(run_id: int, prefer: str) -> None:
    """Entry point for background tasks: uses its own database session."""
    with SessionLocal() as db:
        run_risk_extraction(db, run_id, prefer)

