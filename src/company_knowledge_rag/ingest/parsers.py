from __future__ import annotations

import logging
import re
from pathlib import Path

from company_knowledge_rag.ingest.metadata import enrich_blocks
from company_knowledge_rag.models import ParsedBlock

logger = logging.getLogger(__name__)

TEXT_SUFFIXES = {".txt", ".md", ".markdown"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".bmp"}
DOCLING_SUFFIXES = {".pdf", ".docx", ".xlsx", *IMAGE_SUFFIXES}
SUPPORTED_SUFFIXES = TEXT_SUFFIXES | DOCLING_SUFFIXES

_MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
_NUMBERED_HEADING_RE = re.compile(r"^\d+(?:\.\d+)*[.)]?\s+\S+")
_DOCX_HEADING_RE = re.compile(r"heading\s*(\d+)", re.IGNORECASE)


class ParseError(RuntimeError):
    pass


class HeadingStack:
    def __init__(self) -> None:
        self._items: list[tuple[int, str]] = []

    def push(self, level: int, title: str) -> list[str]:
        title = title.strip()
        level = max(1, level)
        while self._items and self._items[-1][0] >= level:
            self._items.pop()
        if title:
            self._items.append((level, title))
        return self.path()

    def path(self) -> list[str]:
        return [title for _level, title in self._items]

    def section(self) -> str | None:
        path = self.path()
        return path[-1] if path else None


def parse_file(path: Path, backend: str = "auto") -> list[ParsedBlock]:
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise ParseError(f"Неподдерживаемый формат: {path.name}")

    if suffix in TEXT_SUFFIXES:
        return enrich_blocks(_parse_text(path))

    use_docling = backend == "docling" or (backend == "auto" and _docling_available())
    if use_docling and suffix in DOCLING_SUFFIXES:
        try:
            return enrich_blocks(_parse_docling(path))
        except Exception as exc:  # noqa: BLE001 - fall back to local parsers
            if backend == "docling":
                raise ParseError(f"Docling не разобрал {path.name}: {exc}") from exc
            logger.warning("Docling недоступен для %s (%s), используется встроенный разбор", path, exc)

    if suffix == ".pdf":
        return enrich_blocks(_parse_pdf(path))
    if suffix == ".docx":
        return enrich_blocks(_parse_docx(path))
    if suffix == ".xlsx":
        return enrich_blocks(_parse_xlsx(path))
    if suffix in IMAGE_SUFFIXES:
        return enrich_blocks(_parse_image(path))
    raise ParseError(f"Не удалось разобрать {path.name}")


def _docling_available() -> bool:
    try:
        import docling  # noqa: F401
    except ImportError:
        return False
    return True


def _block(
    path: Path,
    text: str,
    page: int | None = None,
    section: str | None = None,
    heading_path: list[str] | None = None,
) -> ParsedBlock:
    path_titles = list(heading_path or ([] if not section else [section]))
    return ParsedBlock(
        text=text.strip(),
        source=str(path),
        filename=path.name,
        page=page,
        section=section or (path_titles[-1] if path_titles else None),
        heading_path=path_titles,
    )


def _parse_text(path: Path) -> list[ParsedBlock]:
    text = path.read_text(encoding="utf-8")
    stack = HeadingStack()
    blocks: list[ParsedBlock] = []
    current: list[str] = []

    def flush() -> None:
        nonlocal current
        body = "\n".join(current).strip()
        if body:
            blocks.append(_block(path, body, section=stack.section(), heading_path=stack.path()))
        current = []

    for line in text.splitlines():
        stripped = line.strip()
        heading = _MD_HEADING_RE.match(stripped)
        if heading:
            flush()
            stack.push(len(heading.group(1)), heading.group(2))
            current.append(heading.group(2))
            continue
        current.append(line)
    flush()
    return [block for block in blocks if block.text]


def _parse_pdf(path: Path) -> list[ParsedBlock]:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    blocks: list[ParsedBlock] = []
    stack = HeadingStack()
    for number, page in enumerate(reader.pages, start=1):
        lines = _pdf_lines(page)
        if not lines:
            text = page.extract_text() or ""
            lines = [(line.strip(), 11.0) for line in text.splitlines() if line.strip()]
        if not lines:
            continue
        body_size = _body_font_size([size for _text, size in lines])
        current: list[str] = []

        def flush(page_number: int = number) -> None:
            nonlocal current
            text = "\n".join(current).strip()
            if text:
                blocks.append(
                    _block(
                        path,
                        text,
                        page=page_number,
                        section=stack.section(),
                        heading_path=stack.path(),
                    )
                )
            current = []

        for text, size in lines:
            if _is_pdf_heading(text, size, body_size):
                flush()
                level = 1 if size >= body_size + 3 else 2
                stack.push(level, text.rstrip("?"))
                current.append(text)
                continue
            current.append(text)
        flush()
    if not blocks:
        raise ParseError(
            f"{path.name}: в PDF нет текстового слоя. Для сканов установите extra docling."
        )
    return blocks


