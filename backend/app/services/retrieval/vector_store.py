import json
import os
import threading
from pathlib import Path

import faiss
import numpy as np

from app.core.config import settings

_lock = threading.Lock()
_stores: dict[int, "ProjectVectorStore"] = {}


def _dir() -> Path:
    path = Path(settings.index_dir)
    path.mkdir(parents=True, exist_ok=True)
    return path


class ProjectVectorStore:
    """Exact cosine search (normalized vectors, inner product) for one project."""

    def __init__(self, project_id: int, dim: int, model: str, index=None):
        self.project_id = project_id
        self.dim = dim
        self.model = model
        self.lock = threading.RLock()
        self.index = index if index is not None else faiss.IndexIDMap2(faiss.IndexFlatIP(dim))

    def add(self, ids: np.ndarray, vectors: np.ndarray) -> None:
        with self.lock:
            self.index.remove_ids(ids)  # never keep duplicate ids
            self.index.add_with_ids(np.ascontiguousarray(vectors, dtype="float32"), ids)

    def remove(self, ids: np.ndarray) -> None:
        with self.lock:
            self.index.remove_ids(np.asarray(ids, dtype="int64"))

    def search(self, vector: np.ndarray, k: int) -> list[tuple[int, float]]:
        with self.lock:
            if self.index.ntotal == 0:
                return []
            query = np.ascontiguousarray(vector.reshape(1, -1), dtype="float32")
            scores, ids = self.index.search(query, k)
        return [(int(i), float(s)) for i, s in zip(ids[0], scores[0], strict=False) if i != -1]

    def save(self) -> None:
        directory = _dir()
        index_path = directory / f"project_{self.project_id}.faiss"
        meta_path = directory / f"project_{self.project_id}.json"
        with self.lock:
            tmp_path = directory / f"project_{self.project_id}.faiss.tmp"
            faiss.write_index(self.index, str(tmp_path))
            os.replace(tmp_path, index_path)
            meta_path.write_text(json.dumps({"model": self.model, "dim": self.dim}))


def _open(project_id: int, dim: int, model: str) -> ProjectVectorStore:
    directory = _dir()
    index_path = directory / f"project_{project_id}.faiss"
    meta_path = directory / f"project_{project_id}.json"
    if index_path.exists() and meta_path.exists():
        meta = json.loads(meta_path.read_text())
        if meta.get("model") == model and meta.get("dim") == dim:
            return ProjectVectorStore(project_id, dim, model, faiss.read_index(str(index_path)))
    return ProjectVectorStore(project_id, dim, model)


def get_store(project_id: int, dim: int, model: str) -> ProjectVectorStore:
    with _lock:
        store = _stores.get(project_id)
        if store is not None and store.dim == dim and store.model == model:
            return store
        store = _open(project_id, dim, model)
        _stores[project_id] = store
        return store


def get_existing_store(project_id: int) -> ProjectVectorStore | None:
    """Used for deletions, so removing data never needs the embedding model."""
    with _lock:
        store = _stores.get(project_id)
        if store is not None:
            return store
        meta_path = _dir() / f"project_{project_id}.json"
        if not meta_path.exists():
            return None
        meta = json.loads(meta_path.read_text())
        store = _open(project_id, meta["dim"], meta["model"])
        _stores[project_id] = store
        return store


def drop_store(project_id: int) -> None:
    with _lock:
        _stores.pop(project_id, None)
        for name in (f"project_{project_id}.faiss", f"project_{project_id}.json"):
            (_dir() / name).unlink(missing_ok=True)


def reset_all() -> None:
    """Forget every index. Used by tests."""
    with _lock:
        _stores.clear()
        for path in _dir().glob("project_*"):
            path.unlink(missing_ok=True)
