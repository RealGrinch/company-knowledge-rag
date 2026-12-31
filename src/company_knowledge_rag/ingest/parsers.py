from __future__ import annotations

import logging
from pathlib import Path

from company_knowledge_rag.models import ParsedBlock

logger = logging.getLogger(__name__)

TEXT_SUFFIXES = {".txt", ".md", ".markdown"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".bmp"}
DOCLING_SUFFIXES = {".pdf", ".docx", ".xlsx", *IMAGE_SUFFIXES}
SUPPORTED_SUFFIXES = TEXT_SUFFIXES | DOCLING_SUFFIXES


class ParseError(RuntimeError):
    pass


def parse_file(path: Path, backend: str = "auto") -> list[ParsedBlock]:
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise ParseError(f"Неподдерживаемый формат: {path.name}")

    if suffix in TEXT_SUFFIXES:
        return _parse_text(path)

    use_docling = backend == "docling" or (backend == "auto" and _docling_available())
    if use_docling and suffix in DOCLING_SUFFIXES:
        try:
            return _parse_docling(path)
        except Exception as exc:  # noqa: BLE001 - fall back to local parsers
            if backend == "docling":
                raise ParseError(f"Docling не разобрал {path.name}: {exc}") from exc
            logger.warning("Docling недоступен для %s (%s), используется встроенный разбор", path, exc)

    if suffix == ".pdf":
        return _parse_pdf(path)
    if suffix == ".docx":
        return _parse_docx(path)
    if suffix == ".xlsx":
        return _parse_xlsx(path)
    if suffix in IMAGE_SUFFIXES:
        return _parse_image(path)
    raise ParseError(f"Не удалось разобрать {path.name}")


def _docling_available() -> bool:
    try:
        import docling  # noqa: F401
    except ImportError:
        return False
    return True


def _block(path: Path, text: str, page: int | None = None, section: str | None = None) -> ParsedBlock:
    return ParsedBlock(
        text=text.strip(),
        source=str(path),
        filename=path.name,
        page=page,
        section=section,
    )


def _parse_text(path: Path) -> list[ParsedBlock]:
    text = path.read_text(encoding="utf-8")
    section = None
    blocks: list[ParsedBlock] = []
    current: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            if current:
                blocks.append(_block(path, "\n".join(current), section=section))
                current = []
            section = stripped.lstrip("#").strip() or section
            current.append(stripped.lstrip("#").strip())
            continue
        current.append(line)
    if current:
        blocks.append(_block(path, "\n".join(current), section=section))
    return [block for block in blocks if block.text]


def _parse_pdf(path: Path) -> list[ParsedBlock]:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    blocks: list[ParsedBlock] = []
    for number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        if text.strip():
            blocks.append(_block(path, text, page=number))
    if not blocks:
        raise ParseError(
            f"{path.name}: в PDF нет текстового слоя. Для сканов установите extra docling."
        )
    return blocks


def _parse_docx(path: Path) -> list[ParsedBlock]:
    from docx import Document

    document = Document(str(path))
    blocks: list[ParsedBlock] = []
    section = None
    current: list[str] = []

    def flush() -> None:
        nonlocal current
        text = "\n".join(current).strip()
        if text:
            blocks.append(_block(path, text, section=section))
        current = []

    for paragraph in document.paragraphs:
        style = (paragraph.style.name or "") if paragraph.style is not None else ""
        text = paragraph.text.strip()
        if not text:
            continue
        if style.startswith("Heading"):
            flush()
            section = text
        current.append(text)
    flush()

    for table in document.tables:
        rows = []
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            rows.append(" | ".join(cells))
        if rows:
            blocks.append(_block(path, "\n".join(rows), section=section or "Таблица"))
    if not blocks:
        raise ParseError(f"{path.name}: пустой DOCX")
    return blocks


def _parse_xlsx(path: Path) -> list[ParsedBlock]:
    from openpyxl import load_workbook

    workbook = load_workbook(str(path), data_only=True, read_only=True)
    blocks: list[ParsedBlock] = []
    for index, sheet in enumerate(workbook.worksheets, start=1):
        rows: list[list[str]] = []
        for row in sheet.iter_rows(values_only=True):
            cells = ["" if cell is None else str(cell).strip() for cell in row]
            if any(cells):
                rows.append(cells)
        if not rows:
            continue
        header = rows[0]
        blocks.append(_block(path, " | ".join(header), page=index, section=sheet.title))
        for row in rows[1:]:
            pairs = []
            for title, value in zip(header, row, strict=False):
                if title and value:
                    pairs.append(f"{title}: {value}")
            if not pairs and any(row):
                pairs.append(" | ".join(cell for cell in row if cell))
            if pairs:
                blocks.append(_block(path, "; ".join(pairs), page=index, section=sheet.title))
    workbook.close()
    if not blocks:
        raise ParseError(f"{path.name}: пустая таблица")
    return blocks


def _parse_image(path: Path) -> list[ParsedBlock]:
    text = _ocr_image(path)
    if not text.strip():
        raise ParseError(
            f"{path.name}: скан без распознанного текста. Установите extra docling или Tesseract."
        )
    return [_block(path, text, page=1, section="Скан")]


def _ocr_image(path: Path) -> str:
    try:
        import pytesseract
        from PIL import Image
    except ImportError as exc:
        raise ParseError(
            f"{path.name}: для сканов нужен Docling или pytesseract+Tesseract"
        ) from exc
    try:
        return pytesseract.image_to_string(Image.open(path), lang="rus+eng")
    except Exception as exc:  # noqa: BLE001
        raise ParseError(f"{path.name}: OCR не выполнен ({exc})") from exc


def _parse_docling(path: Path) -> list[ParsedBlock]:
    from docling.document_converter import DocumentConverter

    converter = DocumentConverter()
    result = converter.convert(str(path))
    document = result.document
    by_page: dict[int | None, list[str]] = {}
    try:
        for item, _level in document.iterate_items():
            text = getattr(item, "text", None)
            if not text or not str(text).strip():
                continue
            page = None
            provenance = getattr(item, "prov", None) or []
            if provenance:
                page = getattr(provenance[0], "page_no", None)
            by_page.setdefault(page, []).append(str(text).strip())
    except Exception:  # noqa: BLE001
        by_page = {}

    blocks: list[ParsedBlock] = []
    if by_page:
        for page, parts in by_page.items():
            text = "\n".join(parts).strip()
            if text:
                blocks.append(_block(path, text, page=page, section=path.stem))
    if not blocks:
        markdown = document.export_to_markdown()
        if markdown.strip():
            blocks.append(_block(path, markdown, section=path.stem))
    if not blocks:
        raise ParseError(f"{path.name}: Docling не извлёк текст")
    return blocks
