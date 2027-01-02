def test_multipart_printer_question(kb) -> None:
    answer = kb.ask("У меня принтер X; где версия прошивки и как сменить язык?")
    assert answer.refused is False
    assert len(answer.parts) == 2
    assert all(part.status == "answered" for part in answer.parts)
    assert "3.4.1" in answer.text
    assert "язык" in answer.text.lower()
    assert "2.1.0" not in answer.text
    assert answer.citations
    assert all(item.supported for item in answer.citations)


def test_partial_abstention(kb) -> None:
    answer = kb.ask("Сколько дней отпуска и какой курс доллара будет завтра?")
    assert answer.refused is False
    statuses = [part.status for part in answer.parts]
    assert "answered" in statuses
    assert "not_found" in statuses
    assert "28" in answer.text
    assert "нет ответа на эту часть" in answer.text.lower()


def test_trace_records_pipeline_stages(kb) -> None:
    answer = kb.ask("Какой курс доллара будет завтра?", debug=True)
    assert answer.trace is not None
    stages = [event["stage"] for event in answer.trace["stages"]]
    for name in ("extraction", "chunking", "decomposition", "retrieval", "filter", "rerank", "generation"):
        assert name in stages
    assert answer.trace["lost_at"] in {"retrieval", "rerank", "generation", "filter"}


def test_unsupported_citation_is_dropped(kb) -> None:
    from company_knowledge_rag.citations import citation_from_chunk, validate_citations

    chunks = kb.retriever.store.chunks()
    vacation = next(chunk for chunk in chunks if "28 календарных" in chunk.text)
    citation = citation_from_chunk(1, vacation)
    kept, report = validate_citations(
        "курс доллара завтра",
        [citation],
        {chunk.id: chunk for chunk in chunks},
        kb.retriever.embedder,
    )
    assert kept == []
    assert report[0]["supported"] is False
