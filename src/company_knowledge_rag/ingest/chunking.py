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
        pieces = _split(text, size=size, overlap=overlap)
        for piece in pieces:
            digest = hashlib.sha1(
                f"{block.source}|{block.page}|{block.section}|{index}|{piece}".encode()
            ).hexdigest()[:16]
            chunks.append(
                Chunk(
                    id=digest,
                    text=piece,
                    source=block.source,
                    filename=block.filename,
                    page=block.page,
                    section=block.section,
                    index=index,
                )
            )
            index += 1
    return chunks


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
