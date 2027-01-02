from company_knowledge_rag.decompose import decompose_question, split_question_rules
from company_knowledge_rag.llm.extractive import ExtractiveProvider


class FakeLLM:
    name = "fake"

    def complete(self, system: str, user: str) -> str:
        return '{"context":"принтер X","parts":["где версия прошивки","как сменить язык"]}'


def test_offline_splitter_keeps_simple_question() -> None:
    parts = split_question_rules("Сколько дней ежегодного отпуска положено сотруднику?")
    assert parts.parts == ["Сколько дней ежегодного отпуска положено сотруднику?"]
    assert parts.method == "rules"


def test_offline_splitter_splits_and_and_semicolon_context() -> None:
    result = split_question_rules("У меня принтер X; где версия прошивки и как сменить язык?")
    assert result.context.lower().startswith("у меня принтер")
    joined = " | ".join(result.parts).lower()
    assert "прошив" in joined
    assert "язык" in joined
    assert len(result.parts) == 2


def test_offline_splitter_splits_also_and_question_marks() -> None:
    also = split_question_rules(
        "Можно ли разделить отпуск на части, а также какой минимальный срок одной части?"
    )
    assert len(also.parts) == 2
    marks = split_question_rules("Где парковка? Какой график поддержки?")
    assert len(marks.parts) == 2


def test_offline_splitter_enumerations() -> None:
    result = split_question_rules("1) Сколько дней отпуска?\n2) Как оформить отпуск?")
    assert len(result.parts) == 2


def test_extractive_provider_uses_rules() -> None:
    result = decompose_question(
        "Сколько дней отпуска и какой курс доллара будет завтра?",
        ExtractiveProvider(),
    )
    assert result.method == "rules"
    assert len(result.parts) == 2


def test_llm_provider_can_decompose() -> None:
    result = decompose_question(
        "У меня принтер X; где версия прошивки и как сменить язык?",
        FakeLLM(),
    )
    assert result.method == "llm"
    assert result.parts == ["где версия прошивки", "как сменить язык"]
    assert result.context == "принтер X"
