from __future__ import annotations

from company_knowledge_rag.config import Settings
from company_knowledge_rag.ingest.pipeline import index_directory
from company_knowledge_rag.llm.extractive import ExtractiveProvider
from company_knowledge_rag.llm.factory import build_provider
from company_knowledge_rag.models import Answer, Citation, RetrievedChunk
from company_knowledge_rag.prompts import REFUSAL_TEXT, SYSTEM_PROMPT, build_user_prompt
from company_knowledge_rag.retrieval.hybrid import HybridRetriever
from company_knowledge_rag.retrieval.store import ChunkStore
from company_knowledge_rag.textutil import content_tokens, excerpt


class KnowledgeBase:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.provider = build_provider(settings)
        self.retriever = HybridRetriever(settings)

    def ensure_index(self) -> None:
        store = ChunkStore(self.settings.storage_dir)
        if store.is_ready():
            self.retriever.reload()
            return
        self.reindex()

    def reindex(self, data_dir=None) -> dict:
        stats = index_directory(self.settings, data_dir=data_dir)
        self.retriever.reload()
        return stats

    def sources(self) -> list[dict]:
        seen: dict[str, dict] = {}
        for chunk in self.retriever.store.chunks():
            item = seen.setdefault(
                chunk.filename,
                {
                    "filename": chunk.filename,
                    "source": chunk.source,
                    "pages": set(),
                    "sections": set(),
                    "chunks": 0,
                },
            )
            item["chunks"] += 1
            if chunk.page is not None:
                item["pages"].add(chunk.page)
            if chunk.section:
                item["sections"].add(chunk.section)
        result = []
        for item in seen.values():
            result.append(
                {
                    "filename": item["filename"],
                    "source": item["source"],
                    "pages": sorted(item["pages"]),
                    "sections": sorted(item["sections"]),
                    "chunks": item["chunks"],
                }
            )
        result.sort(key=lambda row: row["filename"])
        return result

    def ask(self, question: str) -> Answer:
        question = question.strip()
        if not question:
            return Answer(
                question=question,
                text="Задайте вопрос по документам компании.",
                refused=True,
                provider=self.provider.name,
            )
        self.ensure_index()
        hits = self.retriever.search(question)
        if not hits or not _answerable(question, hits, self.settings.min_answer_coverage):
            return Answer(
                question=question,
                text=REFUSAL_TEXT,
                refused=True,
                citations=_citations_from_hits(hits[:2]) if hits else [],
                provider=self.provider.name,
                hits=_hit_payload(hits),
            )

        if isinstance(self.provider, ExtractiveProvider):
            text, citations = self.provider.answer(question, hits)
            refused = text.startswith(REFUSAL_TEXT[:40])
            return Answer(
                question=question,
                text=text,
                refused=refused,
                citations=citations,
                provider=self.provider.name,
                hits=_hit_payload(hits),
            )

        contexts = [
            (index, _label(hit), hit.chunk.text) for index, hit in enumerate(hits, start=1)
        ]
        raw = self.provider.complete(SYSTEM_PROMPT, build_user_prompt(question, contexts))
        refused = _looks_like_refusal(raw)
        citations = [] if refused else _citations_from_hits(hits)
        return Answer(
            question=question,
            text=raw,
            refused=refused,
            citations=citations,
            provider=self.provider.name,
            hits=_hit_payload(hits),
        )


def _answerable(question: str, hits: list[RetrievedChunk], min_coverage: float) -> bool:
    query_terms = set(content_tokens(question))
    if not query_terms:
        return False
    corpus_terms: set[str] = set()
    for hit in hits:
        corpus_terms.update(content_tokens(hit.chunk.text))
    coverage = len(query_terms & corpus_terms) / len(query_terms)
    return coverage >= min_coverage


def _citations_from_hits(hits: list[RetrievedChunk]) -> list[Citation]:
    citations: list[Citation] = []
    for index, hit in enumerate(hits, start=1):
        citations.append(
            Citation(
                n=index,
                filename=hit.chunk.filename,
                source=hit.chunk.source,
                page=hit.chunk.page,
                section=hit.chunk.section,
                excerpt=excerpt(hit.chunk.text),
            )
        )
    return citations


def _hit_payload(hits: list[RetrievedChunk]) -> list[dict]:
    payload = []
    for hit in hits:
        payload.append(
            {
                "id": hit.chunk.id,
                "filename": hit.chunk.filename,
                "page": hit.chunk.page,
                "section": hit.chunk.section,
                "score": round(hit.score, 4),
                "excerpt": excerpt(hit.chunk.text),
            }
        )
    return payload


def _label(hit: RetrievedChunk) -> str:
    parts = [hit.chunk.filename]
    if hit.chunk.page is not None:
        parts.append(f"стр. {hit.chunk.page}")
    if hit.chunk.section:
        parts.append(hit.chunk.section)
    return ", ".join(parts)


def _looks_like_refusal(text: str) -> bool:
    lowered = text.lower()
    markers = (
        "нет достаточных сведений",
        "в документах нет",
        "недостаточно сведений",
        "не могу ответить",
    )
    return any(marker in lowered for marker in markers)
