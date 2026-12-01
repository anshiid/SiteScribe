import logging

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.timeutil import utcnow
from app.db.models import Document, DocumentChunk
from app.db.session import SessionLocal
from app.services.ingestion.chunking import chunk_text, normalize_text
from app.services.ingestion.extractors import ExtractionError, extract
from app.services.ingestion.storage import absolute_path

logger = logging.getLogger(__name__)

NO_TEXT_MESSAGE = (
    "No readable text was found. Scanned documents need OCR, which is not enabled yet."
)


def _mark_failed(db: Session, document_id: int, message: str) -> None:
    document = db.get(Document, document_id)
    if document is None:
        return
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
    document.status = "failed"
    document.error = message
    document.chunk_count = 0
    document.processed_at = utcnow()
    db.commit()


def process_document(db: Session, document_id: int) -> None:
    document = db.get(Document, document_id)
    if document is None:
        return
    document.status = "processing"
    document.error = None
    db.commit()

    try:
        extracted = extract(absolute_path(document.stored_path), document.file_type)
        db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
        count = 0
        for page_number, text in extracted.pages:
            for piece in chunk_text(normalize_text(text)):
                db.add(
                    DocumentChunk(
                        document_id=document.id,
                        project_id=document.project_id,
                        workspace_id=document.workspace_id,
                        chunk_index=count,
                        page_number=page_number,
                        text=piece,
                    )
                )
                count += 1
        if count == 0:
            raise ExtractionError(NO_TEXT_MESSAGE)
        document.status = "ready"
        document.page_count = extracted.page_count
        document.chunk_count = count
        document.error = None
        document.processed_at = utcnow()
        db.commit()
    except ExtractionError as exc:
        db.rollback()
        _mark_failed(db, document_id, str(exc))
    except Exception:
        logger.exception("Ingestion failed for document %s", document_id)
        db.rollback()
        _mark_failed(db, document_id, "Unexpected error while processing this document.")


def run_ingestion_job(document_id: int) -> None:
    """Entry point for background tasks: uses its own database session."""
    with SessionLocal() as db:
        process_document(db, document_id)
