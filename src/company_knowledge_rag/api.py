from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from company_knowledge_rag.config import Settings, get_settings
from company_knowledge_rag.rag import KnowledgeBase

WEB_DIR = Path(__file__).resolve().parent / "web"


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    session_id: str | None = Field(default=None, max_length=200)
    debug: bool = False


class IndexRequest(BaseModel):
    path: str | None = None


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    kb = KnowledgeBase(settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        kb.ensure_index()
        yield

    app = FastAPI(
        title="Company Knowledge RAG",
        description="Демонстрационная база знаний компании. Документы вымышлены.",
        version="0.2.0",
        lifespan=lifespan,
    )
    app.state.kb = kb
    app.state.settings = settings

    static_dir = WEB_DIR / "static"
    if static_dir.exists():
        app.mount("/static", StaticFiles(directory=static_dir), name="static")

    @app.get("/health")
    def health() -> dict:
        return {
            "status": "ok",
            "provider": kb.provider.name,
            "indexed": kb.retriever.ready,
            "demo": True,
        }

    @app.get("/")
    def index_page() -> FileResponse:
        page = WEB_DIR / "templates" / "index.html"
        if not page.exists():
            raise HTTPException(status_code=404, detail="Веб-интерфейс не найден")
        return FileResponse(page)

    @app.post("/api/ask")
    def ask(payload: AskRequest) -> dict:
        return kb.ask(
            payload.question,
            session_id=payload.session_id,
            debug=payload.debug,
        ).to_dict()

    @app.post("/api/index")
    def index(payload: IndexRequest | None = None) -> dict:
        path = Path(payload.path) if payload and payload.path else settings.data_dir
        if not path.exists():
            raise HTTPException(status_code=400, detail=f"Каталог не найден: {path}")
        return kb.reindex(path)

    @app.get("/api/sources")
    def sources() -> dict:
        kb.ensure_index()
        return {"sources": kb.sources(), "demo": True}

    return app
