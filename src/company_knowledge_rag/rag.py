from __future__ import annotations

import json
import re
from typing import Any

from company_knowledge_rag.citations import (
    citation_from_chunk,
    citations_from_hits,
    validate_citations,
)
from company_knowledge_rag.config import Settings
from company_knowledge_rag.decompose import Decomposition, decompose_question
from company_knowledge_rag.ingest.pipeline import index_directory
from company_knowledge_rag.llm.extractive import ExtractiveProvider, rank_sentences
from company_knowledge_rag.llm.factory import build_provider
from company_knowledge_rag.models import Answer, Chunk, Citation, PartAnswer, RetrievedChunk
from company_knowledge_rag.prompts import (
    CONFLICT_TEXT,
    PART_ABSTAIN_TEXT,
    REFUSAL_TEXT,
    STRUCTURED_SYSTEM_PROMPT,
    build_structured_prompt,
)
from company_knowledge_rag.retrieval.hybrid import HybridRetriever
from company_knowledge_rag.retrieval.store import ChunkStore
from company_knowledge_rag.session import EntityCatalog, SessionStore, resolve_entities
from company_knowledge_rag.textutil import content_tokens, excerpt
from company_knowledge_rag.trace import RequestTrace

_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")
_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


class KnowledgeBase:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.provider = build_provider(settings)
        self.retriever = HybridRetriever(settings)
        self.sessions = SessionStore(settings.storage_dir)
        self.catalog = EntityCatalog.from_chunks(self.retriever.store.chunks())

    def ensure_index(self) -> None:
        store = ChunkStore(self.settings.storage_dir)
        if store.is_ready():
            self.retriever.reload()
            self.catalog = EntityCatalog.from_chunks(self.retriever.store.chunks())
            return
        self.reindex()

    def reindex(self, data_dir=None) -> dict:
        stats = index_directory(self.settings, data_dir=data_dir)
        self.retriever.reload()
        self.catalog = EntityCatalog.from_chunks(self.retriever.store.chunks())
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

    def ask(
        self,
        question: str,
        session_id: str | None = None,
        debug: bool = False,
    ) -> Answer:
        question = question.strip()
        session_key = (session_id or "default").strip() or "default"
        trace = RequestTrace()
        if not question:
            return Answer(
                question=question,
                text="Задайте вопрос по документам компании.",
                refused=True,
                provider=self.provider.name,
                session_id=session_key,
                trace=trace.to_dict() if debug else None,
            )

        self.ensure_index()
        indexed = self.retriever.store.chunks()
        trace.add(
            "extraction",
            ok=bool(indexed),
            lost_evidence=not indexed,
            files=len({chunk.filename for chunk in indexed}),
            chunks=len(indexed),
        )
        headed = sum(1 for chunk in indexed if chunk.heading_path)
        trace.add(
            "chunking",
            ok=bool(indexed),
            lost_evidence=not indexed,
            chunks=len(indexed),
            with_heading_path=headed,
        )

        decomposition = decompose_question(question, self.provider)
        trace.add(
            "decomposition",
            method=decomposition.method,
            parts=decomposition.parts,
            context=decomposition.context,
        )

        state = self.sessions.get(session_key)
        resolution_query = " ".join(
            bit for bit in (decomposition.context, question) if bit
        )
        resolution = resolve_entities(resolution_query, state, self.catalog)
        self.sessions.save(state)
        trace.add(
            "session",
            session_id=session_key,
            recognized=resolution.recognized,
            reused=resolution.reused,
            ambiguous=resolution.ambiguous,
            entities=resolution.entities,
            filters=resolution.filters,
        )

        queries = decomposition.retrieval_queries()
        parts: list[PartAnswer] = []
        chunks_by_id = {chunk.id: chunk for chunk in indexed}
        for part_question, retrieval_query in zip(decomposition.parts, queries, strict=True):
            search_query = retrieval_query
            if len(decomposition.parts) > 1:
                search_query = f"{decomposition.original} {retrieval_query}"
            parts.append(
                self._answer_part(
                    part_question=part_question,
                    retrieval_query=retrieval_query,
                    search_query=search_query,
                    filters=resolution.filters,
                    chunks_by_id=chunks_by_id,
                    trace=trace,
                    multi=len(decomposition.parts) > 1,
                )
            )

        text = _compose_answer(question, decomposition, parts)
        refused = all(part.status == "not_found" for part in parts) if parts else True
        citations = _merge_citations(parts)
        hits = [hit for part in parts for hit in part.hits]
        return Answer(
            question=question,
            text=text,
            refused=refused,
            citations=citations,
            provider=self.provider.name,
            hits=hits,
            parts=parts,
            session_id=session_key,
            entities=dict(resolution.entities),
            trace=trace.to_dict() if debug else None,
        )

    def _answer_part(
        self,
        part_question: str,
        retrieval_query: str,
        search_query: str,
        filters: dict[str, str],
        chunks_by_id: dict[str, Chunk],
        trace: RequestTrace,
        multi: bool,
    ) -> PartAnswer:
        retrieved = self.retriever.retrieve(search_query, metadata_filter=filters or None)
        hits = retrieved.hits
        trace.add(
            "retrieval",
            part=part_question,
            query=search_query,
            hits=len(hits),
            lost_evidence=not hits,
            ok=bool(hits),
        )
        trace.add(
            "filter",
            part=part_question,
            filters=retrieved.filters,
            chunks_before_filter=retrieved.chunks_before_filter,
            chunks_after_filter=retrieved.chunks_after_filter,
            retrieved_before_filter=retrieved.retrieved_before_filter,
            retrieved_after_filter=retrieved.retrieved_after_filter,
            fallback=retrieved.filter_fallback,
            lost_evidence=bool(retrieved.filters)
            and retrieved.retrieved_before_filter > 0
            and retrieved.retrieved_after_filter == 0
            and not retrieved.filter_fallback,
        )
        overlap_after = _best_overlap(part_question, hits)
        trace.add(
            "rerank",
            part=part_question,
            enabled=retrieved.reranked,
            top_overlap=round(overlap_after, 4),
            lost_evidence=bool(hits) and overlap_after == 0,
        )

        if not hits or not _answerable(part_question, hits, self.settings.min_answer_coverage):
            trace.add(
                "generation",
                part=part_question,
                status="not_found",
                reason="insufficient_coverage",
                lost_evidence=True,
            )
            return _abstain_part(part_question, hits, multi=multi)

        if _is_conflicting(part_question, hits, filters):
            citations = citations_from_hits(hits[:2])
            citations, report = validate_citations(
                part_question, citations, chunks_by_id, self.retriever.embedder
            )
            trace.add("generation", part=part_question, status="conflicting")
            trace.add(
                "citation_check",
                part=part_question,
                kept=len(citations),
                dropped=sum(1 for item in report if not item["supported"] or not item["exists"]),
                report=report,
            )
            return PartAnswer(
                question=part_question,
                status="conflicting",
                text=_conflict_text(hits),
                citations=citations,
                hits=_hit_payload(hits),
            )

        if isinstance(self.provider, ExtractiveProvider):
            text, citations = self.provider.answer(part_question, hits)
            refused = text.startswith(REFUSAL_TEXT[:40])
            status = "not_found" if refused else "answered"
        else:
            text, citations, status = self._generate_structured(part_question, hits)
            if status == "not_found" and _answerable(
                part_question, hits, self.settings.min_answer_coverage
            ):
                # Do not trust a NOT_FOUND string when retrieved chunks still cover the question.
                fallback_text, fallback_citations = ExtractiveProvider().answer(part_question, hits)
                if not fallback_text.startswith(REFUSAL_TEXT[:40]):
                    text, citations, status = fallback_text, fallback_citations, "answered"
                    trace.add(
                        "generation",
                        part=part_question,
                        status="answered",
                        reason="not_found_overridden_by_evidence",
                    )

        citations, report = validate_citations(
            f"{part_question} {text}",
            citations,
            chunks_by_id,
            self.retriever.embedder,
        )
        dropped = [item for item in report if not item["exists"] or not item["supported"]]
        trace.add(
            "citation_check",
            part=part_question,
            kept=len(citations),
            dropped=len(dropped),
            report=report,
            lost_evidence=bool(citations) is False and status == "answered",
        )

        if status == "answered" and not citations:
            sentences = rank_sentences(part_question, hits)
            if sentences:
                citations = [citation_from_chunk(1, sentences[0][1].chunk)]
                citations, report = validate_citations(
                    part_question, citations, chunks_by_id, self.retriever.embedder
                )
            if not citations:
                status = "not_found"

        trace.add(
            "generation",
            part=part_question,
            status=status,
            citations=len(citations),
            lost_evidence=status == "not_found",
            ok=status != "not_found",
        )

        if status == "not_found":
            return _abstain_part(part_question, hits, multi=multi)
        if status == "conflicting":
            return PartAnswer(
                question=part_question,
                status="conflicting",
                text=text or CONFLICT_TEXT,
                citations=citations,
                hits=_hit_payload(hits),
            )
        return PartAnswer(
            question=part_question,
            status="answered",
            text=text,
            citations=citations,
            hits=_hit_payload(hits),
        )

    def _generate_structured(
        self, question: str, hits: list[RetrievedChunk]
    ) -> tuple[str, list[Citation], str]:
        contexts = [
            (index, _label(hit), hit.chunk.text) for index, hit in enumerate(hits, start=1)
        ]
        raw = self.provider.complete(
            STRUCTURED_SYSTEM_PROMPT, build_structured_prompt(question, contexts)
        )
        parsed = _parse_structured(raw)
        if parsed is None:
            refused = _looks_like_refusal(raw)
            citations = [] if refused else citations_from_hits(hits)
            return raw, citations, "not_found" if refused else "answered"
        status = parsed.get("status") or "answered"
        if status not in {"answered", "not_found", "conflicting"}:
            status = "answered"
        answer = str(parsed.get("answer") or raw).strip()
        numbers = parsed.get("citations") or []
        citations: list[Citation] = []
        if isinstance(numbers, list):
            for number in numbers:
                try:
                    index = int(number)
                except (TypeError, ValueError):
                    continue
                if 1 <= index <= len(hits):
                    citations.append(citation_from_chunk(len(citations) + 1, hits[index - 1].chunk))
        if status == "answered" and not citations:
            citations = citations_from_hits(hits[:2])
        return answer, citations, status


