from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from rank_bm25 import BM25Okapi

from company_knowledge_rag.config import Settings
from company_knowledge_rag.models import Chunk, RetrievedChunk
from company_knowledge_rag.retrieval.embeddings import Embedder, build_embedder
from company_knowledge_rag.retrieval.store import ChunkStore
from company_knowledge_rag.session import chunk_matches_filter
from company_knowledge_rag.textutil import content_tokens, tokenize


@dataclass(slots=True)
class RetrievalResult:
    hits: list[RetrievedChunk]
    chunks_before_filter: int = 0
    chunks_after_filter: int = 0
    retrieved_before_filter: int = 0
    retrieved_after_filter: int = 0
    reranked: bool = False
    filters: dict[str, str] = field(default_factory=dict)
    filter_fallback: bool = False


class HybridRetriever:
    def __init__(self, settings: Settings, embedder: Embedder | None = None) -> None:
        self.settings = settings
        self.store = ChunkStore(settings.storage_dir)
        self.embedder = embedder or build_embedder(settings)
        self._chunks: list[Chunk] = []
        self._vectors = np.zeros((0, 0), dtype=np.float32)
        self._bm25: BM25Okapi | None = None
        self.reload()

    def reload(self) -> None:
        self._chunks = self.store.chunks()
        self._vectors = self.store.vectors()
        corpus = [tokenize(chunk.text) or ["_"] for chunk in self._chunks]
        self._bm25 = BM25Okapi(corpus) if corpus else None

    @property
    def ready(self) -> bool:
        return bool(self._chunks)

    def search(
        self,
        query: str,
        top_k: int | None = None,
        metadata_filter: dict[str, str] | None = None,
    ) -> list[RetrievedChunk]:
        return self.retrieve(query, top_k=top_k, metadata_filter=metadata_filter).hits

    def retrieve(
        self,
        query: str,
        top_k: int | None = None,
        metadata_filter: dict[str, str] | None = None,
    ) -> RetrievalResult:
        empty = RetrievalResult(hits=[], filters=dict(metadata_filter or {}))
        if not self._chunks or self._bm25 is None:
            return empty
        limit = top_k or self.settings.retrieval_top_k
        candidates = max(self.settings.retrieval_candidates, limit)
        query_tokens = tokenize(query) or ["_"]
        bm25_scores = np.asarray(self._bm25.get_scores(query_tokens), dtype=np.float32)
        query_vec = self.embedder.embed_queries([query])[0]
        if self._vectors.size == 0:
            dense_scores = np.zeros_like(bm25_scores)
        else:
            dense_scores = self._vectors @ query_vec

        bm25_order = list(np.argsort(-bm25_scores))
        dense_order = list(np.argsort(-dense_scores))
        fused = _rrf(bm25_order, dense_order, k=60)

        ranked = sorted(fused.items(), key=lambda item: item[1], reverse=True)[:candidates]
        hits = [
            RetrievedChunk(
                chunk=self._chunks[index],
                score=float(score),
                bm25_rank=bm25_order.index(index) + 1,
                dense_rank=dense_order.index(index) + 1,
            )
            for index, score in ranked
        ]
        retrieved_before = len(hits)
        filters = dict(metadata_filter or {})
        chunks_before = len(self._chunks)
        allowed_ids = {
            chunk.id for chunk in self._chunks if chunk_matches_filter(chunk, filters)
        }
        chunks_after = len(allowed_ids) if filters else chunks_before
        filter_fallback = False
        if filters:
            filtered_hits = [hit for hit in hits if hit.chunk.id in allowed_ids]
            if filtered_hits:
                hits = filtered_hits
            else:
                filter_fallback = True
        retrieved_after = len(hits)
        reranked = False
        if self.settings.rerank:
            hits = _rerank(query, hits)
            reranked = True
        return RetrievalResult(
            hits=hits[:limit],
            chunks_before_filter=chunks_before,
            chunks_after_filter=chunks_after,
            retrieved_before_filter=retrieved_before,
            retrieved_after_filter=retrieved_after if not filter_fallback else retrieved_before,
            reranked=reranked,
            filters=filters,
            filter_fallback=filter_fallback,
        )


def _rrf(first: list[int], second: list[int], k: int) -> dict[int, float]:
    scores: dict[int, float] = {}
    for rank, index in enumerate(first, start=1):
        scores[index] = scores.get(index, 0.0) + 1.0 / (k + rank)
    for rank, index in enumerate(second, start=1):
        scores[index] = scores.get(index, 0.0) + 1.0 / (k + rank)
    return scores


def _rerank(query: str, hits: list[RetrievedChunk]) -> list[RetrievedChunk]:
    query_terms = set(content_tokens(query))
    if not query_terms:
        return hits
    rescored: list[RetrievedChunk] = []
    max_score = max((hit.score for hit in hits), default=1.0) or 1.0
    for hit in hits:
        chunk_terms = set(content_tokens(hit.chunk.text))
        overlap = len(query_terms & chunk_terms) / len(query_terms)
        score = 0.65 * (hit.score / max_score) + 0.35 * overlap
        rescored.append(
            RetrievedChunk(
                chunk=hit.chunk,
                score=score,
                bm25_rank=hit.bm25_rank,
                dense_rank=hit.dense_rank,
            )
        )
    rescored.sort(key=lambda item: item.score, reverse=True)
    return rescored
