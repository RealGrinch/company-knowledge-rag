from __future__ import annotations

import hashlib

from company_knowledge_rag.models import Chunk, ParsedBlock

DEFAULT_SIZE = 700
DEFAULT_OVERLAP = 120


def chunk_blocks(
    blocks: list[ParsedBlock],
    size: int = DEFAULT_SIZE,
    overlap: int = DEFAULT_OVERLAP,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    index = 0
    for block in blocks:
        text = "\n".join(" ".join(line.split()) for line in block.text.splitlines() if line.strip())
        if not text:
            continue
        heading_path = list(block.heading_path or ([] if not block.section else [block.section]))
        headed = _with_heading_path(text, heading_path)
        pieces = _split(headed, size=size, overlap=overlap)
        for piece in pieces:
            digest = hashlib.sha1(
                f"{block.source}|{block.page}|{'/'.join(heading_path)}|{index}|{piece}".encode()
            ).hexdigest()[:16]
            chunks.append(
                Chunk(
                    id=digest,
                    text=piece,
                    source=block.source,
                    filename=block.filename,
                    page=block.page,
                    section=block.section or (heading_path[-1] if heading_path else None),
                    index=index,
                    heading_path=heading_path,
                    metadata=dict(block.metadata),
                )
            )
            index += 1
    return chunks


def _with_heading_path(text: str, heading_path: list[str]) -> str:
    if not heading_path:
        return text
    prefix = " > ".join(heading_path)
    compact = text.lstrip()
    if compact.startswith(prefix):
        return text
    return f"{prefix}\n{text}"


def _split(text: str, size: int, overlap: int) -> list[str]:
    if len(text) <= size:
        return [text]
    pieces: list[str] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + size)
        if end < len(text):
            cut = text.rfind(" ", start + size // 2, end)
            if cut > start:
                end = cut
        piece = text[start:end].strip()
        if piece:
            pieces.append(piece)
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return pieces