def _abstain_part(question: str, hits: list[RetrievedChunk], multi: bool) -> PartAnswer:
    text = PART_ABSTAIN_TEXT if multi else REFUSAL_TEXT
    return PartAnswer(
        question=question,
        status="not_found",
        text=text,
        citations=[],
        hits=_hit_payload(hits[:2]) if hits else [],
    )


def _compose_answer(question: str, decomposition: Decomposition, parts: list[PartAnswer]) -> str:
    if not parts:
        return REFUSAL_TEXT
    if len(parts) == 1:
        return parts[0].text
    lines = ["По документам компании:"]
    if decomposition.context:
        lines.append(f"Контекст: {decomposition.context}")
    for index, part in enumerate(parts, start=1):
        lines.append("")
        lines.append(f"{index}) {part.question}")
        lines.append(part.text)
    return "\n".join(lines).strip()


def _merge_citations(parts: list[PartAnswer]) -> list[Citation]:
    merged: list[Citation] = []
    seen: set[str] = set()
    for part in parts:
        for citation in part.citations:
            key = citation.chunk_id or f"{citation.filename}:{citation.excerpt}"
            if key in seen:
                continue
            seen.add(key)
            citation.n = len(merged) + 1
            merged.append(citation)
    return merged


def _answerable(question: str, hits: list[RetrievedChunk], min_coverage: float) -> bool:
    query_terms = set(content_tokens(question))
    if not query_terms:
        return False
    corpus_terms: set[str] = set()
    for hit in hits:
        corpus_terms.update(content_tokens(hit.chunk.text))
    coverage = len(query_terms & corpus_terms) / len(query_terms)
    return coverage >= min_coverage


