from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

STAGES = (
    "extraction",
    "chunking",
    "decomposition",
    "session",
    "retrieval",
    "filter",
    "rerank",
    "generation",
    "citation_check",
)


@dataclass(slots=True)
class StageEvent:
    stage: str
    ok: bool
    lost_evidence: bool = False
    detail: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "ok": self.ok,
            "lost_evidence": self.lost_evidence,
            "detail": self.detail,
        }


@dataclass
class RequestTrace:
    events: list[StageEvent] = field(default_factory=list)
    lost_at: str | None = None

    def add(
        self,
        stage: str,
        *,
        ok: bool = True,
        lost_evidence: bool = False,
        **detail: Any,
    ) -> None:
        event = StageEvent(stage=stage, ok=ok, lost_evidence=lost_evidence, detail=detail)
        self.events.append(event)
        if lost_evidence and self.lost_at is None:
            self.lost_at = stage

    def to_dict(self) -> dict[str, Any]:
        return {
            "lost_at": self.lost_at,
            "stages": [event.to_dict() for event in self.events],
        }
