from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

PartStatus = Literal["answered", "not_found", "conflicting"]


@dataclass(slots=True)
class ParsedBlock:
    text: str
    source: str
    filename: str
    page: int | None = None
    section: str | None = None
    heading_path: list[str] = field(default_factory=list)
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(slots=True)
class Chunk:
    id: str
    text: str
    source: str
    filename: str
    page: int | None
    section: str | None
    index: int
    heading_path: list[str] = field(default_factory=list)
    metadata: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Chunk:
        heading_path = data.get("heading_path") or []
        metadata = data.get("metadata") or {}
        return cls(
            id=data["id"],
            text=data["text"],
            source=data["source"],
            filename=data["filename"],
            page=data.get("page"),
            section=data.get("section"),
            index=int(data["index"]),
            heading_path=list(heading_path),
            metadata={str(key): str(value) for key, value in dict(metadata).items()},
        )


@dataclass(slots=True)
class RetrievedChunk:
    chunk: Chunk
    score: float
    bm25_rank: int | None = None
    dense_rank: int | None = None


@dataclass(slots=True)
class Citation:
    n: int
    filename: str
    source: str
    page: int | None
    section: str | None
    excerpt: str
    chunk_id: str | None = None
    supported: bool = True
    heading_path: list[str] = field(default_factory=list)

    def label(self) -> str:
        parts = [self.filename]
        if self.page is not None:
            parts.append(f"стр. {self.page}")
        if self.heading_path:
            parts.append(" > ".join(self.heading_path))
        elif self.section:
            parts.append(self.section)
        return ", ".join(parts)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class PartAnswer:
    question: str
    status: PartStatus
    text: str
    citations: list[Citation] = field(default_factory=list)
    hits: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "question": self.question,
            "status": self.status,
            "text": self.text,
            "citations": [item.to_dict() for item in self.citations],
            "hits": self.hits,
        }


@dataclass(slots=True)
class Answer:
    question: str
    text: str
    refused: bool
    citations: list[Citation] = field(default_factory=list)
    provider: str = "extractive"
    hits: list[dict[str, Any]] = field(default_factory=list)
    parts: list[PartAnswer] = field(default_factory=list)
    session_id: str | None = None
    entities: dict[str, str] = field(default_factory=dict)
    trace: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "question": self.question,
            "answer": self.text,
            "refused": self.refused,
            "provider": self.provider,
            "citations": [item.to_dict() for item in self.citations],
            "hits": self.hits,
            "parts": [item.to_dict() for item in self.parts],
            "session_id": self.session_id,
            "entities": self.entities,
        }
        if self.trace is not None:
            payload["trace"] = self.trace
        return payload