def _best_overlap(question: str, hits: list[RetrievedChunk]) -> float:
    query_terms = set(content_tokens(question))
    if not query_terms or not hits:
        return 0.0
    best = 0.0
    for hit in hits:
        chunk_terms = set(content_tokens(hit.chunk.text))
        best = max(best, len(query_terms & chunk_terms) / len(query_terms))
    return best


def _is_conflicting(question: str, hits: list[RetrievedChunk], filters: dict[str, str]) -> bool:
    if filters.get("model"):
        return False
    query_terms = set(content_tokens(question))
    if not query_terms:
        return False
    facts: dict[str, set[str]] = {}
    for hit in hits[:4]:
        overlap = len(query_terms & set(content_tokens(hit.chunk.text))) / len(query_terms)
        if overlap < 0.4:
            continue
        model = hit.chunk.metadata.get("model")
        numbers = set(_NUMBER_RE.findall(hit.chunk.text))
        if not model or not numbers:
            continue
        facts.setdefault(model, set()).update(numbers)
    if len(facts) < 2:
        return False
    values = list(facts.values())
    return values[0] != values[1] and not values[0].intersection(values[1])


def _conflict_text(hits: list[RetrievedChunk]) -> str:
    lines = [CONFLICT_TEXT]
    seen: set[str] = set()
    for hit in hits:
        model = hit.chunk.metadata.get("model")
        if not model or model in seen:
            continue
        seen.add(model)
        lines.append(f"{model}: {excerpt(hit.chunk.text, 180)}")
        if len(seen) >= 2:
            break
    lines.append("Уточните модель устройства.")
    return "\n".join(lines)


