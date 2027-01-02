from __future__ import annotations

import logging
from pathlib import Path

from company_knowledge_rag.config import Settings
from company_knowledge_rag.ingest.chunking import chunk_blocks
from company_knowledge_rag.ingest.metadata import enrich_blocks
from company_knowledge_rag.ingest.parsers import SUPPORTED_SUFFIXES, ParseError, parse_file
from company_knowledge_rag.models import Chunk, ParsedBlock
from company_knowledge_rag.retrieval.embeddings import build_embedder
from company_knowledge_rag.retrieval.store import ChunkStore

logger = logging.getLogger(__name__)


def iter_source_files(data_dir: Path) -> list[Path]:
    files = [
        path
        for path in sorted(data_dir.rglob("*"))
        if path.is_file()
        and path.suffix.lower() in SUPPORTED_SUFFIXES
        and path.name.lower() != "readme.md"
    ]
    return files


def parse_directory(data_dir: Path, backend: str) -> tuple[list[ParsedBlock], list[str]]:
    blocks: list[ParsedBlock] = []
    warnings: list[str] = []
    for path in iter_source_files(data_dir):
        try:
            parsed = parse_file(path, backend=backend)
        except ParseError as exc:
            warnings.append(str(exc))
            logger.warning("%s", exc)
            continue
        blocks.extend(parsed)
    return enrich_blocks(blocks), warnings


def index_directory(settings: Settings, data_dir: Path | None = None) -> dict[str, int | list[str]]:
    source = data_dir or settings.data_dir
    if not source.exists():
        raise FileNotFoundError(f"Каталог документов не найден: {source}")
    blocks, warnings = parse_directory(source, settings.parser_backend)
    chunks = chunk_blocks(blocks)
    if not chunks:
        raise RuntimeError("После разбора не осталось текста для индексации")
    embedder = build_embedder(settings)
    vectors = embedder.embed_passages([chunk.text for chunk in chunks])
    store = ChunkStore(settings.storage_dir)
    store.replace(chunks, vectors, embedder_name=embedder.name)
    return {
        "files": len({block.source for block in blocks}),
        "blocks": len(blocks),
        "chunks": len(chunks),
        "warnings": warnings,
    }


def load_chunks(settings: Settings) -> list[Chunk]:
    return ChunkStore(settings.storage_dir).chunks()
