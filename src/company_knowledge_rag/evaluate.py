from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from company_knowledge_rag.citations import lexical_support
from company_knowledge_rag.config import Settings
from company_knowledge_rag.rag import KnowledgeBase

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FIXTURE = ROOT / "data" / "eval" / "questions.json"


def run_evaluation(
    settings: Settings,
    fixture_path: Path | None = None,
    reindex: bool = True,
) -> dict[str, Any]:
    path = fixture_path or DEFAULT_FIXTURE
    payload = json.loads(path.read_text(encoding="utf-8"))
    questions = payload["questions"]
    kb = KnowledgeBase(settings)
    if reindex:
        kb.reindex(settings.data_dir)
    else:
        kb.ensure_index()

    rows = []
    answerable_total = 0
    answerable_hit = 0
    abstain_total = 0
    abstain_hit = 0
    citation_total = 0
    citation_supported = 0

    for item in questions:
        session_id = item.get("session_id") or f"eval-{item['id']}"
        if item.get("setup"):
            kb.ask(item["setup"], session_id=session_id)
        answer = kb.ask(item["question"], session_id=session_id, debug=True)
        expected_parts = item.get("parts") or [
            {
                "answerable": not item.get("unanswerable", False),
                "must_include": item.get("must_include") or [],
            }
        ]
        part_results = _align_parts(answer, expected_parts)
        for expected, actual in part_results:
            answerable = bool(expected.get("answerable", True))
            must_include = [str(token) for token in expected.get("must_include") or []]
            if answerable:
                answerable_total += 1
                text = (actual.text if actual else answer.text).lower()
                status_ok = actual is not None and actual.status == "answered"
                tokens_ok = all(token.lower() in text or token.lower() in answer.text.lower() for token in must_include)
                if status_ok and tokens_ok:
                    answerable_hit += 1
            else:
                abstain_total += 1
                status_ok = actual is not None and actual.status == "not_found"
                text = (actual.text if actual else answer.text).lower()
                phrase_ok = "нет ответа на эту часть" in text or "нет достаточных сведений" in text
                if status_ok and phrase_ok:
                    abstain_hit += 1
            citations = actual.citations if actual is not None else answer.citations
            claim = actual.text if actual is not None else answer.text
            chunks = {chunk.id: chunk for chunk in kb.retriever.store.chunks()}
            for citation in citations:
                citation_total += 1
                chunk = chunks.get(citation.chunk_id or "")
                if chunk is None:
                    continue
                if citation.supported and lexical_support(claim, chunk.text) >= 0.12:
                    citation_supported += 1
        rows.append(
            {
                "id": item["id"],
                "question": item["question"],
                "refused": answer.refused,
                "parts": [part.status for part in answer.parts],
            }
        )

    coverage = _ratio(answerable_hit, answerable_total)
    abstention = _ratio(abstain_hit, abstain_total)
    support = _ratio(citation_supported, citation_total)
    table = _render_table(
        [
            ("Answer coverage (answerable parts)", f"{answerable_hit}/{answerable_total}", f"{coverage:.0%}"),
            ("Correct abstention", f"{abstain_hit}/{abstain_total}", f"{abstention:.0%}"),
            ("Citation support rate", f"{citation_supported}/{citation_total}", f"{support:.0%}"),
        ]
    )
    return {
        "ok": coverage >= 0.7 and abstention >= 0.7,
        "coverage": coverage,
        "abstention": abstention,
        "citation_support": support,
        "answerable_hit": answerable_hit,
        "answerable_total": answerable_total,
        "abstain_hit": abstain_hit,
        "abstain_total": abstain_total,
        "citation_supported": citation_supported,
        "citation_total": citation_total,
        "rows": rows,
        "table": table,
        "questions": len(questions),
    }


def _align_parts(answer, expected_parts: list[dict]) -> list[tuple[dict, Any]]:
    aligned = []
    for index, expected in enumerate(expected_parts):
        actual = answer.parts[index] if index < len(answer.parts) else None
        needle = str(expected.get("match") or "").lower()
        if needle:
            for part in answer.parts:
                if needle in part.question.lower() or needle in part.text.lower():
                    actual = part
                    break
        aligned.append((expected, actual))
    return aligned


def _ratio(hit: int, total: int) -> float:
    if total == 0:
        return 1.0
    return hit / total


def _render_table(rows: list[tuple[str, str, str]]) -> str:
    header = f"{'Metric':<38} {'Count':<10} {'Value'}"
    lines = [header, "-" * len(header)]
    for name, count, value in rows:
        lines.append(f"{name:<38} {count:<10} {value}")
    return "\n".join(lines)