def _hit_payload(hits: list[RetrievedChunk]) -> list[dict]:
    payload = []
    for hit in hits:
        payload.append(
            {
                "id": hit.chunk.id,
                "filename": hit.chunk.filename,
                "page": hit.chunk.page,
                "section": hit.chunk.section,
                "heading_path": hit.chunk.heading_path,
                "metadata": hit.chunk.metadata,
                "score": round(hit.score, 4),
                "excerpt": excerpt(_chunk_body_text(hit.chunk)),
            }
        )
    return payload


def _chunk_body_text(chunk: Chunk) -> str:
    text = chunk.text
    if chunk.heading_path:
        prefix = " > ".join(chunk.heading_path)
        if text.startswith(prefix):
            text = text[len(prefix) :].lstrip()
    for title in reversed(chunk.heading_path or ([chunk.section] if chunk.section else [])):
        if title and text.lower().startswith(title.lower()):
            text = text[len(title) :].lstrip(" \n:-")
    return text or chunk.text


def _label(hit: RetrievedChunk) -> str:
    parts = [hit.chunk.filename]
    if hit.chunk.page is not None:
        parts.append(f"стр. {hit.chunk.page}")
    if hit.chunk.heading_path:
        parts.append(" > ".join(hit.chunk.heading_path))
    elif hit.chunk.section:
        parts.append(hit.chunk.section)
    return ", ".join(parts)


def _looks_like_refusal(text: str) -> bool:
    lowered = text.lower()
    markers = (
        "нет достаточных сведений",
        "в документах нет",
        "недостаточно сведений",
        "не могу ответить",
        "нет ответа на эту часть",
    )
    return any(marker in lowered for marker in markers)


def _parse_structured(raw: str) -> dict[str, Any] | None:
    text = raw.strip()
    match = _JSON_RE.search(text)
    blob = match.group(0) if match else text
    try:
        payload = json.loads(blob)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None
