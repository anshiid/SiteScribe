import numpy as np
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import DocumentChunk
from app.services.retrieval import keyword
from app.services.retrieval.embeddings import get_embedder
from app.services.retrieval.vector_store import (
    drop_store,
    get_existing_store,
    get_store,
)

BATCH_SIZE = 32


def index_chunks(db: Session, chunks: list[DocumentChunk]) -> None:
    """Embed chunks and add them to the vector index and the keyword index."""
    if not chunks:
        return
    embedder = get_embedder()
    store = get_store(chunks[0].project_id, embedder.dim, embedder.name)
    for start in range(0, len(chunks), BATCH_SIZE):
        batch = chunks[start : start + BATCH_SIZE]
        vectors = embedder.embed_passages([chunk.text for chunk in batch])
        store.add(np.array([chunk.id for chunk in batch], dtype="int64"), vectors)
    store.save()
    keyword.add_chunks(db, [(chunk.id, chunk.text) for chunk in chunks])
    for chunk in chunks:
        chunk.embedding_id = chunk.id


def purge_document_index(db: Session, document_id: int) -> None:
    """Remove a document's chunks from the vector index, keyword index and database."""
    rows = db.execute(
        select(DocumentChunk.id, DocumentChunk.project_id).where(
            DocumentChunk.document_id == document_id
        )
    ).all()
    if rows:
        ids = [row.id for row in rows]
        store = get_existing_store(rows[0].project_id)
        if store is not None:
            store.remove(np.array(ids, dtype="int64"))
            store.save()
        keyword.remove_chunks(db, ids)
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))


def reindex_project(db: Session, project_id: int, workspace_id: int) -> int:
    """Rebuild both indexes for a project from its stored chunks."""
    chunks = list(
        db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.project_id == project_id, DocumentChunk.workspace_id == workspace_id)
            .order_by(DocumentChunk.id)
        )
    )
    get_embedder()  # fail early if the model is unavailable
    drop_store(project_id)
    keyword.clear_project(db, project_id)
    index_chunks(db, chunks)
    db.commit()
    return len(chunks)
