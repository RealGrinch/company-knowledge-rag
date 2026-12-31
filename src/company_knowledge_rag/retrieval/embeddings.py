from __future__ import annotations

import hashlib
import logging
from typing import Protocol

import numpy as np

from company_knowledge_rag.config import Settings
from company_knowledge_rag.textutil import tokenize

logger = logging.getLogger(__name__)


class Embedder(Protocol):
    name: str

    def embed_queries(self, texts: list[str]) -> np.ndarray: ...

    def embed_passages(self, texts: list[str]) -> np.ndarray: ...


class HashEmbedder:
    """Deterministic multilingual hashing vectors. No model download, works offline."""

    name = "hash"

    def __init__(self, dim: int = 384) -> None:
        self.dim = dim

    def embed_queries(self, texts: list[str]) -> np.ndarray:
        return self._embed(texts)

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        return self._embed(texts)

    def _embed(self, texts: list[str]) -> np.ndarray:
        matrix = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row, text in enumerate(texts):
            features = tokenize(text)
            grams = _char_grams(text)
            for feature in features + grams:
                digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
                index = int.from_bytes(digest[:4], "little") % self.dim
                sign = 1.0 if digest[4] % 2 == 0 else -1.0
                matrix[row, index] += sign
            norm = np.linalg.norm(matrix[row])
            if norm > 0:
                matrix[row] /= norm
        return matrix


class LocalEmbedder:
    name = "local"

    def __init__(self, model_name: str) -> None:
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name
        self.model = SentenceTransformer(model_name)
        self.name = f"local:{model_name}"

    def embed_queries(self, texts: list[str]) -> np.ndarray:
        prefixed = [f"query: {text}" for text in texts]
        return self._encode(prefixed)

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        prefixed = [f"passage: {text}" for text in texts]
        return self._encode(prefixed)

    def _encode(self, texts: list[str]) -> np.ndarray:
        vectors = self.model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return np.asarray(vectors, dtype=np.float32)


def _char_grams(text: str, n: int = 3) -> list[str]:
    compact = "".join(ch for ch in text.lower().replace("ё", "е") if ch.isalnum())
    if len(compact) < n:
        return [compact] if compact else []
    return [compact[i : i + n] for i in range(len(compact) - n + 1)]


def build_embedder(settings: Settings) -> Embedder:
    backend = settings.embedding_backend.lower()
    if backend == "hash":
        return HashEmbedder()
    if backend == "local":
        return LocalEmbedder(settings.embedding_model)
    if backend == "auto":
        try:
            return LocalEmbedder(settings.embedding_model)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Локальные эмбеддинги недоступны (%s), используется hash", exc)
            return HashEmbedder()
    raise ValueError(f"Неизвестный EMBEDDING_BACKEND: {settings.embedding_backend}")
