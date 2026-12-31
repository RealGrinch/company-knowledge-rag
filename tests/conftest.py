from __future__ import annotations

from pathlib import Path

import pytest

from company_knowledge_rag.config import Settings, reset_settings
from company_knowledge_rag.rag import KnowledgeBase

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "data" / "samples"


@pytest.fixture
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    monkeypatch.setenv("LLM_PROVIDER", "extractive")
    monkeypatch.setenv("EMBEDDING_BACKEND", "hash")
    monkeypatch.setenv("PARSER_BACKEND", "builtin")
    monkeypatch.setenv("DATA_DIR", str(SAMPLES))
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "storage"))
    reset_settings()
    return Settings()


@pytest.fixture
def kb(settings: Settings) -> KnowledgeBase:
    knowledge = KnowledgeBase(settings)
    knowledge.reindex(SAMPLES)
    return knowledge
