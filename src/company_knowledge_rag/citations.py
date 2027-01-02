from __future__ import annotations

from company_knowledge_rag.models import Chunk, Citation, RetrievedChunk
from company_knowledge_rag.retrieval.embeddings import Embedder
from company_knowledge_rag.textutil import content_tokens, excerpt


def citations_from_hits(hits: list[RetrievedChunk]) -> list[Citation]:
    citations: list[Citation] = []
    for index, hit in enumerate(hits, start=1):
        citations.append(citation_from_chunk(index, hit.chunk))
    return citations


def citation_from_chunk(number: int, chunk: Chunk) -> Citation:
    return Citation(
        n=number,
        filename=chunk.filename,
        source=chunk.source,
        page=chunk.page,
        section=chunk.section,
        excerpt=excerpt(_chunk_body(chunk)),
        chunk_id=chunk.id,
        supported=True,
        heading_path=list(chunk.heading_path),
    )


def _chunk_body(chunk: Chunk) -> str:
    text = chunk.text
    if chunk.heading_path:
        prefix = " > ".join(chunk.heading_path)
        if text.startswith(prefix):
            text = text[len(prefix) :].lstrip()
    for title in reversed(chunk.heading_path or ([chunk.section] if chunk.section else [])):
        if title and text.lower().startswith(title.lower()):
            text = text[len(title) :].lstrip(" \n:-")
    return text or chunk.text


def validate_citations(
    claim: str,
    citations: list[Citation],
    chunks_by_id: dict[str, Chunk],
    embedder: Embedder | None = None,
    min_lexical: float = 0.18,
    min_cosine: float = 0.22,
) -> tuple[list[Citation], list[dict]]:
    kept: list[Citation] = []
    report: list[dict] = []
    next_number = 1
    for citation in citations:
        chunk = chunks_by_id.get(citation.chunk_id or "")
        exists = chunk is not None
        supported = False
        lexical = 0.0
        cosine = 0.0
        if chunk is not None:
            lexical = lexical_support(claim, chunk.text)
            cosine = embedding_support(claim, chunk.text, embedder)
            supported = lexical >= min_lexical or cosine >= min_cosine or _has_token_overlap(claim, chunk.text)
        report.append(
            {
                "n": citation.n,
                "chunk_id": citation.chunk_id,
                "filename": citation.filename,
                "exists": exists,
                "supported": supported,
                "lexical": round(lexical, 4),
                "cosine": round(cosine, 4),
            }
        )
        if not exists or not supported:
            continue
        citation.n = next_number
        citation.supported = True
        citation.excerpt = excerpt(_chunk_body(chunk))
        kept.append(citation)
        next_number += 1
    return kept, report


def lexical_support(claim: str, chunk_text: str) -> float:
    claim_terms = set(content_tokens(claim))
    if not claim_terms:
        return 0.0
    chunk_terms = set(content_tokens(chunk_text))
    return len(claim_terms & chunk_terms) / len(claim_terms)


def embedding_support(claim: str, chunk_text: str, embedder: Embedder | None) -> float:
    if embedder is None or not claim.strip() or not chunk_text.strip():
        return 0.0
    query = embedder.embed_queries([claim])[0]
    passage = embedder.embed_passages([chunk_text])[0]
    return float(query @ passage)


def _has_token_overlap(claim: str, chunk_text: str) -> bool:
    claim_terms = set(content_tokens(claim))
    if not claim_terms:
        return False
    return bool(claim_terms & set(content_tokens(chunk_text)))
