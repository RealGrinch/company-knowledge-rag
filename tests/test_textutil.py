from company_knowledge_rag.textutil import content_tokens, normalize, stem, tokenize


def test_normalize_yo() -> None:
    assert normalize("Ёлка") == "елка"


def test_tokenize_russian() -> None:
    assert "отпуска" in tokenize("Сколько дней отпуска?")


def test_stem_keeps_short_tokens() -> None:
    assert stem("дни") == "дни"


def test_content_tokens_drop_stopwords() -> None:
    tokens = content_tokens("Сколько дней отпуска положено сотруднику?")
    assert "сколько" not in tokens
    assert any(token.startswith("отпуск") for token in tokens)
