import logging

from sqlalchemy import case, delete, select
from sqlalchemy.orm import Session

from app.core.timeutil import utcnow
from app.db.models import (
    Document,
    DocumentChunk,
    ExtractionRun,
    Task,
    TaskDependency,
    Workspace,
)
from app.db.session import SessionLocal
from app.llm.router import AllProvidersFailed, ExternalAIDisabled, run_chat
from app.services.analysis.graph import active_edges, would_create_cycle
from app.services.extraction.dependency_prompts import DEPENDENCY_SCHEMA, build_messages
from app.services.extraction.tasks import _fail, _load_json
from app.services.extraction.verify import (
    has_dependency_cue,
    quote_supported,
    title_coverage,
)

logger = logging.getLogger(__name__)

MAX_TASKS = 40  # keeps the task list inside a small model's context window
MIN_TITLE_COVERAGE = 0.5  # the quote must mention most of both task titles
CLOSE_MATCH = 0.2  # prerequisites this close to the best match are kept


def parse_dependencies(text: str) -> list[dict] | None:
    """The raw dependency dicts from a model reply, or None when the reply is unusable."""
    data = _load_json(text)
    if not isinstance(data, dict) or not isinstance(data.get("dependencies"), list):
        return None
    return [item for item in data["dependencies"] if isinstance(item, dict)]


def _best_prerequisite(first: int, quote: str, titles: dict[int, str]) -> tuple[int, float]:
    """The known task (other than `first`) that the quote talks about most."""
    scored = [(title_coverage(title, quote), task_id) for task_id, title in titles.items() if task_id != first]
    score, task_id = max(scored, key=lambda pair: pair[0])
    return task_id, score


def _as_id(value) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _extract_dependencies(db: Session, run: ExtractionRun, prefer: str) -> None:
    document = db.get(Document, run.document_id)
    workspace = db.get(Workspace, run.workspace_id)
    chunks = list(
        db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document.id)
            .order_by(DocumentChunk.chunk_index)
        )
    )
    rows = db.execute(
        select(Task.id, Task.title)
        .where(Task.project_id == run.project_id, Task.review_state != "rejected")
        .order_by(case((Task.document_id == document.id, 0), else_=1), Task.id)
        .limit(MAX_TASKS)
    ).all()
    tasks = [(row.id, row.title) for row in rows]
    titles = dict(tasks)
    known = set(titles)

    found: dict[tuple[int, int], str] = {}
    dropped = 0
    if len(tasks) >= 2:
        for chunk in chunks:
            result = run_chat(
                db,
                workspace=workspace,
                user_id=run.requested_by,
                task="extract_dependencies",
                task_weight="light",
                messages=build_messages(chunk.text, tasks),
                prefer=prefer,
                temperature=0.0,
                max_tokens=800,
                json_schema=DEPENDENCY_SCHEMA,
            )
            run.provider, run.model = result.provider, result.model
            items = parse_dependencies(result.text)
            if items is None:
                run.chunks_failed += 1
            else:
                options: dict[tuple[int, str], list[tuple[int, float]]] = {}
                for item in items:
                    first = _as_id(item.get("task_id"))
                    second = _as_id(item.get("depends_on_id"))
                    quote = str(item.get("quote") or "").strip()
                    if (
                        first not in known
                        or second not in known
                        or first == second
                        or not quote_supported(quote, chunk.text)
                    ):
                        dropped += 1
                        continue
                    # The quoted sentence itself must talk about both tasks.
                    if not has_dependency_cue(quote):
                        dropped += 1
                        continue
                    coverage_first = title_coverage(titles[first], quote)
                    coverage_second = title_coverage(titles[second], quote)
                    if min(coverage_first, coverage_second) < MIN_TITLE_COVERAGE:
                        dropped += 1
                        continue
                    better, better_score = _best_prerequisite(first, quote, titles)
                    if better != second and better_score - coverage_second >= CLOSE_MATCH:
                        second, coverage_second = better, better_score
                    if any(other == second for other, _ in options.get((first, quote), [])):
                        dropped += 1
                        continue
                    options.setdefault((first, quote), []).append((second, coverage_second))
                for (first, quote), candidates in options.items():
                    best = max(score for _, score in candidates)
                    for second, score in candidates:
                        if score >= best - CLOSE_MATCH:
                            found.setdefault((first, second), quote)
                        else:
                            dropped += 1
            run.chunks_processed += 1
            run.dropped = dropped
            db.commit()

    # Unreviewed suggestions are replaced; confirmed, manual and rejected links are kept.
    db.execute(
        delete(TaskDependency).where(
            TaskDependency.document_id == document.id,
            TaskDependency.source == "ai",
            TaskDependency.review_state == "suggested",
        )
    )
    existing = {
        (link.task_id, link.depends_on_task_id)
        for link in db.scalars(
            select(TaskDependency).where(TaskDependency.project_id == run.project_id)
        )
    }
    edges = active_edges(db, run.project_id)
    created = 0
    for (first, second), quote in found.items():
        if (first, second) in existing:
            continue
        if would_create_cycle(edges, first, second):
            dropped += 1
            continue
        db.add(
            TaskDependency(
                workspace_id=run.workspace_id,
                project_id=run.project_id,
                task_id=first,
                depends_on_task_id=second,
                review_state="suggested",
                source="ai",
                document_id=document.id,
                source_quote=quote,
                created_by=run.requested_by,
            )
        )
        edges.append((first, second))
        created += 1
    run.dropped = dropped
    run.tasks_found = created  # for dependency runs this counts links
    run.status = "done"
    run.finished_at = utcnow()
    db.commit()


def run_dependency_extraction(db: Session, run_id: int, prefer: str) -> None:
    run = db.get(ExtractionRun, run_id)
    if run is None:
        return
    try:
        _extract_dependencies(db, run, prefer)
    except ExternalAIDisabled:
        _fail(db, run_id, "External AI is not enabled for this workspace.")
    except AllProvidersFailed as exc:
        _fail(db, run_id, f"The AI model is unavailable ({'; '.join(exc.attempts)})")
    except Exception:
        logger.exception("Dependency extraction failed for run %s", run_id)
        _fail(db, run_id, "Unexpected error while extracting dependencies.")


def run_dependency_extraction_job(run_id: int, prefer: str) -> None:
    """Entry point for background tasks: uses its own database session."""
    with SessionLocal() as db:
        run_dependency_extraction(db, run_id, prefer)
