from company_knowledge_rag.ingest.chunking import chunk_blocks
from company_knowledge_rag.models import ParsedBlock


def test_short_block_stays_one_chunk() -> None:
    blocks = [
        ParsedBlock(
            text="Короткий регламент.",
            source="a.md",
            filename="a.md",
            page=1,
            section="Отпуск",
        )
    ]
    chunks = chunk_blocks(blocks)
    assert len(chunks) == 1
    assert chunks[0].section == "Отпуск"
    assert chunks[0].page == 1
    assert chunks[0].heading_path == ["Отпуск"]
    assert chunks[0].text.startswith("Отпуск")


def test_long_block_is_split_with_overlap() -> None:
    text = "слово " * 400
    blocks = [ParsedBlock(text=text, source="b.txt", filename="b.txt")]
    chunks = chunk_blocks(blocks, size=200, overlap=40)
    assert len(chunks) > 1
    assert all(chunk.filename == "b.txt" for chunk in chunks)
