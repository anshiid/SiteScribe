import re

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.arabic import fold_arabic

BATCH = 500


def ensure_fts(db: Session) -> None:
    db.execute(
        text(
            "CREATE VIRTUAL TABLE IF NOT EXISTS chunk_fts "
            "USING fts5(text, tokenize='unicode61 remove_diacritics 2')"
        )
    )


def add_chunks(db: Session, rows: list[tuple[int, str]]) -> None:
    """rows are (chunk_id, text). The FTS rowid is the chunk id."""
    if not rows:
        return
    ensure_fts(db)
    db.execute(
        text("INSERT INTO chunk_fts(rowid, text) VALUES (:id, :text)"),
        [{"id": chunk_id, "text": fold_arabic(body)} for chunk_id, body in rows],
    )


def remove_chunks(db: Session, chunk_ids: list[int]) -> None:
    ensure_fts(db)
    for start in range(0, len(chunk_ids), BATCH):
        batch = chunk_ids[start : start + BATCH]
        placeholders = ", ".join(f":p{i}" for i in range(len(batch)))
        params = {f"p{i}": chunk_id for i, chunk_id in enumerate(batch)}
        db.execute(text(f"DELETE FROM chunk_fts WHERE rowid IN ({placeholders})"), params)


def clear_project(db: Session, project_id: int) -> None:
    ensure_fts(db)
    db.execute(
        text(
            "DELETE FROM chunk_fts WHERE rowid IN "
            "(SELECT id FROM document_chunks WHERE project_id = :project_id)"
        ),
        {"project_id": project_id},
    )


def search(
    db: Session, project_id: int, workspace_id: int, query: str, limit: int
) -> list[tuple[int, float]]:
    terms = [t for t in re.findall(r"\w+", fold_arabic(query)) if any(ch.isalnum() for ch in t)][:32]
    if not terms:
        return []
    ensure_fts(db)
    match = " OR ".join(f'"{term}"' for term in terms)
    rows = db.execute(
        text(
            "SELECT chunk_fts.rowid AS chunk_id, bm25(chunk_fts) AS score "
            "FROM chunk_fts JOIN document_chunks c ON c.id = chunk_fts.rowid "
            "WHERE chunk_fts MATCH :match AND c.project_id = :project_id "
            "AND c.workspace_id = :workspace_id ORDER BY score LIMIT :limit"
        ),
        {"match": match, "project_id": project_id, "workspace_id": workspace_id, "limit": limit},
    ).all()
    return [(int(row.chunk_id), float(row.score)) for row in rows]
