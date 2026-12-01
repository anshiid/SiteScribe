import hashlib
import re
import threading
from functools import lru_cache

import numpy as np

from app.core.config import settings

_encode_lock = threading.Lock()


class EmbeddingUnavailable(Exception):
    """The embedding model could not be loaded."""


class HashEmbedder:
    """Tiny dependency-free embedder for tests and CI. Hashes words into a fixed-size vector."""

    name = "hash-v1"
    dim = 256

    def _embed(self, text: str) -> np.ndarray:
        vector = np.zeros(self.dim, dtype="float32")
        for word in re.findall(r"\w+", text.lower()):
            digest = hashlib.blake2b(word.encode("utf-8"), digest_size=8).digest()
            vector[int.from_bytes(digest, "big") % self.dim] += 1.0
        norm = np.linalg.norm(vector)
        return vector / norm if norm else vector

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype="float32")
        return np.vstack([self._embed(text) for text in texts])

    def embed_query(self, text: str) -> np.ndarray:
        return self._embed(text)


class SentenceTransformerEmbedder:
    def __init__(self, model_name: str):
        try:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(model_name, device="cpu")
            probe = self._model.encode(["test"], normalize_embeddings=True)
        except Exception as exc:
            raise EmbeddingUnavailable(
                "The embedding model could not be loaded. The first run needs an internet "
                "connection to download it; after that, reprocess the document."
            ) from exc
        self.name = model_name
        self.dim = int(probe.shape[1])
        self._e5 = "e5" in model_name.lower()

    def _prefixed(self, texts: list[str], kind: str) -> list[str]:
        return [f"{kind}: {text}" for text in texts] if self._e5 else texts

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype="float32")
        with _encode_lock:
            vectors = self._model.encode(
                self._prefixed(texts, "passage"),
                batch_size=16,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
        return vectors.astype("float32")

    def embed_query(self, text: str) -> np.ndarray:
        with _encode_lock:
            vectors = self._model.encode(
                self._prefixed([text], "query"),
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
        return vectors[0].astype("float32")


@lru_cache(maxsize=1)
def get_embedder():
    if settings.embedding_backend == "hash":
        return HashEmbedder()
    return SentenceTransformerEmbedder(settings.embedding_model)
