def test_session_remembers_printer_model(kb) -> None:
    first = kb.ask("У меня принтер Ладога Принт X", session_id="chat-1")
    assert first.entities.get("model") == "Ладога Принт X"

    follow = kb.ask("Где версия прошивки?", session_id="chat-1", debug=True)
    assert follow.refused is False
    assert "3.4.1" in follow.text
    assert "2.1.0" not in follow.text
    assert follow.entities.get("model") == "Ладога Принт X"
    filter_events = [event for event in follow.trace["stages"] if event["stage"] == "filter"]
    assert filter_events
    detail = filter_events[0]["detail"]
    assert detail["chunks_before_filter"] >= detail["chunks_after_filter"]
    assert detail["filters"].get("model") == "Ладога Принт X"


def test_other_session_does_not_reuse_model(kb) -> None:
    kb.ask("У меня принтер Ладога Принт X", session_id="chat-a")
    other = kb.ask("Где версия прошивки принтера Ладога Принт 200?", session_id="chat-b")
    assert "2.1.0" in other.text
    assert other.entities.get("model") == "Ладога Принт 200"


def test_department_is_remembered(kb) -> None:
    kb.ask("Вопрос в отдел кадров", session_id="hr-1")
    answer = kb.ask("Сколько дней ежегодного отпуска положено сотруднику?", session_id="hr-1")
    assert answer.entities.get("department") == "кадры"
    assert "28" in answer.text
