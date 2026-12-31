from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class ParsedBlock:
    text: str
    source: str
    filename: str
    page: int | None = None
    section: str | None = None


@dataclass(slots=True)
class Chunk:
    id: str
    text: str
    source: str
    filename: str
    page: int | None
    section: str | None
    index: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Chunk:
        return cls(
            id=data["id"],
            text=data["text"],
            source=data["source"],
            filename=data["filename"],
            page=data.get("page"),
            section=data.get("section"),
            index=int(data["index"]),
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

    def label(self) -> str:
        parts = [self.filename]
        if self.page is not None:
            parts.append(f"стр. {self.page}")
        if self.section:
            parts.append(self.section)
        return ", ".join(parts)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class Answer:
    question: str
    text: str
    refused: bool
    citations: list[Citation] = field(default_factory=list)
    provider: str = "extractive"
    hits: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "question": self.question,
            "answer": self.text,
            "refused": self.refused,
            "provider": self.provider,
            "citations": [item.to_dict() for item in self.citations],
            "hits": self.hits,
        }