def _pdf_lines(page: object) -> list[tuple[str, float]]:
    spans: list[tuple[str, float]] = []

    def visitor(text: str, _cm: object, _tm: object, _font: object, font_size: float) -> None:
        if text:
            spans.append((text, float(font_size or 0.0)))

    try:
        page.extract_text(visitor_text=visitor)  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        return []
    if not spans:
        return []
    lines: list[tuple[str, float]] = []
    buffer = ""
    size = 0.0
    for text, font_size in spans:
        parts = text.splitlines() or [text]
        for index, part in enumerate(parts):
            buffer += part
            size = max(size, font_size)
            if index < len(parts) - 1 or text.endswith("\n"):
                cleaned = " ".join(buffer.split())
                if cleaned:
                    lines.append((cleaned, size or 11.0))
                buffer = ""
                size = 0.0
    cleaned = " ".join(buffer.split())
    if cleaned:
        lines.append((cleaned, size or 11.0))
    return lines


def _body_font_size(sizes: list[float]) -> float:
    usable = [size for size in sizes if size > 0]
    if not usable:
        return 11.0
    ordered = sorted(usable)
    return ordered[len(ordered) // 2]


def _is_pdf_heading(text: str, size: float, body_size: float) -> bool:
    compact = text.strip()
    if not compact or len(compact) > 90:
        return False
    if size >= body_size + 2.0:
        return True
    if compact.endswith("?") and len(compact) <= 70:
        return True
    if _NUMBERED_HEADING_RE.match(compact) and len(compact) <= 80:
        return True
    letters = [char for char in compact if char.isalpha()]
    return bool(letters and compact.upper() == compact and len(compact) <= 60)


def _parse_docx(path: Path) -> list[ParsedBlock]:
    from docx import Document

    document = Document(str(path))
    blocks: list[ParsedBlock] = []
    stack = HeadingStack()
    current: list[str] = []

    def flush() -> None:
        nonlocal current
        text = "\n".join(current).strip()
        if text:
            blocks.append(_block(path, text, section=stack.section(), heading_path=stack.path()))
        current = []

    for paragraph in document.paragraphs:
        style = (paragraph.style.name or "") if paragraph.style is not None else ""
        text = paragraph.text.strip()
        if not text:
            continue
        heading = _DOCX_HEADING_RE.search(style)
        if heading or style.startswith("Heading") or style.startswith("Title"):
            flush()
            level = int(heading.group(1)) if heading else (1 if "Title" in style else 2)
            stack.push(level, text)
        current.append(text)
    flush()

    for table in document.tables:
        rows = []
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            rows.append(" | ".join(cells))
        if rows:
            heading_path = stack.path() or ["Таблица"]
            blocks.append(
                _block(
                    path,
                    "\n".join(rows),
                    section=heading_path[-1],
                    heading_path=heading_path,
                )
            )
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
        heading_path = [sheet.title]
        blocks.append(
            _block(path, " | ".join(header), page=index, section=sheet.title, heading_path=heading_path)
        )
        for row in rows[1:]:
            pairs = []
            for title, value in zip(header, row, strict=False):
                if title and value:
                    pairs.append(f"{title}: {value}")
            if not pairs and any(row):
                pairs.append(" | ".join(cell for cell in row if cell))
            if pairs:
                blocks.append(
                    _block(
                        path,
                        "; ".join(pairs),
                        page=index,
                        section=sheet.title,
                        heading_path=heading_path,
                    )
                )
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
    heading = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped:
            heading = stripped
            break
    heading_path = [heading] if heading else ["Скан"]
    return [_block(path, text, page=1, section=heading_path[-1], heading_path=heading_path)]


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
    stack = HeadingStack()
    blocks: list[ParsedBlock] = []
    current: list[str] = []
    current_page: int | None = None

    def flush() -> None:
        nonlocal current
        text = "\n".join(current).strip()
        if text:
            blocks.append(
                _block(
                    path,
                    text,
                    page=current_page,
                    section=stack.section() or path.stem,
                    heading_path=stack.path() or [path.stem],
                )
            )
        current = []

    try:
        for item, level in document.iterate_items():
            text = getattr(item, "text", None)
            if not text or not str(text).strip():
                continue
            page = None
            provenance = getattr(item, "prov", None) or []
            if provenance:
                page = getattr(provenance[0], "page_no", None)
            label = str(getattr(item, "label", "") or "").lower()
            cleaned = str(text).strip()
            is_heading = "heading" in label or "title" in label or label in {"section_header"}
            if is_heading:
                flush()
                current_page = page
                stack.push(int(level or 1) + 1, cleaned)
                current.append(cleaned)
                continue
            if current_page is None:
                current_page = page
            current.append(cleaned)
        flush()
    except Exception:  # noqa: BLE001
        blocks = []

    if not blocks:
        markdown = document.export_to_markdown()
        if markdown.strip():
            tmp_blocks = _parse_markdown_text(path, markdown)
            if tmp_blocks:
                return tmp_blocks
            blocks.append(_block(path, markdown, section=path.stem, heading_path=[path.stem]))
    if not blocks:
        raise ParseError(f"{path.name}: Docling не извлёк текст")
    return blocks


def _parse_markdown_text(path: Path, text: str) -> list[ParsedBlock]:
    stack = HeadingStack()
    blocks: list[ParsedBlock] = []
    current: list[str] = []

    def flush() -> None:
        nonlocal current
        body = "\n".join(current).strip()
        if body:
            blocks.append(_block(path, body, section=stack.section(), heading_path=stack.path()))
        current = []

    for line in text.splitlines():
        heading = _MD_HEADING_RE.match(line.strip())
        if heading:
            flush()
            stack.push(len(heading.group(1)), heading.group(2))
            current.append(heading.group(2))
            continue
        current.append(line)
    flush()
    return [block for block in blocks if block.text]
