from __future__ import annotations

from company_knowledge_rag.models import Citation, RetrievedChunk
from company_knowledge_rag.prompts import REFUSAL_TEXT
from company_knowledge_rag.textutil import content_tokens, excerpt, split_sentences


class ExtractiveProvider:
    """Offline answerer: quotes the most relevant sentences and cites sources."""

    name = "extractive"

    def complete(self, system: str, user: str) -> str:  # pragma: no cover - RAG uses answer()
        return user

    def answer(self, question: str, hits: list[RetrievedChunk]) -> tuple[str, list[Citation]]:
        sentences = _rank_sentences(question, hits)
        if not sentences:
            return REFUSAL_TEXT, []

        chosen = sentences[:3]
        citations: list[Citation] = []
        seen: dict[str, int] = {}
        lines = ["По документам компании:"]
        for sentence, hit in chosen:
            key = hit.chunk.id
            if key not in seen:
                number = len(citations) + 1
                seen[key] = number
                citations.append(
                    Citation(
                        n=number,
                        filename=hit.chunk.filename,
                        source=hit.chunk.source,
                        page=hit.chunk.page,
                        section=hit.chunk.section,
                        excerpt=excerpt(hit.chunk.text),
                    )
                )
            lines.append(f"{sentence} [{seen[key]}]")
        lines.append("")
        lines.append("Источники:")
        for citation in citations:
            lines.append(f"[{citation.n}] {citation.label()} — {citation.excerpt}")
        return "\n".join(lines), citations


def _rank_sentences(question: str, hits: list[RetrievedChunk]) -> list[tuple[str, RetrievedChunk]]:
    query_terms = set(content_tokens(question))
    ranked: list[tuple[float, str, RetrievedChunk]] = []
    for hit in hits:
        for sentence in split_sentences(hit.chunk.text):
            terms = set(content_tokens(sentence))
            if not terms:
                continue
            overlap = len(query_terms & terms)
            if overlap == 0:
                continue
            if "вымышленный документ" in sentence.lower() and overlap < 2:
                continue
            score = overlap + 0.15 * hit.score
            if any(char.isdigit() for char in sentence):
                score += 0.4
            ranked.append((score, sentence, hit))
    ranked.sort(key=lambda item: item[0], reverse=True)
    unique: list[tuple[str, RetrievedChunk]] = []
    seen_text: set[str] = set()
    for _score, sentence, hit in ranked:
        key = sentence.lower()
        if key in seen_text:
            continue
        seen_text.add(key)
        unique.append((sentence, hit))
    return unique
