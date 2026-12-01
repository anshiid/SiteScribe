from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Document, DocumentChunk, Project
from app.services.retrieval import keyword
from app.services.retrieval.embeddings import get_embedder
from app.services.retrieval.vector_store import get_store

RRF_K = 60
CANDIDATES = 20


@dataclass
class SearchHit:
    chunk: DocumentChunk
    document: Document
    score: float
    vector_rank: int | None
    keyword_rank: int | None
    vector_score: float | None


def hybrid_search(
    db: Session,
    project: Project,
    query: str,
    top_k: int = 5,
    doc_type: str | None = None,
) -> list[SearchHit]:
    embedder = get_embedder()
    store = get_store(project.id, embedder.dim, embedder.name)
    vector_hits = store.search(embedder.embed_query(query), CANDIDATES)
    keyword_hits = keyword.search(db, project.id, project.workspace_id, query, CANDIDATES)

    vector_rank = {chunk_id: rank for rank, (chunk_id, _) in enumerate(vector_hits, start=1)}
    vector_score = dict(vector_hits)
    keyword_rank = {chunk_id: rank for rank, (chunk_id, _) in enumerate(keyword_hits, start=1)}

    fused: dict[int, float] = {}
    for ranks in (vector_rank, keyword_rank):
        for chunk_id, rank in ranks.items():
            fused[chunk_id] = fused.get(chunk_id, 0.0) + 1.0 / (RRF_K + rank)
    ordered = sorted(fused, key=fused.__getitem__, reverse=True)
    if not ordered:
        return []

    rows = db.execute(
        select(DocumentChunk, Document)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            DocumentChunk.id.in_(ordered),
            DocumentChunk.project_id == project.id,
            DocumentChunk.workspace_id == project.workspace_id,
            Document.status == "ready",
        )
    ).all()
    found = {chunk.id: (chunk, document) for chunk, document in rows}

    hits: list[SearchHit] = []
    for chunk_id in ordered:
        if chunk_id not in found:
            continue
        chunk, document = found[chunk_id]
        if doc_type and document.doc_type != doc_type:
            continue
        hits.append(
            SearchHit(
                chunk=chunk,
                document=document,
                score=fused[chunk_id],
                vector_rank=vector_rank.get(chunk_id),
                keyword_rank=keyword_rank.get(chunk_id),
                vector_score=vector_score.get(chunk_id),
            )
        )
        if len(hits) == top_k:
            break
    return hits
