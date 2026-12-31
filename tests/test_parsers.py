from pathlib import Path

from company_knowledge_rag.ingest.parsers import parse_file

SAMPLES = Path(__file__).resolve().parents[1] / "data" / "samples"


def test_parse_markdown_keeps_sections() -> None:
    blocks = parse_file(SAMPLES / "01-polozhenie-ob-otpuskah.md", backend="builtin")
    assert blocks
    assert any(block.section and "отпуск" in block.section.lower() for block in blocks)
    joined = " ".join(block.text for block in blocks)
    assert "28 календарных дней" in joined


def test_parse_txt() -> None:
    blocks = parse_file(SAMPLES / "05-politika-udalyonnoy-raboty.txt", backend="builtin")
    assert "другого города" in blocks[0].text


def test_parse_docx() -> None:
    blocks = parse_file(SAMPLES / "02-reglament-komandirovok.docx", backend="builtin")
    joined = " ".join(block.text for block in blocks)
    assert "700 рублей" in joined


def test_parse_xlsx() -> None:
    blocks = parse_file(SAMPLES / "03-prajs-list.xlsx", backend="builtin")
    assert blocks[0].section == "Прайс"
    joined = " ".join(block.text for block in blocks)
    assert "180000" in joined
    assert "Внедрение базы знаний" in joined


def test_parse_pdf_pages() -> None:
    blocks = parse_file(SAMPLES / "04-faq-klientov.pdf", backend="builtin")
    pages = {block.page for block in blocks}
    assert 1 in pages
    assert 2 in pages
    joined = " ".join(block.text for block in blocks)
    assert "10 рабочих дней" in joined
    assert "9:00" in joined


def test_scan_ocr_or_clear_error() -> None:
    image = SAMPLES / "06-sluzhebnaya-zapiska-scan.png"
    try:
        blocks = parse_file(image, backend="builtin")
    except Exception as exc:  # OCR may be absent in a minimal install
        message = str(exc).lower()
        assert "скан" in message or "ocr" in message or "docling" in message or "tesseract" in message
    else:
        assert blocks
        assert "парковк" in blocks[0].text.lower() or "офис" in blocks[0].text.lower()
