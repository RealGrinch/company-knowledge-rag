from __future__ import annotations

import re

from company_knowledge_rag.models import ParsedBlock
from company_knowledge_rag.textutil import normalize

_MODEL_RE = re.compile(
    r"(?:модель|model)\s*[:\-]\s*(.+)$",
    re.IGNORECASE | re.MULTILINE,
)
_PRODUCT_RE = re.compile(
    r"(?:продукт|изделие|product)\s*[:\-]\s*(.+)$",
    re.IGNORECASE | re.MULTILINE,
)
_DEPARTMENT_RE = re.compile(
    r"(?:отдел|department)\s*[:\-]\s*(.+)$",
    re.IGNORECASE | re.MULTILINE,
)
_PRINTER_MODEL_RE = re.compile(
    r"ладога\s*принт\s*([0-9A-Za-zА-Яа-яЁё]+)",
    re.IGNORECASE,
)

_FILENAME_DEPARTMENTS = {
    "otpuskah": "кадры",
    "komandirovok": "бухгалтерия",
    "udalyonnoy": "кадры",
    "zapiska": "ресепшен",
}


def enrich_blocks(blocks: list[ParsedBlock]) -> list[ParsedBlock]:
    document_meta = _document_metadata(blocks)
    for block in blocks:
        merged = dict(document_meta)
        merged.update(_block_metadata(block))
        block.metadata = {key: value for key, value in merged.items() if value}
        if not block.heading_path and block.section:
            block.heading_path = [block.section]
        if block.heading_path and not block.section:
            block.section = block.heading_path[-1]
    return blocks


def _document_metadata(blocks: list[ParsedBlock]) -> dict[str, str]:
    if not blocks:
        return {}
    filename = blocks[0].filename
    joined = "\n".join(block.text for block in blocks[:8])
    headings = " ".join(part for block in blocks for part in block.heading_path)
    return infer_metadata(filename, f"{joined}\n{headings}")


def _block_metadata(block: ParsedBlock) -> dict[str, str]:
    blob = "\n".join([block.text, " ".join(block.heading_path), block.section or ""])
    return infer_metadata(block.filename, blob)


def infer_metadata(filename: str, text: str) -> dict[str, str]:
    meta: dict[str, str] = {}
    model_match = _MODEL_RE.search(text)
    if model_match:
        meta["model"] = _clean_value(model_match.group(1))
    printer = _PRINTER_MODEL_RE.search(text)
    if printer:
        meta["model"] = f"Ладога Принт {printer.group(1).upper() if printer.group(1).isalpha() else printer.group(1)}"
        meta["product"] = "принтер"
    product_match = _PRODUCT_RE.search(text)
    if product_match:
        meta["product"] = _clean_value(product_match.group(1)).lower()
    elif "принтер" in normalize(text) or "принт" in normalize(filename):
        meta.setdefault("product", "принтер")
    department_match = _DEPARTMENT_RE.search(text)
    if department_match:
        meta["department"] = _canonical_department(_clean_value(department_match.group(1)))
    lowered_name = filename.lower()
    for hint, department in _FILENAME_DEPARTMENTS.items():
        if hint in lowered_name:
            meta.setdefault("department", department)
    return meta


def _canonical_department(value: str) -> str:
    lowered = normalize(value)
    if "кадр" in lowered:
        return "кадры"
    if "бухгал" in lowered:
        return "бухгалтерия"
    if "ресеп" in lowered:
        return "ресепшен"
    return value.strip()


def _clean_value(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip(" .;")
