from company_knowledge_rag.ingest.pipeline import index_directory
from company_knowledge_rag.retrieval.store import ChunkStore


def test_index_directory_writes_store(settings) -> None:
    stats = index_directory(settings)
    assert stats["files"] >= 4
    assert stats["chunks"] >= 4
    store = ChunkStore(settings.storage_dir)
    assert store.is_ready()
    assert store.embedder_name() == "hash"
