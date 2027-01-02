from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from company_knowledge_rag.llm.base import LLMProvider
from company_knowledge_rag.llm.extractive import ExtractiveProvider
from company_knowledge_rag.prompts import DECOMPOSE_SYSTEM_PROMPT, build_decompose_prompt
from company_knowledge_rag.textutil import normalize, tokenize

QUESTION_STARTERS = {
    "где",
    "как",
    "какой",
    "какая",
    "какие",
    "какое",
    "сколько",
    "можно",
    "когда",
    "кто",
    "что",
    "зачем",
    "почему",
    "куда",
    "откуда",
    "чей",
    "ли",
}

_QUESTION_SPLIT_RE = re.compile(r"\s*\?\s*")
_CLAUSE_SPLIT_RE = re.compile(r"\s*;\s*|\n+")
_ALSO_SPLIT_RE = re.compile(r"\s+а\s+также\s+", re.IGNORECASE)
_AND_SPLIT_RE = re.compile(r"\s+и\s+", re.IGNORECASE)
_ENUM_RE = re.compile(
    r"(?:^|\n)\s*(?:\d+[\).\:]|[-•]|во[- ]первых|во[- ]вторых|в[- ]третьих)\s+",
    re.IGNORECASE,
)


@dataclass(slots=True)
class Decomposition:
    original: str
    parts: list[str]
    context: str = ""
    method: str = "rules"
    notes: list[str] = field(default_factory=list)

    def retrieval_queries(self) -> list[str]:
        queries = []
        for part in self.parts:
            if self.context and normalize(self.context) not in normalize(part):
                queries.append(f"{self.context}. {part}")
            else:
                queries.append(part)
        return queries


def decompose_question(question: str, provider: LLMProvider | None = None) -> Decomposition:
    question = question.strip()
    if not question:
        return Decomposition(original=question, parts=[], method="rules")
    if provider is not None and not isinstance(provider, ExtractiveProvider):
        parsed = _decompose_with_llm(question, provider)
        if parsed is not None:
            return parsed
    return split_question_rules(question)


def split_question_rules(question: str) -> Decomposition:
    original = question.strip()
    pieces = _split_enumerations(original) or [original]
    clauses: list[str] = []
    for piece in pieces:
        clauses.extend(_split_clauses(piece))

    context_bits: list[str] = []
    questions: list[str] = []
    for clause in clauses:
        clause = clause.strip(" \t.;")
        if not clause:
            continue
        subparts = _split_compound_question(clause)
        if len(subparts) == 1 and not _looks_like_question(subparts[0]) and not questions:
            context_bits.append(subparts[0])
            continue
        questions.extend(subparts)

    if not questions:
        questions = [original]
        context_bits = []

    cleaned = [_clean_part(part) for part in questions if _clean_part(part)]
    unique: list[str] = []
    seen: set[str] = set()
    for part in cleaned:
        key = normalize(part)
        if key in seen:
            continue
        seen.add(key)
        unique.append(part)
    return Decomposition(
        original=original,
        parts=unique or [original],
        context=" ".join(context_bits).strip(),
        method="rules",
    )


def _decompose_with_llm(question: str, provider: LLMProvider) -> Decomposition | None:
    try:
        raw = provider.complete(DECOMPOSE_SYSTEM_PROMPT, build_decompose_prompt(question))
    except Exception:  # noqa: BLE001 - fall back to deterministic splitter
        return None
    payload = _extract_json(raw)
    if not isinstance(payload, dict):
        return None
    parts = payload.get("parts") or payload.get("questions") or []
    if not isinstance(parts, list):
        return None
    cleaned = [_clean_part(str(part)) for part in parts if _clean_part(str(part))]
    if not cleaned:
        return None
    context = str(payload.get("context") or "").strip()
    return Decomposition(
        original=question,
        parts=cleaned,
        context=context,
        method="llm",
    )


def _split_enumerations(text: str) -> list[str]:
    if not _ENUM_RE.search(text):
        return []
    parts = [part.strip(" \t.;") for part in _ENUM_RE.split(text) if part.strip(" \t.;")]
    return parts if len(parts) > 1 else []


def _split_clauses(text: str) -> list[str]:
    if "?" in text:
        chunks = [chunk.strip() for chunk in _QUESTION_SPLIT_RE.split(text) if chunk.strip()]
        rebuilt = []
        for chunk in chunks:
            rebuilt.append(chunk if chunk.endswith("?") else f"{chunk}?")
        # Keep a trailing context without '?' if the original did not end with '?'.
        if not text.rstrip().endswith("?") and rebuilt:
            rebuilt[-1] = rebuilt[-1].rstrip("?")
        clauses: list[str] = []
        for chunk in rebuilt:
            clauses.extend(part.strip() for part in _CLAUSE_SPLIT_RE.split(chunk) if part.strip())
        return clauses or [text]
    return [part.strip() for part in _CLAUSE_SPLIT_RE.split(text) if part.strip()] or [text]


def _split_compound_question(clause: str) -> list[str]:
    also_parts = [part.strip() for part in _ALSO_SPLIT_RE.split(clause) if part.strip()]
    if len(also_parts) > 1 and all(_looks_like_question(part) or _looks_like_question(clause) for part in also_parts):
        result: list[str] = []
        for part in also_parts:
            result.extend(_split_on_and(part))
        return result
    return _split_on_and(clause)


def _split_on_and(clause: str) -> list[str]:
    parts = [part.strip(" \t,") for part in _AND_SPLIT_RE.split(clause) if part.strip(" \t,")]
    if len(parts) < 2:
        return [clause]
    if all(_looks_like_question(part) for part in parts):
        return parts
    # "где версия прошивки и как сменить язык" — second part is a question.
    if _looks_like_question(parts[0]) and any(_looks_like_question(part) for part in parts[1:]):
        rebuilt = [parts[0]]
        for part in parts[1:]:
            if _looks_like_question(part):
                rebuilt.append(part)
            else:
                rebuilt[-1] = f"{rebuilt[-1]} и {part}"
        return rebuilt
    return [clause]


def _looks_like_question(text: str) -> bool:
    stripped = text.strip()
    if not stripped:
        return False
    if "?" in stripped:
        return True
    tokens = tokenize(stripped)
    if not tokens:
        return False
    window = tokens[:5]
    return any(token in QUESTION_STARTERS for token in window)


def _clean_part(text: str) -> str:
    compact = re.sub(r"\s+", " ", text).strip(" \t.;")
    return compact


def _extract_json(raw: str) -> object | None:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?", "", text).strip()
        text = re.sub(r"```$", "", text).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                return None
        start = text.find("[")
        end = text.rfind("]")
        if start >= 0 and end > start:
            try:
                parsed = json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                return None
            if isinstance(parsed, list):
                return {"parts": parsed}
        return None
