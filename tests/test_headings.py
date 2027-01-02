from pathlib import Path

from company_knowledge_rag.ingest.chunking import chunk_blocks
from company_knowledge_rag.ingest.parsers import parse_file

SAMPLES = Path(__file__).resolve().parents[1] / "data" / "samples"


def test_markdown_heading_path_is_kept() -> None:
    blocks = parse_file(SAMPLES / "01-polozhenie-ob-otpuskah.md", backend="builtin")
    vacation = next(block for block in blocks if block.section and "ежегодн" in block.section.lower())
    assert vacation.heading_path[0].lower().startswith("положение")
    assert any("ежегодн" in item.lower() for item in vacation.heading_path)
    chunks = chunk_blocks([vacation])
    assert chunks[0].heading_path == vacation.heading_path
    assert " > " in chunks[0].text
    assert chunks[0].metadata.get("department") == "кадры"


def test_printer_manual_metadata_and_headings() -> None:
    blocks = parse_file(SAMPLES / "07-rukovodstvo-printer-x.md", backend="builtin")
    firmware = next(block for block in blocks if block.section and "прошив" in block.section.lower())
    assert firmware.metadata.get("model") == "Ладога Принт X"
    assert firmware.metadata.get("product") == "принтер"
    assert firmware.heading_path
    assert "3.4.1" in firmware.text


def test_docx_heading_path() -> None:
    blocks = parse_file(SAMPLES / "02-reglament-komandirovok.docx", backend="builtin")
    daily = next(block for block in blocks if block.section and "суточн" in block.section.lower())
    assert daily.heading_path
    assert any("командир" in item.lower() for item in daily.heading_path)


def test_pdf_keeps_pages_and_heading_path() -> None:
    blocks = parse_file(SAMPLES / "04-faq-klientov.pdf", backend="builtin")
    assert {block.page for block in blocks} >= {1, 2}
    assert any(block.heading_path for block in blocks)
