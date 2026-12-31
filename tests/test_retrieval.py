from company_knowledge_rag.retrieval.embeddings import HashEmbedder
from company_knowledge_rag.retrieval.hybrid import HybridRetriever


def test_hash_embedder_is_deterministic() -> None:
    embedder = HashEmbedder()
    first = embedder.embed_queries(["отпуск сотрудника"])
    second = embedder.embed_queries(["отпуск сотрудника"])
    assert first.shape == (1, 384)
    assert (first == second).all()


def test_hybrid_search_finds_vacation_policy(kb) -> None:
    retriever = HybridRetriever(kb.settings)
    hits = retriever.search("ежегодный отпуск 28 дней")
    assert hits
    assert any("otpuskah" in hit.chunk.filename for hit in hits)
    assert any("28" in hit.chunk.text for hit in hits)
