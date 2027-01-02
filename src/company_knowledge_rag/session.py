from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from company_knowledge_rag.models import Chunk
from company_knowledge_rag.textutil import normalize

ENTITY_KEYS = ("product", "model", "department")

_DEPARTMENT_ALIASES = {
    "кадры": "кадры",
    "отдел кадров": "кадры",
    "отдела кадров": "кадры",
    "hr": "кадры",
    "бухгалтерия": "бухгалтерия",
    "бухгалтерии": "бухгалтерия",
    "бухгалтерию": "бухгалтерия",
    "ресепшен": "ресепшен",
    "ресепшена": "ресепшен",
}

_PRODUCT_ALIASES = {
    "принтер": "принтер",
    "принтера": "принтер",
    "принтере": "принтер",
    "принтеру": "принтер",
}


@dataclass
class SessionState:
    session_id: str
    entities: dict[str, str] = field(default_factory=dict)
    ambiguous: dict[str, list[str]] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "entities": dict(self.entities),
            "ambiguous": {key: list(values) for key, values in self.ambiguous.items()},
        }


@dataclass
class EntityCatalog:
    products: set[str] = field(default_factory=set)
    models: set[str] = field(default_factory=set)
    departments: set[str] = field(default_factory=set)
    model_aliases: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_chunks(cls, chunks: list[Chunk]) -> EntityCatalog:
        catalog = cls()
        for chunk in chunks:
            product = chunk.metadata.get("product")
            model = chunk.metadata.get("model")
            department = chunk.metadata.get("department")
            if product:
                catalog.products.add(product)
            if model:
                catalog.models.add(model)
                catalog.model_aliases[normalize(model)] = model
                short = _short_model_alias(model)
                if short:
                    catalog.model_aliases[normalize(short)] = model
            if department:
                catalog.departments.add(department)
        return catalog


@dataclass
class EntityResolution:
    entities: dict[str, str]
    recognized: dict[str, str]
    reused: dict[str, str]
    ambiguous: dict[str, list[str]]
    filters: dict[str, str]


class SessionStore:
    def __init__(self, storage_dir: Path | None = None) -> None:
        self.storage_dir = Path(storage_dir) if storage_dir else None
        self._sessions: dict[str, SessionState] = {}
        self._load()

    def get(self, session_id: str) -> SessionState:
        key = session_id or "default"
        if key not in self._sessions:
            self._sessions[key] = SessionState(session_id=key)
        return self._sessions[key]

    def save(self, state: SessionState) -> None:
        self._sessions[state.session_id] = state
        self._dump()

    def _path(self) -> Path | None:
        if self.storage_dir is None:
            return None
        return self.storage_dir / "sessions.json"

    def _load(self) -> None:
        path = self._path()
        if path is None or not path.exists():
            return
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        for item in payload.get("sessions", []):
            session_id = str(item.get("session_id") or "")
            if not session_id:
                continue
            self._sessions[session_id] = SessionState(
                session_id=session_id,
                entities={str(k): str(v) for k, v in dict(item.get("entities") or {}).items()},
                ambiguous={
                    str(k): [str(v) for v in values]
                    for k, values in dict(item.get("ambiguous") or {}).items()
                },
            )

    def _dump(self) -> None:
        path = self._path()
        if path is None:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"sessions": [state.to_dict() for state in self._sessions.values()]}
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def resolve_entities(
    question: str,
    state: SessionState,
    catalog: EntityCatalog,
) -> EntityResolution:
    recognized, ambiguous = recognize_entities(question, catalog)
    entities = dict(state.entities)
    reused: dict[str, str] = {}

    for key, values in ambiguous.items():
        entities.pop(key, None)
        state.ambiguous[key] = values

    for key, value in recognized.items():
        entities[key] = value
        state.ambiguous.pop(key, None)

    for key in ENTITY_KEYS:
        if key in recognized or key in ambiguous:
            continue
        if key in state.entities and key not in state.ambiguous:
            reused[key] = state.entities[key]
            entities[key] = state.entities[key]

    state.entities = {key: value for key, value in entities.items() if key not in state.ambiguous}
    filters = metadata_filters(question, state.entities, recognized, reused)
    return EntityResolution(
        entities=dict(state.entities),
        recognized=recognized,
        reused=reused,
        ambiguous=dict(state.ambiguous),
        filters=filters,
    )


def recognize_entities(question: str, catalog: EntityCatalog) -> tuple[dict[str, str], dict[str, list[str]]]:
    lowered = normalize(question)
    recognized: dict[str, str] = {}
    ambiguous: dict[str, list[str]] = {}

    found_models = _find_models(lowered, catalog)
    if len(found_models) == 1:
        recognized["model"] = found_models[0]
    elif len(found_models) > 1:
        ambiguous["model"] = found_models

    found_products = [alias for token, alias in _PRODUCT_ALIASES.items() if _contains_term(lowered, token)]
    products = sorted({item for item in found_products if not catalog.products or item in catalog.products or item == "принтер"})
    if "model" in recognized:
        if "принт" in normalize(recognized["model"]):
            recognized["product"] = "принтер"
    elif len(products) == 1:
        recognized["product"] = products[0]
    elif len(products) > 1:
        ambiguous["product"] = products

    found_departments = []
    for alias, canonical in _DEPARTMENT_ALIASES.items():
        if _contains_term(lowered, alias):
            found_departments.append(canonical)
    departments = sorted(set(found_departments))
    if len(departments) == 1:
        recognized["department"] = departments[0]
    elif len(departments) > 1:
        ambiguous["department"] = departments

    recognized = {key: value for key, value in recognized.items() if value}
    return recognized, ambiguous


def metadata_filters(
    question: str,
    entities: dict[str, str],
    recognized: dict[str, str],
    reused: dict[str, str],
) -> dict[str, str]:
    lowered = normalize(question)
    filters: dict[str, str] = {}
    product_context = any(
        token in lowered for token in ("принтер", "прошив", "модел", "картридж", "язык")
    ) or "model" in recognized or "product" in recognized or "model" in reused
    if product_context:
        if entities.get("model"):
            filters["model"] = entities["model"]
        elif entities.get("product"):
            filters["product"] = entities["product"]
    if entities.get("department") and (
        "department" in recognized
        or "department" in reused
        or any(alias in lowered for alias in _DEPARTMENT_ALIASES)
    ):
        filters["department"] = entities["department"]
    return filters


def chunk_matches_filter(chunk: Chunk, filters: dict[str, str]) -> bool:
    if not filters:
        return True
    for key, expected in filters.items():
        actual = chunk.metadata.get(key)
        if not actual:
            continue
        if normalize(actual) != normalize(expected):
            return False
    return True


def _find_models(lowered: str, catalog: EntityCatalog) -> list[str]:
    found: list[str] = []
    aliases = sorted(catalog.model_aliases.items(), key=lambda item: len(item[0]), reverse=True)
    consumed = lowered
    for alias, canonical in aliases:
        if not alias:
            continue
        if len(alias) <= 1 and not re.search(rf"(?:принтер|принт|модель)\s+{re.escape(alias)}\b", consumed):
            continue
        if _contains_term(consumed, alias) or alias in consumed:
            if canonical not in found:
                found.append(canonical)
            consumed = consumed.replace(alias, " ")
    return found


def _short_model_alias(model: str) -> str | None:
    match = re.search(r"принт\s+([0-9A-Za-zА-Яа-яЁё]+)$", model, re.IGNORECASE)
    if match:
        return match.group(1)
    return None


def _contains_term(text: str, term: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(normalize(term))}(?!\w)", text) is not None
